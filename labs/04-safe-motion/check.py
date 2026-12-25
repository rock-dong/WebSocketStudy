"""Lab 04 check: every safety layer does its job."""
import sys
from pathlib import Path

from tools.dogclient import CommandError, DogClient
from tools.harness import Stack, check

sys.path.insert(0, str(Path(__file__).parent))
from drive import vanish, walker  # noqa: E402


def measure(board_args=(), gateway_args=()):
    with Stack() as stack:
        stack.board(*board_args)
        port = stack.gateway(*gateway_args)
        return vanish(f"ws://127.0.0.1:{port}/ws", limit=6)


def main():
    with Stack() as stack:
        stack.board()
        url = f"ws://127.0.0.1:{stack.gateway()}/ws"
        with walker(url) as app, DogClient(url) as other:
            x = app.state()["x"]
            app.drive(vx=0.3, seconds=1)
            app.wait(lambda: app.state()["x"] > x + 0.15, what="motion")
            check(True, "holding forward moves the robot")
            app.pump(0.6)
            check(app.state()["vx"] == 0, "deadman: no new move command, robot stops")
            check(other.code("control.claim") == "BUSY", "only one app has control")
            check(app.code("robot.move", lease=app.lease, vx=0.3, vy=0.0, wz=0.0,
                           expires=app.server_now() - 0.2) == "STALE", "an expired command is refused")
            other.request("estop.engage")
            check(app.code("robot.move", lease=app.lease, vx=0.3, vy=0.0, wz=0.0,
                           expires=app.server_now() + 0.5) == "ESTOPPED", "e-stop blocks motion")
            app.request("estop.reset", lease=app.lease)
            app.wait(lambda: not app.state()["estop"], what="reset")
            app.pump(0.3)
            check(app.state()["vx"] == 0, "nothing moves by itself after reset")
            app.heartbeat = False
            app.pump(3.4)
            check(other.code("control.claim") == "OK", "a silent owner loses the lease after 3 s")
            try:
                app.stop()
                check(False, "old lease is dead")
            except CommandError as error:
                check(error.code == "NOT_OWNER", "the old lease no longer works")

    normal = measure()
    check(normal is not None and normal < 0.25, "all layers: stop at once on disconnect")
    deadman = measure(gateway_args=("--break", "disconnect"))
    check(deadman is not None and 0.15 < deadman < 0.48, "without disconnect stop: deadman (0.3 s)")
    watchdog = measure(gateway_args=("--break", "disconnect,deadman"))
    check(watchdog is not None and 0.35 < watchdog < 0.8, "without deadman: board watchdog (0.5 s)")
    lease = measure(("--no-watchdog",), ("--break", "disconnect,deadman"))
    check(lease is not None and 1.5 < lease < 4, "without watchdog: only the lease (3 s)")
    nothing = measure(("--no-watchdog",), ("--break", "disconnect,deadman,lease"))
    check(nothing is None, "no layers: the robot walks on until e-stop")


if __name__ == "__main__":
    main()
