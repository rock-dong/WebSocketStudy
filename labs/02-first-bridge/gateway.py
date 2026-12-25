"""Lab 02: the smallest useful bridge between a browser and ROS 2.

python labs/02-first-bridge/gateway.py            (correct)
python labs/02-first-bridge/gateway.py --block    (one mistake, to see its effect)
"""
import argparse
import asyncio
import json
import math
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import rclpy
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.executors import SingleThreadedExecutor
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from std_msgs.msg import String
from std_srvs.srv import SetBool


class Bridge(Node):
    """ROS callbacks run on the ROS thread. They only store the latest value."""

    def __init__(self):
        super().__init__("lab02_bridge", namespace="/dog")
        self.state = {}
        self.updated = 0.0
        self.lock = threading.Lock()
        self.cmd = self.create_publisher(Twist, "cmd_vel", 1)
        self.mode = self.create_client(SetBool, "set_mode")
        self.create_subscription(String, "status", self.on_status, 1)
        self.create_subscription(Odometry, "odom", self.on_odom, 1)

    def on_status(self, msg):
        with self.lock:
            self.state.update(json.loads(msg.data))
            self.updated = time.monotonic()

    def on_odom(self, msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        with self.lock:
            self.state.update(x=round(p.x, 3), y=round(p.y, 3),
                              yaw=round(2 * math.atan2(q.z, q.w), 3))

    def snapshot(self):
        with self.lock:
            return dict(self.state, online=time.monotonic() - self.updated < 1.0)


async def await_ros(future, timeout=2.0):
    """Wait for an rclpy future without blocking the asyncio event loop."""
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    def finished(f):                 # runs on the ROS thread
        loop.call_soon_threadsafe(lambda: done.done() or done.set_result(f.result()))

    future.add_done_callback(finished)
    return await asyncio.wait_for(done, timeout)


def build(block):
    bridge = None

    @asynccontextmanager
    async def lifespan(app):
        nonlocal bridge
        rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
        bridge = Bridge()
        executor = SingleThreadedExecutor()
        executor.add_node(bridge)
        thread = threading.Thread(target=executor.spin, daemon=True)
        thread.start()
        yield
        executor.shutdown()
        thread.join(timeout=2)
        bridge.destroy_node()
        rclpy.try_shutdown()

    app = FastAPI(lifespan=lifespan)

    @app.get("/")
    async def page():
        return FileResponse(Path(__file__).with_name("index.html"))

    @app.get("/api/health")
    async def health():
        return {"online": bridge.snapshot()["online"]}

    @app.websocket("/ws")
    async def socket(ws: WebSocket):
        origin = ws.headers.get("origin")   # stop other web sites from using your browser
        if origin and origin != f"http://{ws.headers.get('host')}":
            await ws.close(code=1008)
            return
        await ws.accept()

        async def uplink():                 # robot -> app
            while True:
                await ws.send_json({"type": "state", **bridge.snapshot()})
                await asyncio.sleep(0.1)

        async def downlink():               # app -> robot
            while True:
                msg = await ws.receive_json()
                if msg.get("type") == "move":
                    twist = Twist()
                    twist.linear.x = float(msg.get("vx", 0))
                    twist.linear.y = float(msg.get("vy", 0))
                    twist.angular.z = float(msg.get("wz", 0))
                    bridge.cmd.publish(twist)
                elif msg.get("type") == "mode":
                    if not bridge.mode.service_is_ready():
                        await ws.send_json({"type": "reply", "ok": False, "text": "board offline"})
                        continue
                    future = bridge.mode.call_async(SetBool.Request(data=bool(msg.get("walk"))))
                    if block:
                        time.sleep(2)       # WRONG: stands for any blocking call in async code
                    result = await await_ros(future)
                    await ws.send_json({"type": "reply", "ok": result.success, "text": result.message})

        tasks = [asyncio.create_task(uplink()), asyncio.create_task(downlink())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument("--block", action="store_true")
    args = parser.parse_args()
    uvicorn.run(build(args.block), host="127.0.0.1", port=args.port)
