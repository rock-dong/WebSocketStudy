# WebSocket Labs Plan · PC / mobile app ⇄ ROS 2 board

**Status:** approved and built (Labs 00–11, intro slides, simulated mobile client, complete code). Start at [README.md](README.md). Optional A became Lab 11 and priorities were added after a review ([README_suggestion.md](README_suggestion.md)). Optional B was not built.

## 1. PC app + WebSocket part of the job description

| JD | Original 原文 | Meaning | Labs |
|---|---|---|---|
| 2 | 基于 FastAPI 开发后端中间服务；使用 Vue + Element Plus 开发 PC 控制端（动作控制、建图、定位、导航、电机监控、系统状态、电池管理） | FastAPI middle service and PC console: motion, mapping, localization, navigation, motors, system, battery | 02, 05, 06, 07 |
| 3 | 基于 rclpy 对接 ROS2，订阅状态话题，下发配置与控制指令 | `rclpy` bridge: status topics up, config and commands down | 02, 04 |
| 4 | 基于 ttyd 部署网页远程终端，网页 SSH、远程调试、多设备切换 | Web terminal 网页终端 (ttyd also runs over WebSocket), switch between devices | 11 |
| 5 | 电池状态采集、整机资源监控、状态上报、异常告警 | Battery, CPU/RAM, status reporting, alerts 告警 | 05 |
| 6 | 开发与移动端 APP 的交互接口，指令透传、状态回传、数据上报 | Mobile API: command passthrough 透传, state feedback, data upload | 03, 08 |
| 7 | 配合联调，定位通信、时序、状态同步等问题 | Joint debugging 联调: communication, timing 时序, state sync | 10 |

JD 1 is the overall picture. **Not covered:** real RK3588, motors or battery drivers, low-level motion control, real SLAM or Nav2 algorithms.

## 2. How apps talk to a ROS 2 robot

| Protocol | Typical use | Good | Bad | In these labs |
|---|---|---|---|---|
| **Own JSON over WebSocket** through a gateway 网关 | Product app and console | You control safety, login, message design | You write everything | **Main track** |
| **rosbridge v2** (port 9090, `roslibjs`) | Quick web or app access to ROS | Topics, services, actions with no server code | No login of its own; exposes ROS unless you set allow-lists 白名单; JSON is bulky | Lab 09 |
| **Foxglove bridge** (port 8765) | Debugging, visualization 可视化 | C++, binary, fast | A developer tool more than an app API | Lab 09 |
| **HTTP REST** | Login, map list, settings, files | Simple | Not for live control | Used beside WebSocket |
| **WebRTC** | Camera video, remote access | Low latency 延迟 video and data | Complex setup | Reading only |
| **MQTT** | Cloud and fleet 车队 reporting (VDA 5050 for AGVs) | Good on weak networks | Needs a broker 消息代理 | Reading only |
| **gRPC + Protobuf** | Boston Dynamics Spot SDK | Typed, strict | Browsers need a proxy | Borrow its design ideas |
| **DDS / Zenoh direct** | Machine to machine, developer PC | Native ROS 2 | Not usual for phone apps; DDS discovery 发现 is weak on Wi-Fi | Reading only |

Two real references:

- Community SDKs report that the **Unitree Go2** app uses WebRTC with JSON messages, one client at a time ([go2-ros2-sdk notes](https://github.com/ditoec/go2-ros2-sdk/blob/master/docs/connection-modes.md)). This is reverse-engineered, not an official spec.
- **Spot** uses a control lease 控制租约, an E-Stop keep-alive, time sync and an expiry time on motion commands ([official docs](https://dev.bostondynamics.com/docs/concepts/robot_services.html)).

## 3. Architecture 架构

```text
PC console (Vue)  ─┐
                   ├─ WebSocket /ws + HTTP ─ Gateway (FastAPI + rclpy) ─ ROS 2 ─ Mock board (WSL2)
Mobile client     ─┘
```

Sketch of our own protocol (final form is decided in Lab 03):

```json
{"v":1, "type":"cmd.move", "id":"c-17", "seq":42, "data":{"vx":0.25,"vy":0,"wz":0}}
{"v":1, "type":"ack", "ref":"c-17", "ok":false, "error":{"code":"NOT_OWNER"}}
```

Message groups: session (hello, auth, ping) · control (claim, release, e-stop) · command (move, mode, navigate) · telemetry 遥测 (state, battery, motors, system) · event (alert) · task (feedback, result).

## 4. Labs

| Lab | Topic | You build | You break, then fix |
|---|---|---|---|
| 00 | Setup and mock board | Simulated dog: velocity, mode, battery, joints, odometry 里程计, navigation action | Wrong ROS domain |
| 01 | WebSocket basics | Handshake 握手, text and binary frames 帧, ping/pong, close codes (no ROS) | Dead connection that looks alive |
| 02 | First bridge | FastAPI + `rclpy`, topics up and commands down | Blocked event loop 事件循环 |
| 03 | Protocol design | Spec file, message validation, ack, error codes, versioning | Bad, unknown and old messages |
| 04 | Safe motion | Control ownership, heartbeat 心跳, command expiry, e-stop, watchdog 看门狗 | Close the tab while walking |
| 05 | Telemetry and alerts | Per-topic rates, snapshot, reconnect and resync 重新同步 | Slow client causes backpressure 背压 |
| 06 | Mapping, localization, navigation | Long tasks on ROS 2 Actions: goal, feedback, cancel, result | App drops in the middle of a goal |
| 07 | PC console | Vue + Element Plus pages for Labs 04–06 | Stale 过期 data still shown as live |
| 08 | Mobile client and security | Phone view, token login, Origin check, TLS `wss` | Background the app, change network |
| 09 | Standard bridges | rosbridge and Foxglove on the same mock board | Compare size, rate and safety |
| 10 | Joint debugging | Fault proxy: delay, loss, reorder, duplicate, clock skew 时钟偏差 | Trace one command by its `id` |
| 11 | Web terminal | ttyd behind the gateway login, device switching | Go around the login |
| Opt B | Big data | Map and camera over binary frames | Big frames delay commands |

Every lab: goal → run → observe in browser DevTools → break → fix → automatic check → interview questions.

## 5. Folder layout and environment

```text
WebSocketLearn/
  README.md      start here
  PROTOCOL.md    our message contract
  board/         mock ROS 2 board, shared by all labs
  gateway/       FastAPI + rclpy gateway, shared by Labs 03–11
  web/           PC console and mobile page
  labs/NN-name/  one README, lab scripts and a check per lab
  tools/  tests/  scripts/
```

- Found on this machine: WSL2 Ubuntu 22.04, ROS 2 Humble, Python 3.10. No Node.js, so Vue and Element Plus use the browser builds, as in your course.
- No Gazebo and no real hardware. Localhost only, `ROS_DOMAIN_ID=43` (your course uses 42).
- Lab 09 needs one command from you, because `sudo` asks for a password: `sudo apt install ros-humble-rosbridge-suite ros-humble-foxglove-bridge`
- WSL uses NAT networking, so a real phone cannot reach it without changes on Windows.

## 6. Compared with `2dayschatgpt`

Your course already has one simple WebSocket, control ownership and a watchdog. These labs go deeper: wire format, message design, acks and errors, reconnect, backpressure, Actions, standard bridges and fault finding.
