"""Lab 05 check."""
import sys
import threading
from pathlib import Path

from tools.dogclient import DogClient
from tools.harness import Stack, check, http_json, wait_until

sys.path.insert(0, str(Path(__file__).parent))
from reconnect import follow  # noqa: E402
from slow_client import run  # noqa: E402


def main():
    with Stack() as stack:
        stack.board()
        port = stack.gateway()
        url = f"ws://127.0.0.1:{port}/ws"

        with DogClient(url) as app:
            app.subscribe(state=10, motors=2)
            app.pump(2)
            count = app.telemetry["state"]["seq"]
            check(17 <= count <= 23, f"state arrives at the requested 10 Hz ({count} in 2 s)")
            check(len(app.telemetry["motors"]["data"]) == 12, "12 motors with temperature and current")
            app.request("sim.fault", name="low_battery")
            app.pump(2)
            raised = [e for e in app.events if e["name"] == "alert"]
            check([e["data"]["code"] for e in raised] == ["BATTERY_LOW"], "battery alert is raised once")
            with DogClient(url) as late:
                codes = [a["code"] for a in late.request("state.get")["alerts"]]
                check(codes == ["BATTERY_LOW"], "a client that connects later still learns the alert")
            app.request("sim.fault", name="clear")
            app.wait(lambda: any(e["data"].get("state") == "cleared" for e in app.events), what="clear")
            check(True, "alert is cleared after recovery")

        behind = run(url, slow=0.2, flow=False, seconds=5, show=lambda *_: None)
        current = run(url, slow=0.2, flow=True, seconds=5, show=lambda *_: None)
        check(behind > 1.5, f"slow client without flow control sees old data ({behind:.1f} s)")
        check(current < 0.7, f"with flow control the data stays fresh ({current:.2f} s)")

        lines, stop = [], threading.Event()
        thread = threading.Thread(target=follow, args=(url, lines.append, stop.is_set), daemon=True)
        thread.start()
        wait_until(lambda: any("online=True" in line for line in lines), what="first connection")
        stack.stop("gateway")
        wait_until(lambda: any(line.startswith("lost") for line in lines), what="loss")
        stack.start("gateway", "-m", "gateway", "--port", str(port))
        wait_until(lambda: http_json(f"http://127.0.0.1:{port}/api/health")["online"], what="restart")
        wait_until(lambda: sum(line.startswith("connected") for line in lines) == 2, what="reconnect")
        check(True, "client reconnects after a gateway restart and gets a new snapshot")
        stop.set()
        thread.join(timeout=5)

        stack.stop("board")
        with DogClient(url) as app:
            app.subscribe(state=10, battery=1)
            app.wait(lambda: app.state().get("online") is False, what="offline")
            app.wait(lambda: app.telemetry["battery"]["data"] is None, what="no stale battery")
            check(app.code("control.claim") == "ROBOT_OFFLINE",
                  "board down: state says offline, no old values, no control")


if __name__ == "__main__":
    main()
