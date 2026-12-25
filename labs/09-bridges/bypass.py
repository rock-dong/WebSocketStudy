"""Lab 09: go around the safety rules of our gateway, through rosbridge.

Run while the board, the gateway and rosbridge are all running.
python labs/09-bridges/bypass.py
"""
import argparse
import sys
import time
from pathlib import Path

from tools.dogclient import URL, DogClient

sys.path.insert(0, str(Path(__file__).parent))
from rosbridge_client import Rosbridge  # noqa: E402


def demo(url, bridge_url, show=print):
    results = []
    with DogClient(url) as owner, Rosbridge(bridge_url, origin="http://any-web-site.example") as other:
        owner.subscribe(state=20)
        owner.claim()
        owner.mode("WALK")

        other.drive(0.3, 1.0)
        owner.pump(0.1)
        results.append(owner.state()["vx"])
        show(f"1. our gateway: {owner.session} has control. rosbridge client drives anyway: vx={results[-1]}")

        owner.request("estop.engage")
        other.drive(0.3, 0.6)
        owner.pump(0.3)
        results.append(owner.state()["vx"])
        show(f"2. e-stop engaged. rosbridge drives: vx={results[-1]} (the board refuses)")

        other.send(op="publish", topic="/dog/estop", type="std_msgs/msg/Bool", msg={"data": False})
        time.sleep(0.5)
        other.call("/dog/set_mode", data=True)
        other.drive(0.3, 1.0)
        owner.pump(0.2)
        results.append(owner.state()["vx"])
        show(f"3. rosbridge publishes estop=false, then drives: vx={results[-1]}")

        owner.pump(0.8)
        owner.request("estop.reset", lease=owner.lease)      # clear the gateway's own flag
        owner.release()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    parser.add_argument("--bridge", default="ws://127.0.0.1:9090")
    args = parser.parse_args()
    demo(args.url, args.bridge)
