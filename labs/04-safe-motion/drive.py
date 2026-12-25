"""Lab 04: experiments with safe motion control.

python labs/04-safe-motion/drive.py walk          hold forward for 2 s, then release
python labs/04-safe-motion/drive.py second-user   a second app tries to take over
python labs/04-safe-motion/drive.py stale         send commands that are too old
python labs/04-safe-motion/drive.py vanish        the app disappears while walking: how long until stop?
python labs/04-safe-motion/drive.py estop         emergency stop from another app
"""
import argparse
import math
import time

from tools.dogclient import URL, DogClient


def walker(url, **options):
    client = DogClient(url, **options)
    client.subscribe(state=20)
    client.claim()
    client.mode("WALK")
    return client


def walk(url):
    with walker(url) as app:
        x, y = app.state()["x"], app.state()["y"]
        errors = app.drive(vx=app.toward_center(0.3), seconds=2)
        app.stop()
        app.pump(0.3)
        moved = math.dist((x, y), (app.state()["x"], app.state()["y"]))
        print(f"moved {moved:.2f} m, vx now {app.state()['vx']}, errors {errors}")
        app.release()


def second_user(url):
    with walker(url) as first, DogClient(url) as second:
        print("second claim ->", second.code("control.claim"))
        print("second move with a guessed lease ->",
              second.code("robot.move", lease="12345678", vx=0.3, vy=0.0, wz=0.0,
                          expires=second.server_now() + 0.5))
        first.release()


def stale(url):
    with walker(url) as app:
        for label, age in (("fresh", 0.5), ("0.2 s too old", -0.2), ("10 s in the future", 10)):
            print(f"{label:20} ->", app.code("robot.move", lease=app.lease, vx=0.3, vy=0.0, wz=0.0,
                                             expires=app.server_now() + age))
        app.stop()
        app.release()


def vanish(url, limit=8.0):
    """Returns how many seconds the robot kept moving, or None if it never stopped."""
    with DogClient(url) as observer:
        observer.subscribe(state=50)
        app = walker(url)
        app.drive(vx=0.3, seconds=1)
        app.move(vx=0.3)
        app.close()                       # no stop message: like a crashed app
        started = time.monotonic()
        observer.pump(0.05)
        while observer.state().get("vx", 0) != 0:
            if time.monotonic() - started > limit:
                print(f"STILL WALKING after {limit:.0f} s. Pressing e-stop.")
                observer.request("estop.engage")
                print("Stopped. The dead app still holds control, so restart the board and gateway now.")
                return None
            observer.pump(0.02)
        seconds = time.monotonic() - started
        print(f"app vanished, robot stopped after {seconds:.2f} s")
        return seconds


def estop(url):
    with walker(url) as driver, DogClient(url) as bystander:
        driver.drive(vx=0.3, seconds=1)
        print("bystander e-stop ->", bystander.code("estop.engage"))
        print("driver move ->", driver.drive(vx=0.3, seconds=0.5)[:1], "vx =", driver.state()["vx"])
        print("driver WALK ->", driver.code("robot.mode", lease=driver.lease, mode="WALK"))
        print("driver reset ->", driver.code("estop.reset", lease=driver.lease))
        driver.pump(0.3)
        print("vx after reset =", driver.state()["vx"], "(no motion until a new command)")
        driver.release()


SCENARIOS = {"walk": walk, "second-user": second_user, "stale": stale, "vanish": vanish, "estop": estop}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("--url", default=URL)
    args = parser.parse_args()
    SCENARIOS[args.scenario](args.url)
