"""Lab 01: does your client notice a dead link?

python labs/01-websocket-basics/watch.py --ping 0     # no keepalive
python labs/01-websocket-basics/watch.py --ping 1     # ping every 1 s, wait 1 s for the pong
"""
import argparse
import logging
import time

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

# The library logs a traceback when a keepalive fails. Here that failure is the lesson.
logging.getLogger("websockets").setLevel(logging.CRITICAL)


def watch(url, ping, seconds):
    """Returns the close code, or None if the connection still looks open at the end."""
    keepalive = ping or None
    ws = connect(url, proxy=None, ping_interval=keepalive, ping_timeout=keepalive, close_timeout=0.5)
    started = last = time.monotonic()
    try:
        while time.monotonic() - started < seconds:
            try:
                message = ws.recv(timeout=1)
                last = time.monotonic()
                print(f"{last - started:5.1f}s  got {message}")
            except TimeoutError:
                print(f"{time.monotonic() - started:5.1f}s  silent for {time.monotonic() - last:.1f}s,"
                      f" state={ws.state.name}")
        return None
    except ConnectionClosed as error:
        print(f"{time.monotonic() - started:5.1f}s  DETECTED: {error}")
        return ws.close_code
    finally:
        ws.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="ws://127.0.0.1:8103")
    parser.add_argument("--ping", type=float, default=0)
    parser.add_argument("--seconds", type=float, default=15)
    args = parser.parse_args()
    try:
        watch(args.url, args.ping, args.seconds)
    except KeyboardInterrupt:
        pass
