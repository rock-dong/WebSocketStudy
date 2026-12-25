"""Lab 01: text, binary, ping/pong and a clean close.  python labs/01-websocket-basics/client.py"""
import argparse
import struct
import time

from websockets.sync.client import connect


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="ws://127.0.0.1:8101")
    args = parser.parse_args()

    with connect(args.url, proxy=None) as ws:
        print("status:", ws.response.status_code, ws.response.reason_phrase)
        print("Sec-WebSocket-Accept:", ws.response.headers["Sec-WebSocket-Accept"])

        text = '{"vx": 0.25, "vy": 0.0, "wz": 0.0}'
        ws.send(text)
        print("text echo:", ws.recv(timeout=2))

        packed = struct.pack("<fff", 0.25, 0.0, 0.0)   # three 32-bit floats
        ws.send(packed)
        echoed = ws.recv(timeout=2)
        print(f"binary echo: {len(echoed)} bytes instead of {len(text)} ->", struct.unpack("<fff", echoed))

        started = time.perf_counter()
        ws.ping().wait(timeout=2)
        print(f"ping/pong: {(time.perf_counter() - started) * 1000:.1f} ms")

        ws.close(code=1000, reason="done")
        print("closed with", ws.close_code, ws.close_reason)


if __name__ == "__main__":
    main()
