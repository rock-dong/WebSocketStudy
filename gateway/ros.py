"""The ROS 2 side of the gateway. rclpy runs on its own thread.

ROS -> asyncio: callbacks store the latest value under a lock.
asyncio -> ROS: publish directly; await_ros() waits for services and actions.
"""
import asyncio
import json
import math
import threading
import time

import rclpy
from diagnostic_msgs.msg import DiagnosticArray
from geometry_msgs.msg import PoseWithCovarianceStamped, Twist
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.action import ActionClient
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import BatteryState, JointState
from std_msgs.msg import Bool, String
from std_srvs.srv import SetBool

from .protocol import Refused

try:
    from nav2_msgs.action import NavigateToPose
except ImportError:
    NavigateToPose = None

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
OFFLINE_AFTER = 1.0
GOAL_STATES = {4: "succeeded", 5: "canceled", 6: "aborted"}


def run_length(cells):
    """[0,0,0,100] -> [[0,3],[100,1]]. Maps have long runs of the same value."""
    runs = []
    for cell in cells:
        if runs and runs[-1][0] == cell:
            runs[-1][1] += 1
        else:
            runs.append([cell, 1])
    return runs


async def await_ros(future, timeout=2.0):
    """Wait for an rclpy future without blocking the asyncio event loop."""
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    def resolve(f):
        if not done.done():
            if f.exception():
                done.set_exception(f.exception())
            else:
                done.set_result(f.result())

    future.add_done_callback(lambda f: loop.call_soon_threadsafe(resolve, f))
    try:
        return await asyncio.wait_for(done, timeout)
    except asyncio.TimeoutError:
        raise Refused("UNAVAILABLE", "the board did not answer in time") from None


class RosRobot:
    def __init__(self):
        rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
        self.node = node = rclpy.create_node("gateway", namespace="/dog")
        self.lock = threading.Lock()
        self.data = {"status": {}, "odom": {}, "battery": None, "joints": {}, "diag": {}, "map": None}
        self.status_at = 0.0

        self.cmd_pub = node.create_publisher(Twist, "cmd_vel", 1)
        self.estop_pub = node.create_publisher(Bool, "estop", 10)
        self.fault_pub = node.create_publisher(String, "fault", 10)
        self.pose_pub = node.create_publisher(PoseWithCovarianceStamped, "initialpose", 10)
        self.mode_client = node.create_client(SetBool, "set_mode")
        self.mapping_client = node.create_client(SetBool, "mapping")
        self.nav = ActionClient(node, NavigateToPose, "navigate_to_pose") if NavigateToPose else None

        node.create_subscription(String, "status", self.on_status, 1)
        node.create_subscription(Odometry, "odom", self.on_odom, 1)
        node.create_subscription(BatteryState, "battery_state", self.on_battery, 1)
        node.create_subscription(JointState, "joint_states", self.on_joints, 1)
        node.create_subscription(DiagnosticArray, "diagnostics", self.on_diagnostics, 1)
        node.create_subscription(OccupancyGrid, "map", self.on_map, LATCHED)

        self.executor = SingleThreadedExecutor()
        self.executor.add_node(node)
        self.thread = threading.Thread(target=self.executor.spin, daemon=True)
        self.thread.start()

    def store(self, key, value):
        with self.lock:
            self.data[key] = value

    # ---- callbacks (ROS thread) ---------------------------------------------
    def on_status(self, msg):
        self.store("status", json.loads(msg.data))
        self.status_at = time.monotonic()

    def on_odom(self, msg):
        p, q, v = msg.pose.pose.position, msg.pose.pose.orientation, msg.twist.twist
        self.store("odom", {"x": round(p.x, 3), "y": round(p.y, 3),
                            "yaw": round(2 * math.atan2(q.z, q.w), 3),
                            "vx": round(v.linear.x, 3), "vy": round(v.linear.y, 3),
                            "wz": round(v.angular.z, 3)})

    def on_battery(self, msg):
        self.store("battery", {"percent": round(msg.percentage * 100, 1),
                               "voltage": round(msg.voltage, 2), "current": round(msg.current, 2)})

    def on_joints(self, msg):
        self.store("joints", {n: (round(p, 3), round(e, 2))
                              for n, p, e in zip(msg.name, msg.position, msg.effort)})

    def on_diagnostics(self, msg):
        self.store("diag", {s.name: {kv.key: float(kv.value) for kv in s.values} for s in msg.status})

    def on_map(self, msg):
        info = msg.info
        self.store("map", {"width": info.width, "height": info.height,
                           "resolution": round(info.resolution, 3),
                           "origin": [round(info.origin.position.x, 3), round(info.origin.position.y, 3)],
                           "rle": run_length(msg.data)})

    # ---- read ---------------------------------------------------------------
    def snapshot(self, now):
        with self.lock:
            data = dict(self.data)
        online = now - self.status_at < OFFLINE_AFTER
        if not online:
            return {"online": False, "state": {}, "battery": None, "motors": None, "map": data["map"]}
        motors = [{"joint": name, "position": position, "torque": torque,
                   "temp": data["diag"].get(name, {}).get("temp_c"),
                   "current": data["diag"].get(name, {}).get("current_a")}
                  for name, (position, torque) in data["joints"].items()]
        return {"online": True, "state": {**data["status"], **data["odom"]},
                "battery": data["battery"], "motors": motors or None, "map": data["map"]}

    # ---- write (asyncio thread) ---------------------------------------------
    def velocity(self, vx=0.0, vy=0.0, wz=0.0):
        msg = Twist()
        msg.linear.x, msg.linear.y, msg.angular.z = float(vx), float(vy), float(wz)
        self.cmd_pub.publish(msg)

    def estop(self, on):
        self.estop_pub.publish(Bool(data=on))

    def fault(self, name):
        self.fault_pub.publish(String(data=name))

    def initial_pose(self, x, y, yaw):
        msg = PoseWithCovarianceStamped()
        msg.header.frame_id = "map"
        pose = msg.pose.pose
        pose.position.x, pose.position.y = float(x), float(y)
        pose.orientation.z, pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        self.pose_pub.publish(msg)

    async def _service(self, client, value):
        if not client.service_is_ready():
            raise Refused("UNAVAILABLE", "board service is not ready")
        result = await await_ros(client.call_async(SetBool.Request(data=value)))
        if not result.success:
            raise Refused("REJECTED", result.message)
        return {"result": result.message}

    async def set_mode(self, walk):
        return await self._service(self.mode_client, walk)

    async def mapping(self, start):
        return await self._service(self.mapping_client, start)

    async def navigate(self, x, y, yaw, on_feedback, on_done):
        """Returns a goal handle, or None if the board refuses the goal."""
        if not self.nav or not self.nav.server_is_ready():
            raise Refused("UNAVAILABLE", "navigation is not available (is nav2_msgs installed?)")
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = "map"
        goal.pose.pose.position.x, goal.pose.pose.position.y = float(x), float(y)
        goal.pose.pose.orientation.z = math.sin(yaw / 2)
        goal.pose.pose.orientation.w = math.cos(yaw / 2)
        loop = asyncio.get_running_loop()

        def feedback(msg):
            loop.call_soon_threadsafe(on_feedback, round(msg.feedback.distance_remaining, 2))

        handle = await await_ros(self.nav.send_goal_async(goal, feedback_callback=feedback))
        if not handle.accepted:
            return None
        handle.get_result_async().add_done_callback(lambda f: loop.call_soon_threadsafe(
            on_done, GOAL_STATES.get(f.result().status, "aborted")))
        return handle

    def cancel(self, handle):
        handle.cancel_goal_async()

    def close(self):
        self.executor.shutdown()
        self.thread.join(timeout=2)
        self.node.destroy_node()
        rclpy.try_shutdown()
