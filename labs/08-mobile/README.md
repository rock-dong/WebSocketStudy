# Lab 08 · Mobile client and security

**Goal:** the same protocol on a phone, where the app goes to the background, the network changes and strangers may be on the Wi-Fi.

> **Depth:** do parts 1 and 2, and attacks 1–4 in part 3. The certificate and part 4 are optional; know why `wss` is needed.

The phone is **simulated**: the browser's phone view, plus a Python script.

## 1 · Run with login

Terminal A: `python -m board.node` · Terminal B:

```bash
python -m gateway --auth
```

| Token (demo only) | Role |
|---|---|
| `operator-demo` | control |
| `viewer-demo` | watch, and E-STOP |

Set your own with `export DOG_OPERATOR_TOKEN=... DOG_VIEWER_TOKEN=...` in terminal B.

Browser: <http://localhost:8100/mobile/> → DevTools → device toolbar (Ctrl+Shift+M) → pick a phone → log in → Take control → WALK → drag the joystick.

```bash
python labs/08-mobile/phone_sim.py
```

## 2 · What a mobile app must handle

| Event | Correct behaviour | Where |
|---|---|---|
| App to background | stop, release control | `visibilitychange` in [web/mobile/app.js](../../web/mobile/app.js) |
| Wi-Fi ↔ mobile data | drop the old socket, connect again | `online` event, `watchLink` in [dogclient.js](../../web/dogclient.js) |
| Reconnected | log in, sync clock, subscribe, `state.get`, **ask to control again** | `start` in dogclient.js |
| Weak network | lower rates (state 5 Hz, battery 0.5 Hz) | `channels` |

A native app (Android, iOS, Flutter, uni-app) follows the same list.

## 3 · Security: try to attack it

1. Log in with a wrong token. The socket closes with **4401**.
2. Log in as viewer. "Take control" is disabled. Send `control.claim` yourself: `FORBIDDEN`.
3. Open DevTools on any other web site and run `new WebSocket('ws://localhost:8100/ws')`. It is refused: wrong **Origin**. Browsers allow cross-site WebSockets unless the **server** checks.
4. Why is the token sent in the first message and not as `?token=` in the URL? URLs are written to logs and history.

Without TLS anyone on the Wi-Fi can read the token. Turn on `wss`:

```bash
bash scripts/make_cert.sh
python -m gateway --auth --tls          # https://localhost:8100/mobile/
```

The browser warns because the certificate is self-signed. A real product needs a certificate the app trusts (or certificate pinning).

**Not production ready:** demo tokens, no token expiry, no user accounts, no login attempt limit.

## 4 · A real phone (optional, not tested in this lab)

WSL2 uses NAT here, so a phone cannot reach it directly. You would need WSL mirrored networking (or a Windows port proxy) and a firewall rule, then `python -m gateway --host 0.0.0.0 --auth --tls` with a certificate that names the PC's address. The gateway refuses `--host 0.0.0.0` without `--auth`.

## 5 · Exercise

Let the viewer token also see only `state` and `battery`, not `motors`.

<details><summary>Answer</summary>

In `Gateway.dispatch`, in the `telemetry.subscribe` branch:

```python
if session.role == "viewer" and "motors" in data.channels:
    raise Refused("FORBIDDEN", "motors are for operators")
```

`state.get` also contains motors, so remove it there too: set `"motors": None` in the reply for viewers. Permissions must cover **every** path to the data.

</details>

## Check

```bash
python labs/08-mobile/check.py
```

## Interview questions

1. *The app goes to the background while driving. What should happen?* Stop and release control. On return, the person asks for control again.
2. *Is an `Origin` check enough security?* No. It only stops other web pages in a browser. A script can send any `Origin`, so you also need login and TLS.

Previous: [Lab 07](../07-console/README.md) · Next: [Lab 09](../09-bridges/README.md)
