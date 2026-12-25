# Lab 11 · Web terminal 网页终端: ttyd behind the gateway login

**Goal:** open a terminal on a robot from the browser, for remote debugging, without giving it to everyone. This is JD item 4.

> **Depth:** do all of it. This is a whole item in the job description, and the terminal is also a WebSocket.

```text
browser page ─ login ─▶ gateway ─ checks user + device ─▶ ttyd on robot-a ─▶ device shell
  /terminal/            /term/robot-a/ (page and WebSocket)   127.0.0.1:7681
                        /term/robot-b/                         127.0.0.1:7682
```

The two robots are **simulated**: two `ttyd` processes on this PC, each using another `ROS_DOMAIN_ID`. The shell accepts only a few fixed commands. No SSH is tested here.

## 1 · Run

Once: `bash scripts/get_ttyd.sh` (downloads ttyd **1.7.7** into `bin/`, no `sudo`).

| Terminal | Command |
|---|---|
| A | `python -m board.node` |
| B | `python labs/11-terminal/devices.py` |
| C | `python -m gateway --auth --terminals labs/11-terminal/devices.json` |

Browser: <http://localhost:8100/terminal/> → token `operator-demo` → **Robot A** → type `status`, `battery`, `nodes`. Then **Robot B** → `status`: no answer, because no board runs in domain 44.

Start a second board and try Robot B again (terminal D, a new one):

```bash
export LAB_DOMAIN_ID=44
source scripts/env.sh
python -m board.node
```

In DevTools → Network → WS you see binary frames: ttyd has its own small protocol. The first byte is the type; `0` means text to or from the terminal.

## 2 · Read [gateway/terminal.py](../../gateway/terminal.py)

| Step | What happens | Why |
|---|---|---|
| 1 | The page sends the token to `POST /api/terminal/robot-a` | only an operator may open a terminal |
| 2 | The gateway sets a cookie for `/term/robot-a` only, valid 15 minutes | an iframe and a WebSocket cannot send the `Authorization` header, but they send cookies |
| 3 | The iframe loads `/term/robot-a/`; the gateway fetches it from ttyd | the browser never learns the device address |
| 4 | The WebSocket is copied in both directions (`relay`) | this is a reverse proxy 反向代理 |
| 5 | Open and close are written to the log | who was on which robot, and when |

Switching the device creates a new iframe. The old WebSocket closes, and ttyd ends the old shell.

## 3 · Break it: try to get in

1. Open <http://localhost:7681/term/robot-a/>, directly to ttyd. It refuses: `-H X-Dog-User` accepts only requests from a proxy that sets this header.
2. Log in as `viewer-demo`.
3. Open <http://localhost:8100/term/robot-b/> in a private window, without login.
4. Open a terminal, then press **Log out** in the page. The open terminal is cut at once.
5. In the shell, type `ls`.

**The header is not a password.** Any *program* on this PC can send it. On a real robot, ttyd must listen only where the gateway can reach it (localhost, a VPN or an SSH tunnel).

**Trap:** Ubuntu's `apt` has ttyd 1.6.3. Older versions let the browser type by default; since 1.7.4 you must allow it with `-W`. Never run plain `ttyd bash` on a robot network: that is an open shell without login.

## 4 · On a real robot

| Here | Real robot |
|---|---|
| `devices.json` with two local ports | the address of each robot, from your device database |
| `devices.py` starts ttyd | a `systemd` service on each RK3588 |
| `device_shell.sh` | `login`, or `ssh robot@address` with keys kept on the server |
| demo tokens | real accounts, a right per device, TLS |

Your first course shows the `systemd` part: `~/2dayschatgpt/docs/03-ops.md`.

## 5 · Exercise

Add the command `uptime` to the device shell.

<details><summary>Answer</summary>

In [device_shell.sh](device_shell.sh), next to `disk)`:

```bash
uptime)  uptime ;;
```

Also add it to the two help lines. New terminals use it at once; ttyd starts the script for each connection.

</details>

## Check

```bash
python labs/11-terminal/check.py
```

## Interview questions

1. *How do you give web SSH access to many robots?* One login page, a device list on the server, and a proxy that connects to the chosen robot. The browser sends only a device id, never an address.
2. *Why not open the ttyd port on the robot?* It is a shell. Without login, anyone on the network controls the robot.
3. *Would you run this in the same process as motion control?* For a product, better not. Much terminal output would share the event loop with the safety timers. Here it is one process to keep the lab small.

Previous: [Lab 10](../10-debugging/README.md) · [Home](../../README.md)
