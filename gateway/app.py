"""The gateway. One asyncio loop owns all state; ROS runs on its own thread (ros.py)."""
import asyncio
import json
import logging
import secrets
import time
from collections import OrderedDict
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import psutil
from fastapi import FastAPI, Header, HTTPException, WebSocket
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import protocol
from .control import DEADMAN, LEASE_TTL, Control
from .protocol import SUBPROTOCOL, VERSION, Refused
from .tasks import Tasks
from .telemetry import Alerts, Channels, Outbox

log = logging.getLogger("uvicorn.error")
WEB = Path(__file__).resolve().parents[1] / "web"
AUTH_TIMEOUT = 5.0
# A viewer may watch, and may always press stop.
VIEWER_ALLOWED = {"ping", "state.get", "telemetry.subscribe", "telemetry.unsubscribe",
                  "telemetry.ack", "estop.engage"}
# These wait for the board. They run beside the reader so that e-stop is never queued behind them.
SLOW = {"robot.mode", "map.start", "map.save", "nav.go"}


class Session:
    """One WebSocket connection."""

    def __init__(self, role):
        self.id = secrets.token_hex(3)
        self.role = role                  # None until authenticated
        self.outbox = Outbox()
        self.replies = OrderedDict()      # request id -> ack, to answer duplicates
        self.budget, self.budget_at = 100.0, time.monotonic()
        self.close_with = None            # (code, reason)

    def send(self, message):
        if not self.outbox.push(message):
            self.close_with = (1013, "slow consumer")

    def within_rate(self, now):
        self.budget = min(100.0, self.budget + (now - self.budget_at) * 60)
        self.budget_at = now
        self.budget -= 1
        return self.budget >= 0


class Gateway:
    def __init__(self, robot, tokens=None, broken=(), trace=None):
        self.robot = robot
        self.tokens = tokens or {}        # token -> role; empty means no login
        self.control = Control(robot.velocity, broken)
        self.channels = Channels()
        self.alerts = Alerts()
        self.tasks = Tasks()
        self.handles = {}                 # task_id -> ROS goal handle
        self.sessions = {}
        self.jobs = set()                 # slow requests still waiting for the board
        self.estopped = False
        self.online = False
        self.state = {}
        self.trace_file = None
        if trace:
            Path(trace).parent.mkdir(parents=True, exist_ok=True)
            self.trace_file = open(trace, "a", buffering=1)

    # ---- outgoing -----------------------------------------------------------
    def broadcast(self, message):
        for session in self.sessions.values():
            if session.role:
                session.send(message)

    def event(self, name, **data):
        self.broadcast({"v": VERSION, "type": "event", "name": name, "data": data})
        self.trace(event=name, **data)

    def trace(self, **record):
        if self.trace_file:
            record = {"t": round(time.time(), 3), **record}
            self.trace_file.write(json.dumps(record) + "\n")

    def task_changed(self, task_id, **changes):
        task = self.tasks.update(task_id, **changes)
        if task:
            self.broadcast({"v": VERSION, "type": "task", "data": dict(task)})
            if "state" in changes:
                self.trace(event="task", task_id=task_id, state=changes["state"])

    def full_state(self):
        """Everything a client needs after it (re)connects."""
        return {"server_time": time.monotonic(), "state": self.channels.get("state"),
                "battery": self.channels.get("battery"), "motors": self.channels.get("motors"),
                "alerts": list(self.alerts.active.values()),
                "tasks": [dict(t) for t in self.tasks.items.values()],
                "owner": self.control.owner}

    # ---- periodic work ------------------------------------------------------
    def is_estopped(self):
        return self.estopped or bool(self.state.get("estop"))

    def tick(self, now, system):
        snap = self.robot.snapshot(now)
        if snap["online"] != self.online:
            self.online = snap["online"]
            self.event("robot", online=self.online)
        self.state = snap["state"]
        owner = self.control.owner
        for reason in self.control.tick(now):
            if reason == "lease_expired":
                self.event("control", owner=None, reason=reason)
            elif owner in self.sessions:
                self.sessions[owner].send(
                    {"v": VERSION, "type": "event", "name": "motion_stopped", "data": {"reason": reason}})
                self.trace(event="deadman", session=owner)
        if not self.online:
            if self.control.release(self.control.owner):
                self.event("control", owner=None, reason="robot_offline")
            task = self.tasks.active()
            if task:
                self.task_changed(task["task_id"], state="aborted")

        state = {**snap["state"], "online": self.online, "owner": self.control.owner,
                 "estop": self.is_estopped()}
        self.channels.set("state", state, now)
        self.channels.set("battery", snap["battery"], now)
        self.channels.set("motors", snap["motors"], now)
        if snap["map"]:
            self.channels.set("map", snap["map"], now)
        if system:
            self.channels.set("system", system, now)
        temps = [m["temp"] for m in snap["motors"] or [] if m["temp"] is not None]
        values = {"offline": not self.online, "motor": max(temps, default=None),
                  "battery": (snap["battery"] or {}).get("percent"),
                  "cpu": (system or {}).get("cpu")}
        for change, alert in self.alerts.update(values):
            self.event("alert", state=change, **alert)

    async def run(self):
        next_system = 0.0
        psutil.cpu_percent()
        while True:
            now = time.monotonic()
            system = None
            if now >= next_system:
                next_system = now + 1
                system = {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent,
                          "disk": psutil.disk_usage("/").percent,
                          "uptime": int(time.time() - psutil.boot_time()),
                          "clients": len(self.sessions)}
            self.tick(now, system)
            await asyncio.sleep(0.02)

    # ---- incoming -----------------------------------------------------------
    async def receive(self, session, text):
        started = time.monotonic()
        try:
            ref, kind, data = protocol.parse(text)
        except Refused as refused:
            session.send(protocol.error(refused.ref, refused.code, refused.message))
            self.trace(session=session.id, id=refused.ref, ok=False, code=refused.code)
            return
        if kind == "telemetry.ack":                 # the one message without a reply
            if session.role:
                session.outbox.acked(data.channel, data.seq)
            return
        if kind != "estop.engage" and not session.within_rate(started):
            session.send(protocol.error(ref, "RATE_LIMITED", "slow down"))
            return
        if ref in session.replies:
            old = session.replies[ref]
            session.send({**old, "duplicate": True} if old else
                         protocol.error(ref, "IN_PROGRESS", "still working on this id"))
            return
        session.replies[ref] = None
        while len(session.replies) > 200:
            session.replies.popitem(last=False)
        work = self.answer(session, ref, kind, data, started)
        if kind in SLOW:
            # Owned by the gateway, not the session: a disconnect must not leave work half done.
            job = asyncio.create_task(work)
            self.jobs.add(job)
            job.add_done_callback(self.jobs.discard)
        else:
            await work

    async def answer(self, session, ref, kind, data, started):
        try:
            reply = protocol.ack(ref, await self.dispatch(session, kind, data))
        except Refused as refused:
            reply = protocol.error(ref, refused.code, refused.message)
        except Exception:
            log.exception("failed to handle %s", kind)
            reply = protocol.error(ref, "INTERNAL", "see the gateway log")
        session.replies[ref] = reply
        session.send(reply)
        if kind not in ("ping", "control.heartbeat"):
            self.trace(session=session.id, id=ref, type=kind, ok=reply["ok"],
                       code=reply.get("error", {}).get("code"),
                       ms=round((time.monotonic() - started) * 1000, 1))

    def login(self, session, token):
        role = next((role for known, role in self.tokens.items()
                     if secrets.compare_digest(known.encode(), token.encode())), None)
        if self.tokens and not role:
            session.close_with = (4401, "login failed")
            raise Refused("UNAUTHORIZED", "wrong token")
        session.role = role or "operator"
        return {"role": session.role}

    def require_robot(self):
        if not self.online:
            raise Refused("ROBOT_OFFLINE", "no data from the board")
        if self.is_estopped():
            raise Refused("ESTOPPED", "reset the e-stop first")

    async def dispatch(self, session, kind, data):
        now = time.monotonic()
        if kind == "auth":
            return self.login(session, data.token)
        if session.role is None:
            raise Refused("UNAUTHORIZED", "send auth first")
        if session.role == "viewer" and kind not in VIEWER_ALLOWED:
            raise Refused("FORBIDDEN", "a viewer cannot control the robot")

        if kind == "ping":
            return {"t": data.t, "server_time": now}
        if kind == "state.get":
            return self.full_state()
        if kind == "telemetry.subscribe":
            for channel, hz in data.channels.items():
                session.outbox.subscribe(channel, hz, data.flow, now)
            return {"channels": sorted(session.outbox.subs)}
        if kind == "telemetry.unsubscribe":
            for channel in data.channels:
                session.outbox.unsubscribe(channel)
            return {"channels": sorted(session.outbox.subs)}
        if kind == "estop.engage":                  # anyone may stop, no lease needed
            return self.engage_estop(session)
        if kind == "sim.fault":
            self.robot.fault(data.name)
            return {}
        if kind == "control.claim":
            if not self.online:
                raise Refused("ROBOT_OFFLINE", "no data from the board")
            lease = self.control.claim(session.id, now)
            self.event("control", owner=session.id, reason="claimed")
            return {"lease": lease, "ttl": LEASE_TTL, "deadman": DEADMAN}

        # Everything below changes the robot and needs the lease.
        self.control.require(session.id, data.lease)
        self.control.renew(now)
        if kind == "control.heartbeat":
            return {}
        if kind == "control.release":
            self.control.release(session.id)
            self.event("control", owner=None, reason="released")
            return {}
        if kind == "robot.stop":
            self.control.stop()
            return {}
        if kind == "estop.reset":
            self.estopped = False
            self.robot.estop(False)
            self.event("estop", engaged=False, by=session.id)
            return {}
        if kind == "nav.cancel":
            return self.cancel(data.task_id)

        if kind == "nav.go":                        # a resend must work even if the state moved on
            goal = {"x": data.x, "y": data.y, "yaw": data.yaw}
            known = self.tasks.find(data.request_id, goal)
            if known:
                return dict(known)
        self.require_robot()
        if self.tasks.active():
            raise Refused("TASK_ACTIVE", "cancel navigation first")

        if kind == "robot.move":
            self.control.check_expiry(data.expires, now)
            moving = any((data.vx, data.vy, data.wz))
            if moving and self.state.get("mode") != "WALK":
                raise Refused("NOT_IN_WALK", "switch to WALK first")
            self.robot.velocity(data.vx, data.vy, data.wz)
            self.control.moved(moving, now)
            return {}
        if kind == "robot.mode":
            self.control.stop()
            return await self.robot.set_mode(data.mode == "WALK")
        if kind == "map.start":
            return await self.robot.mapping(True)
        if kind == "map.save":
            return await self.robot.mapping(False)
        if kind == "nav.localize":
            if not self.state.get("map_saved"):
                raise Refused("NO_MAP", "build and save a map first")
            self.robot.initial_pose(data.x, data.y, data.yaw)
            return {}
        if kind == "nav.go":
            return await self.navigate(data.request_id, goal)
        raise Refused("UNKNOWN_TYPE", kind)

    async def navigate(self, request_id, goal):
        if not self.state.get("localized"):
            raise Refused("NOT_LOCALIZED", "set the initial pose first")
        if self.state.get("mode") != "WALK":
            raise Refused("NOT_IN_WALK", "switch to WALK first")
        task = self.tasks.create(request_id, goal)
        task_id = task["task_id"]
        self.control.stop()
        try:
            handle = await self.robot.navigate(
                goal["x"], goal["y"], goal["yaw"],
                on_feedback=lambda distance: self.task_changed(task_id, distance=distance),
                on_done=lambda state: self.task_changed(task_id, state=state))
        except Exception:
            self.task_changed(task_id, state="rejected")
            raise
        if handle is None:
            self.task_changed(task_id, state="rejected")
            raise Refused("REJECTED", "the board refused the goal")
        self.handles[task_id] = handle
        if self.is_estopped():                      # pressed while we were waiting
            self.robot.cancel(handle)
        self.task_changed(task_id, state="running")
        return dict(task)

    def cancel(self, task_id):
        task = self.tasks.items.get(task_id)
        if not task:
            raise Refused("NOT_FOUND", "no such task")
        if task_id in self.handles:
            self.robot.cancel(self.handles[task_id])
        return dict(task)

    def engage_estop(self, session):
        self.estopped = True
        self.control.stop()
        self.robot.estop(True)
        task = self.tasks.active()
        if task and task["task_id"] in self.handles:
            self.robot.cancel(self.handles[task["task_id"]])
        self.event("estop", engaged=True, by=session.id)
        return {}

    def disconnect(self, session):
        self.sessions.pop(session.id, None)
        if self.control.disconnect(session.id):
            self.event("control", owner=None, reason="disconnected")


def build(robot_factory, tokens=None, broken=(), trace=None, allowed_hosts=("localhost", "127.0.0.1"),
          terminals=None):
    gateway = None

    @asynccontextmanager
    async def lifespan(app):
        nonlocal gateway
        robot = robot_factory()
        gateway = Gateway(robot, tokens, broken, trace)
        job = asyncio.create_task(gateway.run())
        try:
            yield
        finally:
            job.cancel()
            with suppress(asyncio.CancelledError):
                await job
            gateway.control.stop()
            robot.close()

    app = FastAPI(title="Dog gateway (simulation)", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))

    @app.get("/api/health")
    async def health():
        return {"online": gateway.online, "owner": gateway.control.owner,
                "clients": len(gateway.sessions)}

    @app.get("/api/state")
    async def state(authorization: str = Header(default="")):
        token = authorization.removeprefix("Bearer ")
        if gateway.tokens and token not in gateway.tokens:
            raise HTTPException(401, "send Authorization: Bearer <token>")
        return gateway.full_state()

    @app.get("/")
    async def home():
        return RedirectResponse("/console/")

    @app.websocket("/ws")
    async def socket(ws: WebSocket):
        # Browsers always send Origin. Refuse pages that were not served by this gateway.
        origin = ws.headers.get("origin")
        scheme = "https" if ws.url.scheme == "wss" else "http"
        if origin and origin != f"{scheme}://{ws.headers.get('host')}":
            await ws.close(code=1008)
            return
        offered = ws.scope.get("subprotocols", [])
        await ws.accept(subprotocol=SUBPROTOCOL if SUBPROTOCOL in offered else None)
        session = Session(role=None if gateway.tokens else "operator")
        gateway.sessions[session.id] = session
        opened = time.monotonic()
        hello = {"v": VERSION, "type": "hello", "data": {
            "session": session.id, "server_time": opened, "auth_required": bool(gateway.tokens),
            "lease_ttl": LEASE_TTL, "deadman": DEADMAN}}

        async def writer():
            await ws.send_text(json.dumps(hello))
            while True:
                now = time.monotonic()
                for message in session.outbox.collect(now, gateway.channels):
                    await asyncio.wait_for(ws.send_text(json.dumps(message)), 5)
                if not session.role and now - opened > AUTH_TIMEOUT:
                    session.close_with = (4401, "login timeout")
                if session.close_with:
                    for message in session.outbox.collect(now, gateway.channels):
                        await ws.send_text(json.dumps(message))
                    await ws.close(*session.close_with)
                    return
                await asyncio.sleep(0.01)

        async def reader():
            while True:
                message = await ws.receive()
                if message["type"] == "websocket.disconnect":
                    return
                if message.get("text") is None:
                    session.send(protocol.error(None, "BAD_MESSAGE", "text frames only"))
                else:
                    await gateway.receive(session, message["text"])

        jobs = [asyncio.create_task(reader()), asyncio.create_task(writer())]
        try:
            await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
        finally:
            gateway.disconnect(session)
            for job in jobs:
                job.cancel()
            for failure in await asyncio.gather(*jobs, return_exceptions=True):
                if isinstance(failure, Exception):
                    log.info("session %s closed: %r", session.id, failure)

    if terminals:
        terminals.register(app)
    if WEB.is_dir():                                # last: "/" matches every remaining path
        app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
