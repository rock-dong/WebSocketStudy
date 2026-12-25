"""Web terminal (Lab 11): a login and a device list in front of ttyd.

browser ── cookie ──▶ gateway /term/<device>/ ── X-Dog-User ──▶ ttyd on that device

The browser only ever sends a device id. Addresses stay on the server.
"""
import asyncio
import json
import logging
import secrets
import time
import urllib.request
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request, Response, WebSocket
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

log = logging.getLogger("uvicorn.error")
COOKIE = "dog_term"
USER_HEADER = "X-Dog-User"        # ttyd -H: requests without this header are refused
SECURITY_HEADERS = {"Content-Security-Policy": "frame-ancestors 'self'", "Cache-Control": "no-store"}


class Ticket:
    """Permission for one user to open one device for a limited time."""

    def __init__(self, user, device, seconds):
        self.id = secrets.token_urlsafe(24)
        self.user, self.device = user, device
        self.expires = time.monotonic() + seconds
        self.revoked = asyncio.Event()


class Terminals:
    def __init__(self, devices_file, tokens, seconds=900):
        self.devices = json.loads(Path(devices_file).read_text())
        self.tokens, self.seconds = tokens, seconds
        self.tickets = {}

    def role(self, authorization):
        given = authorization.removeprefix("Bearer ").encode()
        return next((role for token, role in self.tokens.items()
                     if secrets.compare_digest(token.encode(), given)), None)

    def require_operator(self, authorization):
        role = self.role(authorization)
        if role is None:
            raise HTTPException(401, "log in first")
        if role != "operator":
            raise HTTPException(403, "a viewer cannot open a terminal")
        return role

    def ticket(self, cookies, device):
        ticket = self.tickets.get(cookies.get(COOKIE))
        valid = ticket and ticket.device == device and time.monotonic() < ticket.expires
        return ticket if valid else None

    def fetch(self, device, path, user):
        """Blocking HTTP GET from ttyd. Call it through asyncio.to_thread."""
        request = urllib.request.Request(f"{self.devices[device]['url']}/term/{device}/{path}",
                                         headers={USER_HEADER: user})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=5) as reply:
            return reply.read(), reply.headers.get("Content-Type", "text/html")

    def register(self, app: FastAPI):
        @app.get("/api/terminal/devices")
        async def devices(authorization: str = Header(default="")):
            self.require_operator(authorization)
            return [{"id": name, "title": item["title"]} for name, item in self.devices.items()]

        @app.post("/api/terminal/{device}")
        async def open_device(device: str, request: Request, response: Response,
                              authorization: str = Header(default="")):
            user = self.require_operator(authorization)
            if device not in self.devices:
                raise HTTPException(404, "unknown device")
            now = time.monotonic()
            self.tickets = {k: t for k, t in self.tickets.items() if t.expires > now}
            ticket = Ticket(user, device, self.seconds)
            self.tickets[ticket.id] = ticket
            # An iframe and a WebSocket cannot send an Authorization header, but they do send cookies.
            response.set_cookie(COOKIE, ticket.id, max_age=self.seconds, path=f"/term/{device}",
                                httponly=True, samesite="strict", secure=request.url.scheme == "https")
            return {"url": f"/term/{device}/", "seconds": self.seconds}

        @app.delete("/api/terminal")
        async def close_all(authorization: str = Header(default="")):
            """Logout: every open terminal of this user is cut at once."""
            user = self.require_operator(authorization)
            for ticket in [t for t in self.tickets.values() if t.user == user]:
                ticket.revoked.set()
                del self.tickets[ticket.id]
            return {}

        @app.get("/term/{device}/")
        @app.get("/term/{device}/token")
        async def page(device: str, request: Request):
            ticket = self.ticket(request.cookies, device)
            if not ticket:
                raise HTTPException(401, "open the terminal from the terminal page")
            path = "token" if request.url.path.endswith("/token") else ""
            try:
                body, kind = await asyncio.to_thread(self.fetch, device, path, ticket.user)
            except OSError:
                raise HTTPException(502, f"{device} is not reachable") from None
            return Response(body, media_type=kind, headers=SECURITY_HEADERS)

        @app.websocket("/term/{device}/ws")
        async def terminal(ws: WebSocket, device: str):
            scheme = "https" if ws.url.scheme == "wss" else "http"
            ticket = self.ticket(ws.cookies, device)
            if not ticket or ws.headers.get("origin") != f"{scheme}://{ws.headers.get('host')}":
                await ws.close(code=1008)
                return
            url = self.devices[device]["url"]
            try:
                upstream = await connect(f"{url.replace('http', 'ws', 1)}/term/{device}/ws", proxy=None,
                                         subprotocols=["tty"], origin=url, max_size=None,
                                         additional_headers={USER_HEADER: ticket.user})
            except (OSError, InvalidHandshake, TimeoutError):
                await ws.close(code=1011)
                return
            await ws.accept(subprotocol="tty")
            await self.relay(ws, upstream, ticket)

    async def relay(self, ws, upstream, ticket):
        """Copy frames both ways until one side closes, the time is up, or the user logs out."""
        async def to_device():
            while True:
                message = await ws.receive()
                if message["type"] == "websocket.disconnect":
                    return "browser closed"
                data = message.get("bytes")
                await upstream.send(message["text"] if data is None else data)

        async def to_browser():
            try:
                async for data in upstream:
                    await (ws.send_text(data) if isinstance(data, str) else ws.send_bytes(data))
            except ConnectionClosed:
                pass
            return "device closed"

        async def revoked():
            await ticket.revoked.wait()
            return "logged out"

        started = time.monotonic()
        log.info("terminal open user=%s device=%s", ticket.user, ticket.device)
        jobs = [asyncio.create_task(job()) for job in (to_device, to_browser, revoked)]
        reason = "time limit"
        try:
            done, _ = await asyncio.wait(jobs, timeout=ticket.expires - started,
                                         return_when=asyncio.FIRST_COMPLETED)
            for job in done:
                reason = "error" if job.exception() else job.result()
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            await upstream.close()              # ttyd then ends the process on the device
            log.info("terminal close user=%s device=%s seconds=%.0f reason=%s",
                     ticket.user, ticket.device, time.monotonic() - started, reason)
            if reason != "browser closed":
                try:
                    await ws.close(code=1000 if reason == "device closed" else 4401, reason=reason)
                except RuntimeError:
                    pass
