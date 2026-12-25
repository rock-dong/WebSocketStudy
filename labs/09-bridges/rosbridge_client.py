"""Lab 09: rosbridge with plain JSON, which is what roslibjs does for you.

python labs/09-bridges/rosbridge_client.py
"""
import argparse
import json
import time

from websockets.sync.client import connect

ODOM = ("/dog/odom", "nav_msgs/msg/Odometry")
TWIST = ("/dog/cmd_vel", "geometry_msgs/msg/Twist")
NAV = ("/dog/navigate_to_pose", "nav2_msgs/action/NavigateToPose")


class Rosbridge:
    def __init__(self, url="ws://127.0.0.1:9090", origin=None):
        self.ws = connect(url, proxy=None, max_size=None, origin=origin)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.ws.close()

    def send(self, **message):
        self.ws.send(json.dumps(message))

    def wait(self, done, timeout=8.0):
        end = time.monotonic() + timeout
        while True:
            message = json.loads(self.ws.recv(timeout=max(0.01, end - time.monotonic())))
            if done(message):
                return message

    def call(self, service, **args):
        self.send(op="call_service", id=service, service=service, args=args)
        return self.wait(lambda m: m["op"] == "service_response" and m["id"] == service)

    def odom(self):
        """One fresh odometry message. Returns (x, size in characters)."""
        self.send(op="subscribe", topic=ODOM[0], type=ODOM[1], queue_length=1)
        message = self.wait(lambda m: m.get("topic") == ODOM[0])
        self.send(op="unsubscribe", topic=ODOM[0])
        return message["msg"]["pose"]["pose"]["position"]["x"], len(json.dumps(message, separators=(",", ":")))

    def drive(self, vx, seconds):
        self.send(op="advertise", topic=TWIST[0], type=TWIST[1])
        time.sleep(0.3)                        # let ROS discovery connect the new publisher
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.send(op="publish", topic=TWIST[0], msg={"linear": {"x": vx}})
            time.sleep(0.1)

    def goal(self, goal_id, x):
        pose = {"header": {"frame_id": "map"}, "pose": {"position": {"x": x}, "orientation": {"w": 1.0}}}
        self.send(op="send_action_goal", id=goal_id, action=NAV[0], action_type=NAV[1],
                  args={"pose": pose}, feedback=True)


def demo(url, show=print):
    with Rosbridge(url) as bridge:
        x, size = bridge.odom()
        show(f"1. subscribe: one odom message is {size} characters of JSON")
        show(f"2. service:   set_mode -> {bridge.call('/dog/set_mode', data=True)['values']}")
        bridge.drive(0.3, 1.0)
        time.sleep(0.7)
        moved = bridge.odom()[0] - x
        show(f"3. publish:   moved {moved:.2f} m")
        bridge.call("/dog/mapping", data=True)
        time.sleep(0.5)
        show(f"4. mapping:   {bridge.call('/dog/mapping', data=False)['values']}")
        bridge.send(op="publish", topic="/dog/initialpose", type="geometry_msgs/msg/PoseWithCovarianceStamped",
                    msg={"pose": {"pose": {"orientation": {"w": 1.0}}}})
        time.sleep(1.0)
        bridge.goal("g1", 1.0)
        first = bridge.wait(lambda m: m.get("id") == "g1")
        show(f"5. action:    {first['op']}"
             + (f", {first['values']['distance_remaining']:.2f} m to go" if first["op"] == "action_feedback" else ""))
        result = bridge.wait(lambda m: m.get("id") == "g1" and m["op"] == "action_result")
        show(f"6. result:    status={result['status']} (4 = succeeded)")
        bridge.goal("g2", -2.0)
        time.sleep(0.5)
        bridge.send(op="cancel_action_goal", id="g2", action=NAV[0])
        canceled = bridge.wait(lambda m: m.get("id") == "g2" and m["op"] == "action_result")
        show(f"7. cancel:    status={canceled['status']} (5 = canceled)")
        return moved, result["status"], canceled["status"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="ws://127.0.0.1:9090")
    demo(parser.parse_args().url)
