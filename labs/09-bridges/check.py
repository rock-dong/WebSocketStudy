"""Lab 09 check. Needs ros-humble-rosbridge-suite and ros-humble-foxglove-bridge."""
import subprocess
import sys
from pathlib import Path

from tools.harness import Stack, check, free_port, wait_port

sys.path.insert(0, str(Path(__file__).parent))
from bypass import demo as bypass  # noqa: E402
from rosbridge_client import Rosbridge, demo as rosbridge_demo  # noqa: E402

LAB = Path(__file__).parent


def start_bridge(stack, name, package, executable, port, *extra):
    stack.start(name, command=["ros2", "run", package, executable, "--ros-args",
                               "-p", f"port:={port}", "-p", "address:=127.0.0.1", *extra])
    wait_port(port)


def main():
    for package in ("rosbridge_server", "foxglove_bridge"):
        if subprocess.run(["ros2", "pkg", "prefix", package], capture_output=True).returncode:
            sys.exit(f"SKIP: {package} is not installed. See labs/00-setup/README.md")
    from foxglove_client import demo as foxglove_demo

    with Stack() as stack:
        stack.board()
        rb, ro, fg = free_port(), free_port(), free_port()
        start_bridge(stack, "rosbridge", "rosbridge_server", "rosbridge_websocket", rb,
                     "-p", "send_action_goals_in_new_thread:=true")
        moved, succeeded, canceled = rosbridge_demo(f"ws://127.0.0.1:{rb}", show=lambda *_: None)
        check(moved > 0.1, "rosbridge: subscribe, service and publish work without server code")
        check((succeeded, canceled) == (4, 5), "rosbridge: action succeeds and cancels")

        url = f"ws://127.0.0.1:{stack.gateway()}/ws"
        owner_bypassed, during_estop, after_reset = bypass(url, f"ws://127.0.0.1:{rb}", show=lambda *_: None)
        check(owner_bypassed == 0.3, "rosbridge drives although our app holds control")
        check(during_estop == 0, "the board's e-stop latch still holds")
        check(after_reset == 0.3, "open rosbridge can reset that e-stop too")
        stack.stop("rosbridge")

        start_bridge(stack, "readonly", "rosbridge_server", "rosbridge_websocket", ro,
                     "--params-file", str(LAB / "rosbridge_readonly.yaml"))
        with Rosbridge(f"ws://127.0.0.1:{ro}") as bridge:
            x = bridge.odom()[0]
            bridge.drive(0.3, 1.0)
            check(abs(bridge.odom()[0] - x) < 0.01, "allow-list: publishing is blocked")
            bridge.send(op="call_service", id="s", service="/dog/set_mode", args={"data": True})
            try:
                bridge.wait(lambda m: m.get("id") == "s", timeout=2)
                check(False, "allow-list: services are blocked")
            except TimeoutError:
                check("No match found for service" in stack.log("readonly"),
                      "allow-list: a blocked service call gets no reply at all")

        start_bridge(stack, "foxglove", "foxglove_bridge", "foxglove_bridge", fg)
        opcode, size = foxglove_demo(f"ws://127.0.0.1:{fg}", show=lambda *_: None)
        check(opcode == 1 and size > 700, f"foxglove: binary CDR message of {size} bytes decoded")


if __name__ == "__main__":
    main()
