"""Lab 02 check."""
import json
import threading
import time

from websockets.sync.client import connect

from tools.harness import Stack, check, free_port, http_json, wait_until


def read(ws, wanted):
    while True:
        msg = json.loads(ws.recv(timeout=5))
        if wanted(msg):
            return msg


def longest_gap(port):
    """Client B measures gaps in its telemetry while client A asks for a mode change."""
    url = f"ws://127.0.0.1:{port}/ws"
    with connect(url, proxy=None) as a, connect(url, proxy=None) as b:
        gaps = []

        def listen():
            last = time.monotonic()
            end = last + 3.5
            while time.monotonic() < end:
                b.recv(timeout=5)
                gaps.append(time.monotonic() - last)
                last = time.monotonic()

        listener = threading.Thread(target=listen)
        listener.start()
        time.sleep(0.5)
        a.send(json.dumps({"type": "mode", "walk": True}))
        read(a, lambda m: m["type"] == "reply")
        listener.join()
        return max(gaps)


def start(stack, *args):
    port = free_port()
    stack.start("lab02", "labs/02-first-bridge/gateway.py", "--port", str(port), *args)
    wait_until(lambda: http_json(f"http://127.0.0.1:{port}/api/health")["online"], what="bridge")
    return port


def main():
    with Stack() as stack:
        stack.board()
        port = start(stack)
        with connect(f"ws://127.0.0.1:{port}/ws", proxy=None) as ws:
            ws.send(json.dumps({"type": "mode", "walk": True}))
            check(read(ws, lambda m: m["type"] == "reply")["ok"], "mode change returns a result")
            x = read(ws, lambda m: m.get("mode") == "WALK")["x"]
            for _ in range(8):
                ws.send(json.dumps({"type": "move", "vx": 0.3}))
                time.sleep(0.1)
            read(ws, lambda m: m["type"] == "state" and m["x"] > x + 0.1)
            check(True, "velocity command moves the robot, position comes back")
        check(longest_gap(port) < 0.8, "correct bridge: other clients keep receiving")
        stack.stop("lab02")
        port = start(stack, "--block")
        check(longest_gap(port) > 1.5, "--block: one blocking call freezes every client")


if __name__ == "__main__":
    main()
