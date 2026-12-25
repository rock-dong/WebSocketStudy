"""Lab 08: the life of a mobile app, as a script.

python -m gateway --auth                  (terminal B)
python labs/08-mobile/phone_sim.py
"""
import argparse
import os

from tools.dogclient import URL, DogClient


def life(url=URL, token="operator-demo", show=print):
    app = DogClient(url, token=token)
    app.subscribe(state=5, battery=0.5)
    app.claim()
    app.mode("WALK")
    app.drive(vx=0.3, seconds=1.5)
    show(f"1. driving: vx={app.state()['vx']}")

    app.stop()                        # the app goes to the background: stop, then give up control
    app.release()
    app.pump(0.5)
    show(f"2. background: vx={app.state()['vx']} owner={app.state()['owner']}")

    app.claim()
    app.move(vx=0.3)
    old_session, old_lease = app.session, app.lease
    app.ws.socket.close()             # network switch: the socket dies without a close frame

    app = DogClient(url, token=token)   # a new connection: log in and subscribe again
    app.subscribe(state=5)
    app.pump(0.8)
    show(f"3. reconnected {old_session} -> {app.session}: vx={app.state()['vx']} owner={app.state()['owner']}")
    show(f"4. the old lease -> {app.code('robot.stop', lease=old_lease)}")
    app.claim()
    show(f"5. claimed again: owner is me = {app.lease is not None}")
    app.release()
    app.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    args = parser.parse_args()
    life(args.url, os.environ.get("DOG_OPERATOR_TOKEN", "operator-demo"))
