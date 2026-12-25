# WebSocket Labs 实验 · PC / mobile app ⇄ ROS 2 board

Learn to design and build the link between a PC console or phone app and a ROS 2 robot board. The board is **simulated** in WSL2. No real robot or motor is used.

## Hand-over: read this first

**Your role (next agent):** guide the user through the intro slides, then Labs 00–11 in order. The user is **new to WebSocket and FastAPI**. The code is already built, so teach; do not rebuild.

Read in this order: this file → [web/slides/index.html](web/slides/index.html) → [PLAN.md](PLAN.md) (job description → labs) → [PROTOCOL.md](PROTOCOL.md) → the README of the current lab.

**At the start of every session**

1. Read `/home/rock/.copilot/english_glossary.md` if it exists. If you cannot access files outside this folder, use `./GLOSSARY.md` here instead and tell the user.
2. Run the [health check](#health-check).
3. Look at the **Progress** column under [Labs](#labs) and ask the user where to continue. Update it after each lab.

**User preferences** (stated by the user)

- Translate only hard or uncommon software words, inline as word 中文 (plain space, no symbols). Skip easy words.
- When the user says "X is a new word", add X and its Chinese to the glossary file, and always translate glossary words after that. On 2026-12-23 the file did not exist yet; create it at the first new word.

**Suggested way to teach a lab** (adjust to the user)

1. Explain the goal and the diagram.
2. Let the user type the commands and say what they see.
3. At "Break it", let the user guess the result before running it.
4. Let the user try the exercise before opening the folded answer.
5. Run the lab's `check.py`, then ask the interview questions.

**Depth and pacing** (target: a small robotics company)

- The goal is stable and safe communication, not protocol theory.
- Follow the **Priority** and **Do** columns under [Labs](#labs), and the "Depth" note at the top of a lab.
- "Demo only" means: run it, explain the reason in one or two sentences, do not study the code.
- Move on when the user can explain why the mechanism is needed, and can read and change the code.

**Before the first exercise:** this folder was not a git repository on 2026-12-23, and exercises change shared code in `gateway/`. Offer to save a baseline, so changes can be seen and undone:

```bash
git init && git add -A
git -c user.name=lab -c user.email=lab@localhost commit -m baseline
# later: git diff (see changes) · git restore . (undo them; also undoes Progress edits here)
```

## Status on 2026-12-23

- Labs 00–11 and the intro slides are built. No study progress is recorded yet.
- `python check_all.py` on this machine: 11 groups pass; Labs 06 and 09 report SKIP because their packages are missing.
- Earlier the same day, with those packages unpacked temporarily, the Lab 06 and Lab 09 checks passed too.
- From Windows 11, HTTP and WebSocket connections to the gateway in WSL2 worked (tested with `curl` and PowerShell).
- The web pages were tested in a headless browser inside WSL. That temporary test is not saved here.
- Not tested: a real phone on Wi-Fi, real SSH.

## Dependencies

### To fix: one apt package is missing

| Package | Needed? | What it is | Without it |
|---|---|---|---|
| `ros-humble-nav2-msgs` | **yes**, before Lab 06 | Navigation message definitions (not the Nav2 software) | No navigation in Labs 06 and 07 |
| `ros-humble-rosbridge-suite` | optional | `rosbridge` server | Lab 09 is reading only |
| `ros-humble-foxglove-bridge` | optional | Foxglove bridge server | Lab 09 is reading only |

The **user** runs this, because `sudo` asks for a password:

```bash
sudo apt update
sudo apt install ros-humble-nav2-msgs
# optional, only to run Lab 09:
# sudo apt install ros-humble-rosbridge-suite ros-humble-foxglove-bridge
```

Afterwards restart the board and gateway, then run the health check. Lab 06 should PASS; Lab 09 stays SKIP without the optional packages, and that is fine.

### Already installed (checked 2026-12-23)

| Dependency | Version / note | Used for |
|---|---|---|
| WSL2 Ubuntu 22.04 on Windows 11 | | everything |
| Python, `python3-venv` | 3.10.12 | everything |
| ROS 2 Humble `ros-base` | `rclpy`, `geometry_msgs`, `nav_msgs`, `sensor_msgs`, `diagnostic_msgs`, `std_msgs`, `std_srvs` | board and gateway |
| `.venv` from [requirements.txt](requirements.txt) | `fastapi` 0.116.1, `uvicorn` 0.35.0, `websockets` 15.0.1, `psutil` 7.0.0 | gateway and scripts |
| `openssl`, `curl` | system | Lab 08 certificate, Lab 03 |
| Vue 3, Element Plus | copied into `web/vendor/`, nothing to install | Lab 07, 08 pages |
| `bin/ttyd` | 1.7.7, from `bash scripts/get_ttyd.sh` (no `sudo`, not in git) | Lab 11 |
| Edge or Chrome | on Windows | web pages |

Not needed: Node.js, npm, Gazebo, `colcon`, `g++`, Docker.

**On another machine:** install ROS 2 Humble first, then run `bash scripts/setup.sh` and `bash scripts/get_ttyd.sh` (both need internet). Do not copy `.venv`; create it again.

## Health check

```bash
cd ~/WebSocketLearn
source scripts/env.sh        # in every terminal. No .venv? run: bash scripts/setup.sh
for p in nav2_msgs rosbridge_server foxglove_bridge; do
  ros2 pkg prefix $p >/dev/null 2>&1 && echo "OK      $p" || echo "MISSING $p"
done
python check_all.py          # takes a few minutes; starts and stops its own processes
```

## Labs

| Lab | Topic | JD | Priority | Do | Progress |
|---|---|---|---|---|---|
| – | [Intro slides](web/slides/index.html): structure and messages | all | **Start here** | read, click through slides 10 and 13 | – |
| [00](labs/00-setup/README.md) | Setup and the mock board | 1, 3 | **Core** | everything | – |
| [01](labs/01-websocket-basics/README.md) | WebSocket basics | 6, 7 | Selective | parts 1 and 3; skip part 2 | – |
| [02](labs/02-first-bridge/README.md) | First bridge: FastAPI + `rclpy` | 2, 3 | **Core, must master** | everything | – |
| [03](labs/03-protocol/README.md) | Protocol design | 6 | **Core**, light | envelope, ack, error codes, validation | – |
| [04](labs/04-safe-motion/README.md) | Safe motion control | 2, 3 | **Core, most important** | everything; skip the clock calculation | – |
| [05](labs/05-telemetry/README.md) | Telemetry, alerts, state sync | 5, 6 | **Core** | everything; `--flow` as a demo only | – |
| [06](labs/06-tasks/README.md) | Mapping, localization, navigation | 2, 3 | **Core** | everything (needs `nav2-msgs`) | – |
| [07](labs/07-console/README.md) | PC console: Vue 3 + Element Plus | 2 | **Core** | everything (map click needs `nav2-msgs`) | – |
| [08](labs/08-mobile/README.md) | Mobile client and security | 6 | **Core**, light | background, reconnect, login; certificate optional | – |
| [09](labs/09-bridges/README.md) | rosbridge and Foxglove bridge | – | Reading only | tables in parts 2 and 5 | – |
| [10](labs/10-debugging/README.md) | Joint debugging: communication, timing, state | 7 | **Core** | five questions, trace, mystery cases | – |
| [11](labs/11-terminal/README.md) | Web terminal: `ttyd` behind login | 4 | **Core** | everything (needs `bin/ttyd`) | – |

Do them in order. Each has: goal → run → break → fix → exercise → check → interview practice.

## Map of the code

```text
PC console  web/console ┐
Phone       web/mobile  ┼─ web/dogclient.js ─┐
Scripts     tools/dogclient.py ──────────────┤  WebSocket, protocol v1 (PROTOCOL.md)
                                             ▼
gateway/   app.py ── protocol.py  control.py  telemetry.py  tasks.py
           ros.py  (rclpy)
                                             │  ROS 2 topics, services, action
                                             ▼
board/     node.py ── model.py   (simulated RK3588 + dog)
```

Labs 01 and 02 use their own small servers. Labs 03–11 use the shared `gateway/`; the web terminal is `gateway/terminal.py`.

## Daily commands

| Terminal | Command |
|---|---|
| A | `python -m board.node` |
| B | `python -m gateway` then open <http://localhost:8100> |
| C | the lab's scripts |

Open the links in Edge or Chrome on Windows 11. They work only while the board and gateway are running. The phone page is <http://localhost:8100/mobile/>, the slides are at <http://localhost:8100/slides/>. The slides also open without any server: in Windows Explorer go to `\\wsl.localhost\Ubuntu-22.04\home\rock\WebSocketLearn\web\slides` and open `index.html`. Stop a process with Ctrl+C.

`python check_all.py` runs all tests. Checks start their own processes on a private ROS domain.

## Why a gateway, and which network?

- A web page or phone app cannot join ROS 2 directly (DDS multicast 组播 discovery). The gateway translates WebSocket ⇄ ROS 2, and enforces login, one driver at a time, and stop on silence. It is the "FastAPI 后端中间服务" in the job description; on a real robot it runs on the RK3588.
- The labs use **neither a WLAN nor a public network**. Everything is on one PC, through `localhost`. Lab 10 fakes a bad network with a proxy.
- A real phone on the same WLAN would need Windows network and firewall changes, `--host 0.0.0.0 --auth --tls`, and a certificate with the PC's address (`scripts/make_cert.sh` covers only `localhost`). Not tested. Do not expose these labs to the internet.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `No module named …`, or `uvicorn`, `python` or `ros2`: command not found | Run `source scripts/env.sh` in this terminal, from the lab folder. It works in bash and zsh (the user uses zsh) |
| Browser cannot connect | Board or gateway not running. Use `localhost`, not the WSL IP address |
| `address already in use` | Another server holds port 8100 (the Lab 02 gateway uses it too). Stop it |
| App says robot offline | Board not running, or wrong `ROS_DOMAIN_ID` (these labs use 43, `2dayschatgpt` uses 42) |
| `ESTOPPED` | Take control, then **Reset e-stop** |
| Velocity is shown but the dog does not move | It is at the wall of the 10 × 10 m simulated room. Drive back |
| Terminal page says "is not reachable" | Start `python labs/11-terminal/devices.py` (Lab 11) |
| Strange behaviour after Lab 04 | Restart board and gateway without `--no-watchdog` or `--break` |

## Rules

- Simulation only. Never connect this code to a real robot or motor.
- The Lab 02 server and the bridges in Lab 09 have no login, and `ttyd` is a shell. Keep them all on `127.0.0.1`.
- The user types `sudo` commands.

## After the labs: know these for the interview

- **Service on the board (JD 1, 5):** on an RK3588 the gateway runs as a `systemd` service: start on boot, restart on failure, logs with `journalctl -u <name> -f`. Practise it in your first course: `~/2dayschatgpt/docs/03-ops.md`.
- **Vue project tools (JD 2):** these labs load Vue from a file, so no Node.js is needed. Company projects normally use Vite, `.vue` files and often Pinia. The main idea of Lab 07 stays the same: one WebSocket client outside the components.

## Limits: be honest about them

The board, motors, battery, map and navigation are **simulated**; the dog drives in straight lines. Login uses demo tokens. The software e-stop is not a safety-rated stop. The web terminal opens a small fixed command list on this PC, not SSH to a robot. Not covered: camera video, real RK3588 deployment, real phone on Wi-Fi.
