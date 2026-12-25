"""Lab 00 check: the board starts and its topics arrive."""
import json

from tools.harness import Stack, check, wait_until


def main():
    with Stack() as stack:
        stack.board()
        import rclpy
        from std_msgs.msg import String

        rclpy.init()
        node = rclpy.create_node("lab00_check")
        got = []
        node.create_subscription(String, "/dog/status", lambda m: got.append(json.loads(m.data)), 1)
        wait_until(lambda: rclpy.spin_once(node, timeout_sec=0.1) or got, what="/dog/status")
        check(got[0]["mode"] == "STAND", "board publishes status, robot starts in STAND")
        names = {name for name, _ in node.get_topic_names_and_types()}
        wanted = {"/dog/cmd_vel", "/dog/odom", "/dog/battery_state", "/dog/joint_states", "/dog/map"}
        check(wanted <= names, "all main topics are visible")
        node.destroy_node()
        rclpy.shutdown()
        if "navigation is off" in stack.log("board"):
            print("NOTE nav2_msgs is not installed. Labs 06 and 07 need it for navigation.")
        else:
            check(True, "navigation action is available")


if __name__ == "__main__":
    main()
