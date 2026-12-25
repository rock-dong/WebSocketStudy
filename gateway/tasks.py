"""Long-running navigation tasks. A task belongs to the robot, not to a connection."""
from .protocol import Refused

FINAL = {"succeeded", "canceled", "aborted", "rejected"}


class Tasks:
    def __init__(self, keep=20):
        self.items = {}          # task_id -> task, oldest first
        self.keep = keep
        self.count = 0

    def find(self, request_id, goal):
        """A repeated request_id returns the first task, so a resend never drives twice."""
        for task in self.items.values():
            if task["request_id"] == request_id:
                if task["goal"] != goal:
                    raise Refused("BAD_MESSAGE", "request_id was already used for another goal")
                return task
        return None

    def active(self):
        return next((t for t in self.items.values() if t["state"] not in FINAL), None)

    def create(self, request_id, goal):
        if self.active():
            raise Refused("TASK_ACTIVE", "cancel the current task first")
        self.count += 1
        task = {"task_id": f"nav-{self.count}", "request_id": request_id, "goal": goal,
                "state": "pending", "distance": None}
        self.items[task["task_id"]] = task
        while len(self.items) > self.keep:
            del self.items[next(iter(self.items))]
        return task

    def update(self, task_id, **changes):
        """Returns the task if something changed. A finished task never changes again."""
        task = self.items.get(task_id)
        if not task or task["state"] in FINAL:
            return None
        task.update(changes)
        return task
