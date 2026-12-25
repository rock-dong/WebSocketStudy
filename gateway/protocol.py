"""Protocol v1: everything that may enter the gateway. See PROTOCOL.md."""
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

VERSION = 1
SUBPROTOCOL = "dog.v1"
Channel = Literal["state", "motors", "battery", "system", "map"]
Rate = Annotated[float, Field(ge=0.1, le=50)]
Coordinate = Annotated[float, Field(ge=-5, le=5)]


class Refused(Exception):
    """A request the gateway will not carry out. Becomes an ack with ok=false."""

    def __init__(self, code, message="", ref=None):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.ref = code, message, ref


class Data(BaseModel):
    # Strict on input: no extra fields, no "1.0" for a number, no NaN or Infinity.
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class NoData(Data):
    pass


class Auth(Data):
    token: str = Field(max_length=200)


class Ping(Data):
    t: float


class Subscribe(Data):
    channels: dict[Channel, Rate]     # channel -> maximum rate in Hz
    flow: bool = False                # true: send the next one only after telemetry.ack


class Unsubscribe(Data):
    channels: list[Channel]


class TelemetryAck(Data):
    channel: Channel
    seq: int


class Lease(Data):
    lease: str


class SetMode(Lease):
    mode: Literal["STAND", "WALK"]


class Move(Lease):
    vx: float = Field(ge=-0.6, le=0.6)    # forward, m/s
    vy: float = Field(ge=-0.4, le=0.4)    # left, m/s
    wz: float = Field(ge=-1.0, le=1.0)    # turn left, rad/s
    expires: float                        # server time, learned from ping


class Localize(Lease):
    x: Coordinate
    y: Coordinate
    yaw: float = Field(ge=-7, le=7)


class Navigate(Localize):
    request_id: str = Field(min_length=1, max_length=64)


class Cancel(Lease):
    task_id: str


class SimFault(Data):
    name: Literal["low_battery", "hot_motor", "clear"]


MESSAGES = {
    "auth": Auth,
    "ping": Ping,
    "state.get": NoData,
    "telemetry.subscribe": Subscribe,
    "telemetry.unsubscribe": Unsubscribe,
    "telemetry.ack": TelemetryAck,
    "control.claim": NoData,
    "control.heartbeat": Lease,
    "control.release": Lease,
    "robot.mode": SetMode,
    "robot.move": Move,
    "robot.stop": Lease,
    "estop.engage": NoData,
    "estop.reset": Lease,
    "map.start": Lease,
    "map.save": Lease,
    "nav.localize": Localize,
    "nav.go": Navigate,
    "nav.cancel": Cancel,
    "sim.fault": SimFault,            # simulation only
}


def parse(text):
    """Returns (id, type, data). Raises Refused."""
    try:
        msg = json.loads(text)
    except (ValueError, RecursionError):
        raise Refused("BAD_JSON", "not JSON") from None
    if not isinstance(msg, dict):
        raise Refused("BAD_MESSAGE", "expected an object")
    ref = msg.get("id")
    ref = ref if isinstance(ref, str) and 0 < len(ref) <= 64 else None
    if type(msg.get("v")) is not int or msg["v"] != VERSION:
        raise Refused("UNSUPPORTED_VERSION", f"this server speaks v{VERSION}", ref)
    if ref is None:
        raise Refused("BAD_MESSAGE", "id must be a string of 1-64 characters")
    if set(msg) - {"v", "type", "id", "data"}:
        raise Refused("BAD_MESSAGE", "unknown top-level field", ref)
    kind = msg.get("type")
    if not isinstance(kind, str) or kind not in MESSAGES:
        raise Refused("UNKNOWN_TYPE", f"unknown type {kind!r}"[:100], ref)
    try:
        data = MESSAGES[kind].model_validate(msg.get("data", {}))
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "data"
        raise Refused("BAD_MESSAGE", f"{where}: {first['msg']}"[:200], ref) from None
    return ref, kind, data


def ack(ref, data=None):
    return {"v": VERSION, "type": "ack", "ref": ref, "ok": True, "data": data or {}}


def error(ref, code, message=""):
    return {"v": VERSION, "type": "ack", "ref": ref, "ok": False,
            "error": {"code": code, "message": message}}
