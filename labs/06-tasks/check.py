"""Lab 06 check."""
import sys
from pathlib import Path

from tools.harness import Stack, check

sys.path.insert(0, str(Path(__file__).parent))
from mission import build_map, connect, go, watch  # noqa: E402

quiet = lambda *_: None  # noqa: E731


def main():
    try:
        import nav2_msgs  # noqa: F401
    except ImportError:
        sys.exit("SKIP: ros-humble-nav2-msgs is not installed. See labs/00-setup/README.md")
    with Stack() as stack:
        stack.board()
        url = f"ws://127.0.0.1:{stack.gateway()}/ws"
        app = connect(url)
        app.mode("WALK")
        code = app.code("nav.go", lease=app.lease, request_id="early", x=1.0, y=1.0, yaw=0.0)
        check(code == "NOT_LOCALIZED", "navigation is refused before mapping and localization")
        check(app.code("nav.localize", lease=app.lease, x=0.0, y=0.0, yaw=0.0) == "NO_MAP",
              "localization is refused without a map")
        build_map(app, show=quiet)
        runs = app.telemetry["map"]["data"]["rle"]
        cells = sum(count for _, count in runs)
        check(cells == 10000 and len(runs) < 1000, f"map arrives run-length encoded ({len(runs)} runs)")

        task = go(app, 1.5, 0.0, "r-1")
        check(task["state"] == "running", "goal accepted, task running")
        check(app.drive(vx=0.3, seconds=0.2)[0] == "TASK_ACTIVE", "no manual driving during navigation")
        check(go(app, 1.5, 0.0, "r-1")["task_id"] == task["task_id"], "resend gives the same task")
        check(watch(app, task["task_id"], show=quiet) == "succeeded", "feedback, then succeeded")

        task = go(app, -2.0, 0.0, "r-2")
        app.pump(1)
        app.request("nav.cancel", lease=app.lease, task_id=task["task_id"])
        check(watch(app, task["task_id"], show=quiet) == "canceled", "cancel works")
        app.pump(0.3)
        check(app.state()["vx"] == 0, "robot stands still after cancel")

        task = go(app, 2.0, 1.0, "r-3")
        app.pump(0.5)
        x = app.state()["x"]
        app.close()
        app = connect(url)
        found = app.request("state.get")["tasks"][-1]
        app.pump(1)
        check(found["state"] == "running" and app.state()["x"] != x,
              "app disconnects: the task continues and can be found again")
        app.request("estop.engage")
        app.tasks.setdefault(found["task_id"], found)
        state = watch(app, task["task_id"], show=quiet)
        check(state in ("canceled", "aborted"), f"e-stop ends the navigation task ({state})")
        app.request("estop.reset", lease=app.lease)
        app.close()


if __name__ == "__main__":
    main()
