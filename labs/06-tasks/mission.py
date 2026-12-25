"""Lab 06: mapping, localization and navigation over WebSocket.

python labs/06-tasks/mission.py             map -> localize -> navigate
python labs/06-tasks/mission.py --cancel    cancel after 2 s
python labs/06-tasks/mission.py --drop      the app disconnects during navigation and comes back
"""
import argparse
import time
import uuid

from tools.dogclient import URL, DogClient


def connect(url):
    app = DogClient(url)
    app.subscribe(state=10, map=1)
    app.claim()
    return app


def build_map(app, show=print):
    app.mode("WALK")
    app.request("map.start", lease=app.lease)
    show("mapping: walking forward and turning")
    app.drive(vx=0.5, seconds=2)
    app.drive(wz=1.0, seconds=1.5)
    app.stop()
    app.pump(1.2)
    show(app.request("map.save", lease=app.lease)["result"])
    app.wait(lambda: app.state()["map_saved"], what="saved map")
    state = app.state()
    app.request("nav.localize", lease=app.lease, x=state["x"], y=state["y"], yaw=state["yaw"])
    app.wait(lambda: app.state()["localized"], what="localization")
    show("localized")


def watch(app, task_id, show=print, seconds=30):
    last = None
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.pump(0.2)
        task = app.tasks.get(task_id)
        if task:
            # Print on a state change, and about every 0.5 m.
            key = task["state"], task["distance"] and round(task["distance"] * 2)
            if key != last:
                last = key
                show(f"  {task_id} {task['state']:10} {task['distance']} m to go")
        if task and task["state"] not in ("pending", "running"):
            return task["state"]
    raise TimeoutError("task did not finish")


def go(app, x, y, request_id=None):
    return app.request("nav.go", lease=app.lease, request_id=request_id or uuid.uuid4().hex,
                       x=float(x), y=float(y), yaw=0.0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    parser.add_argument("--cancel", action="store_true")
    parser.add_argument("--drop", action="store_true")
    args = parser.parse_args()

    app = connect(args.url)
    build_map(app)
    state = app.state()
    x = -2.0 if state["x"] > 0 else 2.0                 # a goal on the far side
    request_id = uuid.uuid4().hex
    task = go(app, x, -2.0, request_id)
    print(f"goal ({x}, -2.0) accepted as {task['task_id']}")
    print("manual move while navigating ->", app.drive(vx=0.3, seconds=0.2)[:1])

    if args.cancel:
        app.pump(2)
        app.request("nav.cancel", lease=app.lease, task_id=task["task_id"])
    elif args.drop:
        app.pump(1)
        app.close()
        print("app disconnected. The robot continues...")
        time.sleep(2)
        app = connect(args.url)
        found = app.request("state.get")["tasks"][-1]
        print(f"reconnected: {found['task_id']} is {found['state']}, {found['distance']} m to go")
        again = go(app, x, -2.0, request_id)
        print(f"resent the same request_id -> same task {again['task_id']}, no second drive")
        app.tasks[again["task_id"]] = again

    print("finished:", watch(app, task["task_id"]))
    app.release()
    app.close()


if __name__ == "__main__":
    main()
