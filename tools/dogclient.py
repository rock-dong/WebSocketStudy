"""A small synchronous client for protocol v1. Used by the lab scripts and checks."""
import json
import math
import time
import uuid

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

URL = "ws://127.0.0.1:8100/ws"


class CommandError(Exception):
    def __init__(self, error):
        super().__init__(f"{error['code']}: {error.get('message', '')}")
        self.code = error["code"]


class DogClient:
    def __init__(self, url=URL, token=None, heartbeat=True, ssl=None, verbose=False):
        options = {"ssl": ssl} if ssl else {}
        self.ws = connect(url, proxy=None, subprotocols=["dog.v1"], open_timeout=5,
                          close_timeout=2, **options)
        self.verbose, self.heartbeat = verbose, heartbeat
        self.telemetry, self.acks, self.tasks, self.events = {}, {}, {}, []
        self.lease, self.last_heartbeat = None, 0.0
        self.offset = self.rtt = 0.0
        self.flow = False
        self.hello = self.read(5)["data"]
        self.session = self.hello["session"]
        if token is not None:
            self.request("auth", token=token)
        if token is not None or not self.hello["auth_required"]:
            self.sync_clock()

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.close()

    def close(self):
        self.ws.close()

    # ---- transport ----------------------------------------------------------
    def send(self, kind, ref=None, **data):
        ref = ref or uuid.uuid4().hex[:8]
        message = {"v": 1, "type": kind, "id": ref, "data": data}
        if self.verbose and kind not in ("control.heartbeat", "telemetry.ack"):
            print("  ->", json.dumps(message))
        self.ws.send(json.dumps(message))
        return ref

    def read(self, timeout):
        """Receive one message and file it. Returns None on timeout."""
        try:
            message = json.loads(self.ws.recv(timeout=timeout))
        except TimeoutError:
            return None
        kind = message["type"]
        if kind == "telemetry":
            self.telemetry[message["channel"]] = message
            if self.flow:
                self.send("telemetry.ack", channel=message["channel"], seq=message["seq"])
        elif kind == "ack":
            self.acks[message["ref"]] = message
        elif kind == "task":
            self.tasks[message["data"]["task_id"]] = message["data"]
        elif kind == "event":
            self.events.append(message)
            del self.events[:-200]
        if self.verbose and kind not in ("telemetry", "hello"):
            print("  <-", json.dumps(message)[:300])
        return message

    def keep_alive(self):
        if self.heartbeat and self.lease and time.monotonic() - self.last_heartbeat > 1.0:
            self.last_heartbeat = time.monotonic()
            self.send("control.heartbeat", lease=self.lease)

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            self.keep_alive()
            self.read(min(left, 0.2))

    def wait(self, done, timeout=5.0, what="condition"):
        end = time.monotonic() + timeout
        while not (value := done()):
            if time.monotonic() > end:
                raise TimeoutError(f"timed out waiting for {what}")
            self.keep_alive()
            self.read(0.1)
        return value

    def reply(self, ref, timeout=5.0):
        self.wait(lambda: ref in self.acks, timeout, "ack")
        return self.acks.pop(ref)

    def request(self, kind, ref=None, timeout=5.0, **data):
        """Send and wait for the ack. Returns its data, or raises CommandError."""
        answer = self.reply(self.send(kind, ref, **data), timeout)
        if not answer["ok"]:
            raise CommandError(answer["error"])
        return answer["data"]

    def code(self, kind, **data):
        """Send and return "OK" or the error code. Handy for experiments."""
        try:
            self.request(kind, **data)
            return "OK"
        except CommandError as error:
            return error.code

    # ---- helpers ------------------------------------------------------------
    def sync_clock(self, tries=5):
        """Estimate server time, like NTP: assume the answer took half the round trip."""
        best = None
        for _ in range(tries):
            start = time.monotonic()
            data = self.request("ping", t=start)
            end = time.monotonic()
            if best is None or end - start < best:
                best = end - start
                self.rtt, self.offset = best, data["server_time"] - (start + end) / 2

    def server_now(self):
        return time.monotonic() + self.offset

    def subscribe(self, flow=False, **channels):
        self.flow = flow
        self.request("telemetry.subscribe", channels=channels, flow=flow)

    def state(self):
        return self.telemetry.get("state", {}).get("data", {})

    def claim(self):
        self.lease = self.request("control.claim")["lease"]
        self.last_heartbeat = time.monotonic()
        return self.lease

    def release(self):
        self.request("control.release", lease=self.lease)
        self.lease = None

    def mode(self, mode):
        self.request("robot.mode", lease=self.lease, mode=mode)
        if "state" in self.telemetry:
            self.wait(lambda: self.state().get("mode") == mode, what=f"mode {mode}")

    def move(self, vx=0.0, vy=0.0, wz=0.0, ttl=0.5, ref=None):
        return self.send("robot.move", ref, lease=self.lease, vx=vx, vy=vy, wz=wz,
                         expires=self.server_now() + ttl)

    def drive(self, vx=0.0, vy=0.0, wz=0.0, seconds=1.0):
        """Repeat the move at 10 Hz, as a held button does. Returns error codes seen."""
        errors = []
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            ref = self.move(vx, vy, wz)
            self.pump(0.1)
            answer = self.acks.pop(ref, None)
            if answer and not answer["ok"]:
                errors.append(answer["error"]["code"])
        return errors

    def stop(self):
        self.request("robot.stop", lease=self.lease)

    def toward_center(self, speed):
        """Forward or backward, whichever leads away from the walls of the simulated room."""
        s = self.state()
        facing_out = s["x"] * math.cos(s["yaw"]) + s["y"] * math.sin(s["yaw"]) > 0
        return -speed if facing_out else speed


__all__ = ["DogClient", "CommandError", "ConnectionClosed", "URL"]
