"""What goes out to the apps: per-client outbox and alert rules. Pure Python."""
from collections import deque

from .protocol import VERSION

RELIABLE_LIMIT = 200
ON_CHANGE = {"map"}       # sent only when the value changed
ACK_TIMEOUT = 2.0


class Channels:
    """The newest value of each telemetry channel, shared by all clients."""

    def __init__(self):
        self.values = {}                       # name -> (version, stamp, data)

    def set(self, name, data, stamp):
        old = self.values.get(name)
        if old and name in ON_CHANGE and old[2] == data:
            return
        self.values[name] = (old[0] + 1 if old else 1, stamp, data)

    def get(self, name):
        value = self.values.get(name)
        return value[2] if value else None


class Outbox:
    """Two kinds of traffic for one client.

    reliable  acks, events, task updates: queued in order, never dropped
    latest    telemetry: only the newest value matters, older ones are skipped
    """

    def __init__(self):
        self.reliable = deque()
        self.subs = {}

    def push(self, message):
        """False means the client is too slow and should be disconnected."""
        if len(self.reliable) >= RELIABLE_LIMIT:
            return False
        self.reliable.append(message)
        return True

    def subscribe(self, channel, hz, flow, now):
        old = self.subs.get(channel)
        self.subs[channel] = {"period": 1.0 / hz, "next": now, "flow": flow, "waiting": None,
                              "sent_at": 0.0, "seq": old["seq"] if old else 0, "version": 0}

    def unsubscribe(self, channel):
        self.subs.pop(channel, None)

    def acked(self, channel, seq):
        sub = self.subs.get(channel)
        if sub and sub["waiting"] == seq:
            sub["waiting"] = None

    def collect(self, now, channels):
        """Everything that should be sent right now."""
        messages = list(self.reliable)
        self.reliable.clear()
        for name, sub in self.subs.items():
            value = channels.values.get(name)
            if not value or now < sub["next"]:
                continue
            if sub["waiting"] is not None and now - sub["sent_at"] < ACK_TIMEOUT:
                continue                       # flow control: client is still busy
            version, stamp, data = value
            if name in ON_CHANGE and version == sub["version"]:
                continue
            sub["seq"] += 1
            sub["version"], sub["sent_at"] = version, now
            sub["waiting"] = sub["seq"] if sub["flow"] else None
            sub["next"] = max(sub["next"] + sub["period"], now)
            messages.append({"v": VERSION, "type": "telemetry", "channel": name,
                             "seq": sub["seq"], "stamp": stamp, "data": data})
        return messages


#        code            level       message                  raise when         clear when
RULES = [("BATTERY_LOW", "warning",  "Battery below 20%",     "battery", lambda v: v < 20, lambda v: v >= 25),
         ("MOTOR_HOT",   "critical", "Motor temperature high", "motor", lambda v: v >= 75, lambda v: v < 70),
         ("CPU_HIGH",    "warning",  "Gateway CPU above 95%", "cpu",     lambda v: v >= 95, lambda v: v < 80),
         ("ROBOT_OFFLINE", "critical", "No data from the robot", "offline", lambda v: v, lambda v: not v)]


class Alerts:
    """Raise once, clear once. Separate thresholds (hysteresis) stop flickering."""

    def __init__(self):
        self.active = {}

    def update(self, values):
        changes = []
        for code, level, message, key, raised, cleared in RULES:
            value = values.get(key)
            if value is None:
                continue
            alert = {"code": code, "level": level, "message": message}
            if code not in self.active and raised(value):
                self.active[code] = alert
                changes.append(("raised", alert))
            elif code in self.active and cleared(value):
                del self.active[code]
                changes.append(("cleared", alert))
        return changes
