"""Who may move the robot, and for how long. Pure Python; only the asyncio loop calls it."""
import secrets

from .protocol import Refused

LEASE_TTL = 3.0      # control is lost after this long without a message from the owner
DEADMAN = 0.3        # motion stops after this long without a new move command
MAX_EXPIRY = 1.0     # a move may not be valid further into the future than this


class Control:
    def __init__(self, stop_robot, broken=()):
        self.stop_robot = stop_robot
        self.broken = set(broken)          # safety layers switched off for Lab 04
        self.owner = self.lease = None
        self.lease_until = self.deadman_at = 0.0

    def claim(self, who, now):
        if self.owner and self.owner != who:
            raise Refused("BUSY", f"session {self.owner} has control")
        if self.owner != who:
            self.owner, self.lease = who, secrets.token_hex(4)
        self.renew(now)
        return self.lease

    def require(self, who, lease):
        if who != self.owner or lease != self.lease:
            raise Refused("NOT_OWNER", "claim control first")

    def renew(self, now):
        self.lease_until = now + LEASE_TTL

    def check_expiry(self, expires, now):
        if "expiry" in self.broken:
            return
        if expires <= now:
            raise Refused("STALE", f"command expired {(now - expires) * 1000:.0f} ms ago")
        if expires > now + MAX_EXPIRY:
            raise Refused("BAD_MESSAGE", "expires is too far in the future")

    def moved(self, moving, now):
        self.deadman_at = now + DEADMAN if moving else 0.0

    def stop(self):
        self.deadman_at = 0.0
        self.stop_robot()

    def release(self, who):
        if who is None or who != self.owner:
            return False
        self.owner = self.lease = None
        self.stop()
        return True

    def disconnect(self, who):
        if "disconnect" in self.broken:
            return False
        return self.release(who)

    def tick(self, now):
        """Returns what just timed out."""
        events = []
        if self.owner and now >= self.lease_until and "lease" not in self.broken:
            self.release(self.owner)
            events.append("lease_expired")
        if self.deadman_at and now >= self.deadman_at and "deadman" not in self.broken:
            self.stop()
            events.append("deadman")
        return events
