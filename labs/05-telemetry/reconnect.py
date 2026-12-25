"""Lab 05: a client that survives a gateway restart.

python labs/05-telemetry/reconnect.py        then stop and restart the gateway
"""
import argparse
import random
import time

from tools.dogclient import URL, ConnectionClosed, DogClient


def session(url, show, until):
    """One connection: log in again, subscribe again, ask for the full state, then follow."""
    with DogClient(url) as app:
        snapshot = app.request("state.get")
        show(f"connected as {app.session}: owner={snapshot['owner']} "
             f"tasks={[t['task_id'] + ':' + t['state'] for t in snapshot['tasks']]} "
             f"alerts={[a['code'] for a in snapshot['alerts']]}")
        app.subscribe(state=2, battery=1)
        while not until():
            app.pump(1.0)
            state = app.state()
            if state:
                show(f"  online={state['online']} mode={state.get('mode')} x={state.get('x')}")


def follow(url=URL, show=print, until=lambda: False):
    delay = 0.5
    while not until():
        connected = time.monotonic()
        try:
            session(url, show, until)
        except (OSError, ConnectionClosed, TimeoutError) as error:
            if time.monotonic() - connected > 5:
                delay = 0.5                        # it worked for a while: start again
            wait = delay * random.uniform(0.5, 1.0)   # jitter: clients must not retry in step
            show(f"lost ({type(error).__name__}); retry in {wait:.1f} s")
            time.sleep(wait)
            delay = min(delay * 2, 8.0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    try:
        follow(parser.parse_args().url)
    except KeyboardInterrupt:
        pass
