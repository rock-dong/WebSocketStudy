"""Lab 05: what happens when the app reads more slowly than the gateway sends?

python labs/05-telemetry/slow_client.py --slow 0.2          lag grows
python labs/05-telemetry/slow_client.py --slow 0.2 --flow   lag stays small
"""
import argparse
import time

from tools.dogclient import URL, DogClient


def run(url=URL, slow=0.2, flow=False, seconds=6.0, show=print):
    """Returns the age (s) of the last state message shown."""
    with DogClient(url, heartbeat=False) as app:
        app.subscribe(flow=flow, state=20)
        end, lag, count = time.monotonic() + seconds, 0.0, 0
        while time.monotonic() < end:
            time.sleep(slow)                       # a busy UI thread: handle one message, slowly
            message = app.read(1.0)
            if message and message["type"] == "telemetry":
                count += 1
                lag = app.server_now() - message["stamp"]
                if count % 5 == 0:
                    show(f"seq {message['seq']:4}  data is {lag * 1000:6.0f} ms old")
        return lag


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    parser.add_argument("--slow", type=float, default=0.2, help="seconds spent on each message")
    parser.add_argument("--flow", action="store_true", help="ask for the next one only when ready")
    args = parser.parse_args()
    run(args.url, args.slow, args.flow)
