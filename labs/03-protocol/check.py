"""Lab 03 check."""
import sys
from pathlib import Path

from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from tools.harness import Stack, check

sys.path.insert(0, str(Path(__file__).parent))
from try_protocol import run  # noqa: E402


def main():
    with Stack() as stack:
        stack.board()
        port = stack.gateway()
        url = f"ws://127.0.0.1:{port}/ws"
        results = run(url, show=lambda *_: None)
        codes = {title: (reply.get("error") or {}).get("code", "OK") for title, reply in results.items()}
        expected = {"not JSON": "BAD_JSON", "old version": "UNSUPPORTED_VERSION",
                    "no id": "BAD_MESSAGE", "unknown type": "UNKNOWN_TYPE",
                    "number sent as text": "BAD_MESSAGE", "extra field": "BAD_MESSAGE",
                    "move without control": "NOT_OWNER", "too fast": "BAD_MESSAGE",
                    "good ping": "OK", "same id again": "OK"}
        check(codes == expected, f"error codes are as documented")
        check(results["same id again"].get("duplicate") is True, "a repeated id is not executed twice")

        with connect(url, proxy=None, subprotocols=["dog.v1"]) as ws:
            check(ws.subprotocol == "dog.v1", "subprotocol dog.v1 is negotiated")
        try:
            connect(url, proxy=None, origin="http://evil.example")
            check(False, "foreign origin refused")
        except (InvalidStatus, ConnectionClosed):
            check(True, "a page from another origin is refused")
        with connect(url, proxy=None) as ws:
            ws.recv(timeout=2)
            ws.send("x" * 5000)
            try:
                ws.recv(timeout=3)
            except ConnectionClosed:
                pass
            check(ws.close_code == 1009, "a 5000-byte message closes with 1009")


if __name__ == "__main__":
    main()
