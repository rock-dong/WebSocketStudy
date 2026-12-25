# Review & Suggestions for `README.md` (Small-Company JD Focus)

> **Purpose:** Keep the original [README.md](README.md) untouched while recording practical adjustments to match the target quadruped robot (RK3588) JD and keep study depth reasonable.
>
> **Core principle:** For a small robotics company, **stable and safe communication** (FastAPI + `rclpy` + WebSocket + Vue/Element Plus + Mobile API + joint debugging) is the priority. Skip low-ROI protocol internals and out-of-scope bridges unless needed later.

---

## 1. Lab-by-Lab Priority & Depth Control

| Lab | Priority | JD | Keep (Hands-on) | Skip / Concept-Only |
|---|---|---|---|---|
| [00 · Setup & mock board](labs/00-setup/README.md) | **Core** | 1, 3 | Everything (ROS 2 topics, services, `ROS_DOMAIN_ID`, board watchdog) | — |
| [01 · WebSocket basics](labs/01-websocket-basics/README.md) | **Selective** | 6, 7 | Part 1 (HTTP Upgrade, DevTools WS tab, text/binary, close codes) & Part 3 (half-open dead TCP link + heartbeat) | **Skip Part 2 & Exercise** (`raw_server.py` RFC 6455 bit-level frame parsing & SHA-1 handshake) |
| [02 · First bridge](labs/02-first-bridge/README.md) | **Core (Must master)** | 2, 3 | Everything (`asyncio` event loop vs `rclpy` thread, `call_soon_threadsafe`, non-blocking handlers) | — |
| [03 · Protocol design](labs/03-protocol/README.md) | **Core (Light)** | 6 | JSON envelope, `id`/`ref` acks, fixed error codes, strict Pydantic input validation | **Concept-only:** `Sec-WebSocket-Protocol` negotiation, 200-ID dedup cache, multi-version migration |
| [04 · Safe motion control](labs/04-safe-motion/README.md) | **Core (Most important)** | 2, 3 | Single-driver lease, 10 Hz teleop + deadman timeout, disconnect stop, e-stop latch, board watchdog | **Concept-only:** `ping`-based clock-offset `expires` calculation (know *why* stale commands are dangerous, not the math) |
| [05 · Telemetry, alerts, resync](labs/05-telemetry/README.md) | **Core** | 5, 6 | Per-topic throttling, latest-value buffer, alerts with hysteresis, reconnect + `state.get`, "gateway connected ≠ robot online" | **Concept-only:** `telemetry.ack` credit flow control (`--flow`) |
| [06 · Long tasks (Map/Loc/Nav)](labs/06-tasks/README.md) | **Core** | 2, 3 | ROS 2 Action lifecycle (goal/feedback/cancel/result), task state surviving app disconnect | — |
| [07 · PC console (Vue 3 + Element Plus)](labs/07-console/README.md) | **Core** | 2 | Keeping WS client outside Vue components (`dogclient.js`), stopping on `blur`/hidden tab/`pointercancel`, greying out stale data | — |
| [08 · Mobile client & security](labs/08-mobile/README.md) | **Core (Light)** | 6 | Backgrounding (`visibilitychange`) → stop & release, network switch → reconnect + resync, token in first message (not URL), operator vs viewer roles | **Concept-only:** self-signed TLS cert generation (`make_cert.sh`); just know why `wss://` & Origin check matter |
| [09 · rosbridge & Foxglove](labs/09-bridges/README.md) | **Optional (Read-only)** | — | **Read Section 5 comparison table only** (~5 min) to answer "why build a custom FastAPI gateway instead of rosbridge?" | **Skip running** (avoids installing 2 extra apt packages not required by the JD) |
| [10 · Joint debugging](labs/10-debugging/README.md) | **Core (Selective)** | 7 | 5-step troubleshooting chain (`app → network → gateway → ROS → board`), `show_trace.py --id`, `ros2 topic echo/hz`, delay/stall debugging | **Skim:** artificial `--duplicate` / `--reorder` proxy flags (TCP does not reorder inside one connection) |

---

## 2. Suggested Additions to `README.md` Hand-over Instructions

If you later merge these into `README.md`, add the following rules under **Hand-over: read this first**:

```markdown
**Depth & pacing rules (small-company JD)**

- Goal: stable and safe communication, not RFC internals or Spot-grade distributed protocols.
- Follow the Priority column in `README_suggestion.md`:
  - Teach Core labs hands-on.
  - Skip Lab 01 Part 2 (`raw_server.py`) and treat Lab 09 as read-only unless the user asks.
  - Treat clock-offset `expires` sync, `telemetry.ack` flow control, 200-ID dedup, and self-signed TLS setup as high-level concepts rather than required drills.
- Do not spend long sessions perfecting edge cases; move forward once the user can explain the safety/stability mechanism and read/modify the code.
```

### Practical Setup Simplifications

1. **Dependencies:** If Lab 09 is read-only, you only need one apt package for the full core track (Labs 00–08 & 10):
   ```bash
   sudo apt update && sudo apt install ros-humble-nav2-msgs
   ```
   (`ros-humble-rosbridge-suite` and `ros-humble-foxglove-bridge` can be skipped.)
2. **Glossary path:** `README.md` points to `/home/rock/.copilot/english_glossary.md`. If a future agent runs inside a workspace sandbox, it may not have read/write access outside `~/WebSocketLearn`. Consider moving or symlinking it to `./GLOSSARY.md` inside this repo.

---

## 3. JD Gaps to Cover Separately (Lightweight)

These JD items are outside the WebSocket gateway labs, so plan short standalone prep (~1–3 hours total):

1. **JD 4 — `ttyd` Web Remote Terminal (Highest priority gap)**
   - Run `ttyd` locally (e.g. `ttyd -i 127.0.0.1 -p 7681 bash` or `ttyd -W ...` for writable mode).
   - Understand how to protect it: bind to `127.0.0.1` and reverse-proxy its WebSocket through Nginx or FastAPI with login/auth.
   - Embed the terminal in Vue (`<iframe>` or `xterm.js`), and know how multi-device switching works (routing to different device IPs/SSH targets or multiple backend ports via proxy).
2. **JD 2 — Vue 3 Project Toolchain (Awareness only)**
   - The labs intentionally use browser UMD scripts (`web/vendor/`) to avoid Node.js setup—keep that for learning.
   - Be ready for real company repos to use `Vite` + `.vue` SFCs + Pinia/composables. The core lesson from Lab 07 (single WebSocket client outside components driving reactive state) applies unchanged.
3. **JD 1 & 5 — RK3588 Service & Ops Basics (Awareness only)**
   - Beyond `psutil` metrics (Lab 05), know basic Linux service deployment on an embedded ARM board: `systemd` unit files (`Restart=always`, `After=network.target`), viewing logs with `journalctl -u <service> -f`, and checking LAN/Wi-Fi bindings (`ip a`, `ss -tulpn`).
