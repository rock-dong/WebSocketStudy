"""Simulated RK3588 board: a ROS 2 node in front of the model in model.py.

Run:  python -m board.node              (add --no-watchdog for the Lab 04 experiment)
"""
import argparse
import json
import math
import sys
import threading
import time

import rclpy
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped, Twist
from nav_msgs.msg import OccupancyGrid, Odometry
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import BatteryState, JointState
from std_msgs.msg import Bool, String
from std_srvs.srv import SetBool

from .model import Dog, MAP_ORIGIN, MAP_RES, MAP_SIZE

try:  # optional: sudo apt install ros-humble-nav2-msgs
    from nav2_msgs.action import NavigateToPose
except ImportError:
    NavigateToPose = None

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)


def yaw_to_quat(orientation, yaw):
    orientation.z, orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)


def quat_to_yaw(q):
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class Board(Node):
    def __init__(self, watchdog=True):
        super().__init__("board", namespace="/dog")
        self.dog = Dog(time.monotonic(), watchdog)
        self.lock = threading.RLock()   # the action runs on another thread than the timers
        self.sent_map = -1
        self.prev = None

        self.create_subscription(Twist, "cmd_vel", self.on_cmd_vel, 1)
        self.create_subscription(Bool, "estop", self.on_estop, 10)
        self.create_subscription(String, "fault", self.on_fault, 10)
        self.create_subscription(PoseWithCovarianceStamped, "initialpose", self.on_initial_pose, 10)
        self.create_service(SetBool, "set_mode", self.on_set_mode)
        self.create_service(SetBool, "mapping", self.on_mapping)

        self.status_pub = self.create_publisher(String, "status", 1)
        self.odom_pub = self.create_publisher(Odometry, "odom", 1)
        self.joint_pub = self.create_publisher(JointState, "joint_states", 1)
        self.battery_pub = self.create_publisher(BatteryState, "battery_state", 1)
        self.diag_pub = self.create_publisher(DiagnosticArray, "diagnostics", 1)
        self.map_pub = self.create_publisher(OccupancyGrid, "map", LATCHED)

        steady = Clock(clock_type=ClockType.STEADY_TIME)
        self.create_timer(0.05, self.fast_tick, clock=steady)   # 20 Hz motion
        self.create_timer(0.1, self.status_tick, clock=steady)  # 10 Hz status
        self.create_timer(0.5, self.slow_tick, clock=steady)    #  2 Hz battery, motors, map

        if NavigateToPose:
            self.action = ActionServer(
                self, NavigateToPose, "navigate_to_pose", self.execute_goal,
                goal_callback=self.on_goal, cancel_callback=lambda _: CancelResponse.ACCEPT,
                callback_group=ReentrantCallbackGroup())
            self.pending = {}
        else:
            self.get_logger().warning("nav2_msgs not installed: navigation is off (see Lab 00)")
        self.get_logger().info("Board ready (simulation). Mode STAND.")

    # ---- commands -----------------------------------------------------------
    def on_cmd_vel(self, msg):
        with self.lock:
            self.dog.command(msg.linear.x, msg.linear.y, msg.angular.z, time.monotonic())

    def on_estop(self, msg):
        with self.lock:
            self.dog.set_estop(msg.data)

    def on_fault(self, msg):
        with self.lock:
            if msg.data == "low_battery":
                self.dog.battery = 15.0
            elif msg.data == "hot_motor":
                self.dog.hot = True
            elif msg.data == "clear":
                self.dog.hot, self.dog.battery = False, 86.0

    def on_initial_pose(self, msg):
        p = msg.pose.pose
        with self.lock:
            ok = self.dog.localize(p.position.x, p.position.y, quat_to_yaw(p.orientation))
        self.get_logger().info("localized" if ok else "initialpose ignored: no saved map")

    def on_set_mode(self, request, response):
        with self.lock:
            response.success = self.dog.set_mode(request.data)
            response.message = self.dog.mode if response.success else "release e-stop first"
        return response

    def on_mapping(self, request, response):
        with self.lock:
            if request.data:
                self.dog.start_mapping()
                response.success, response.message = True, "mapping started"
            else:
                response.success = self.dog.save_map()
                response.message = "map saved" if response.success else "nothing to save"
        return response

    # ---- navigation action --------------------------------------------------
    def on_goal(self, request):
        p = request.pose.pose
        goal = (p.position.x, p.position.y, quat_to_yaw(p.orientation))
        with self.lock:
            refused = self.dog.start_goal(*goal)
        if refused:
            self.get_logger().warning(f"goal rejected: {refused}")
            return GoalResponse.REJECT
        return GoalResponse.ACCEPT

    def execute_goal(self, handle):
        p = handle.request.pose.pose
        with self.lock:
            goal = self.dog.goal   # reserved by on_goal
        mine = goal and abs(goal[0] - p.position.x) < 1e-6 and abs(goal[1] - p.position.y) < 1e-6
        started = time.monotonic()
        while mine:
            with self.lock:
                if handle.is_cancel_requested:
                    if self.dog.goal == goal:
                        self.dog.cancel_goal()
                    handle.canceled()
                    return NavigateToPose.Result()
                if self.dog.goal != goal:
                    break
                feedback = NavigateToPose.Feedback()
                feedback.distance_remaining = float(self.dog.distance_to_goal())
                feedback.current_pose = self.pose_stamped()
            feedback.navigation_time.sec = int(time.monotonic() - started)
            handle.publish_feedback(feedback)
            time.sleep(0.2)
        with self.lock:
            arrived = mine and self.dog.reason == "arrived"
        handle.succeed() if arrived else handle.abort()
        return NavigateToPose.Result()

    # ---- telemetry ----------------------------------------------------------
    def pose_stamped(self):
        msg = PoseStamped()
        msg.header.frame_id = "map"
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.pose.position.x, msg.pose.position.y = self.dog.x, self.dog.y
        yaw_to_quat(msg.pose.orientation, self.dog.yaw)
        return msg

    def fast_tick(self):
        now = time.monotonic()
        with self.lock:
            self.dog.step(now)
            pose = self.pose_stamped()
            vx, vy, wz = self.dog.vel
            joints = self.dog.joints(now)
            event = (self.dog.mode, self.dog.vel, self.dog.reason, self.dog.estop)
        if event != self.prev:
            self.get_logger().info("mode=%s vel=%s reason=%s estop=%s" % event)
            self.prev = event
        odom = Odometry()
        odom.header = pose.header
        odom.child_frame_id = "base_link"
        odom.pose.pose = pose.pose
        odom.twist.twist.linear.x, odom.twist.twist.linear.y, odom.twist.twist.angular.z = vx, vy, wz
        self.odom_pub.publish(odom)
        state = JointState()
        state.header.stamp = pose.header.stamp
        state.name = [j["name"] for j in joints]
        state.position = [float(j["position"]) for j in joints]
        state.effort = [float(j["torque"]) for j in joints]
        self.joint_pub.publish(state)

    def status_tick(self):
        with self.lock:
            d = self.dog
            status = dict(mode=d.mode, reason=d.reason, estop=d.estop, mapping=d.mapping,
                          map_saved=d.map_saved, localized=d.localized, navigating=bool(d.goal))
        self.status_pub.publish(String(data=json.dumps(status)))

    def slow_tick(self):
        now = time.monotonic()
        with self.lock:
            level = self.dog.battery
            joints = self.dog.joints(now)
            moving = any(self.dog.vel)
            version = self.dog.map_version
            grid = list(self.dog.grid) if version != self.sent_map else None
        battery = BatteryState()
        battery.header.stamp = self.get_clock().now().to_msg()
        battery.percentage = level / 100.0
        battery.voltage = 22.0 + 3.2 * level / 100.0
        battery.current = -6.0 if moving else -1.2   # negative = discharging
        battery.present = True
        self.battery_pub.publish(battery)

        diag = DiagnosticArray()
        diag.header = battery.header
        for j in joints:
            status = DiagnosticStatus(name=j["name"], hardware_id="motor")
            status.level = DiagnosticStatus.WARN if j["temp"] > 75 else DiagnosticStatus.OK
            status.values = [KeyValue(key="temp_c", value=str(j["temp"])),
                             KeyValue(key="current_a", value=str(j["current"]))]
            diag.status.append(status)
        self.diag_pub.publish(diag)

        if grid is not None:
            msg = OccupancyGrid()
            msg.header.frame_id = "map"
            msg.header.stamp = battery.header.stamp
            msg.info.resolution = MAP_RES
            msg.info.width = msg.info.height = MAP_SIZE
            msg.info.origin.position.x = msg.info.origin.position.y = MAP_ORIGIN
            msg.info.origin.orientation.w = 1.0
            msg.data = grid
            self.map_pub.publish(msg)
            self.sent_map = version


def main():
    parser = argparse.ArgumentParser(description="Simulated robot board")
    parser.add_argument("--no-watchdog", action="store_true", help="UNSAFE: for Lab 04 only")
    args = parser.parse_args(rclpy.utilities.remove_ros_args(sys.argv)[1:])
    rclpy.init()
    node = Board(watchdog=not args.no_watchdog)
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        executor.shutdown(timeout_sec=1)
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
