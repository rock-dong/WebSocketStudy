"""Lab 01 check (no ROS needed)."""
import sys
from pathlib import Path

from websockets.sync.client import connect

from tools.harness import Stack, check, free_port, wait_port

sys.path.insert(0, str(Path(__file__).parent))
from watch import watch  # noqa: E402

LAB = "labs/01-websocket-basics"


def main():
    echo_port, raw_port, hole_port = free_port(), free_port(), free_port()
    with Stack() as stack:
        stack.start("echo", f"{LAB}/echo_server.py", "--port", str(echo_port), "--tick")
        stack.start("raw", f"{LAB}/raw_server.py", "--port", str(raw_port))
        stack.start("hole", f"{LAB}/blackhole.py", "--port", str(hole_port),
                    "--target", str(echo_port), "--after", "1.5")
        for port in (echo_port, raw_port, hole_port):
            wait_port(port)

        with connect(f"ws://127.0.0.1:{raw_port}", proxy=None) as ws:
            for size in (5, 300):   # 300 needs the 16-bit length field
                ws.send("x" * size)
                check(ws.recv(timeout=2) == "you said: " + "x" * size, f"raw server: {size}-char frame")
            check(ws.ping().wait(timeout=2), "raw server: ping is answered")
        check(ws.close_code == 1000, "raw server: clean close 1000")

        url = f"ws://127.0.0.1:{hole_port}"
        check(watch(url, ping=0, seconds=4) is None, "without ping, a dead link still looks open")
        check(watch(url, ping=1, seconds=8) is not None, "with ping, the dead link is detected")


if __name__ == "__main__":
    main()
