# Lab 09 · Standard bridges: rosbridge and Foxglove

**Goal:** know the two popular ready-made bridges, what they give you for free, and why a product app often still needs its own gateway.

> **Depth: reading only** (rosbridge is not in the job description). Read the tables in **part 2** and **part 5**, then the interview questions. Running it is optional and needs two extra packages.

Needs `ros-humble-rosbridge-suite` and `ros-humble-foxglove-bridge` (Lab 00). Versions tried: rosbridge 2.0.8, foxglove_bridge 3.6.3.

## 1 · rosbridge

Terminal A: `python -m board.node` · Terminal B:

```bash
ros2 run rosbridge_server rosbridge_websocket --ros-args \
  -p port:=9090 -p address:=127.0.0.1 -p send_action_goals_in_new_thread:=true
```

Terminal C: `python labs/09-bridges/rosbridge_client.py`

Read [rosbridge_client.py](rosbridge_client.py). The whole protocol is JSON with an `op`: `subscribe`, `publish`, `call_service`, `send_action_goal`, `cancel_action_goal`. In a web page you would use the `roslibjs` library instead of writing these by hand.

**Trap:** restart B **without** `send_action_goals_in_new_thread` and run the script again. Line 7 shows `status=4`: the cancel was not handled until the goal had finished. A stop button behind a long goal is dangerous.

## 2 · Break it: go around your own safety rules

Keep A and B. Terminal C: `python -m gateway`. Terminal D: `python labs/09-bridges/bypass.py`

| Step | Result | Why |
|---|---|---|
| Our app holds control, rosbridge publishes velocity | robot moves | the lease lives in **our** gateway only |
| E-stop engaged, rosbridge publishes velocity | robot stays | the latch lives on the **board** |
| rosbridge publishes `/dog/estop false` | e-stop is gone | any client can write any topic |

The script also connects with `Origin: http://any-web-site.example` and is accepted. So any web page open in a browser on that machine could drive the robot.

**Lesson:** put the last safety layer on the robot, and never leave an open bridge next to your app API.

## 3 · Fix it: allow-lists 白名单

Restart B with the file [rosbridge_readonly.yaml](rosbridge_readonly.yaml):

```bash
ros2 run rosbridge_server rosbridge_websocket --ros-args -p port:=9090 -p address:=127.0.0.1 \
  --params-file labs/09-bridges/rosbridge_readonly.yaml
```

Run `rosbridge_client.py` again: line 1 (odometry) works, then it stops with `TimeoutError`. A blocked request gets **no reply at all**, only a warning in the bridge log, so every client needs its own timeout. (Our protocol answers every request.) Allow-lists still give **no login** and no control ownership.

## 4 · Foxglove bridge

Terminal B:

```bash
ros2 run foxglove_bridge foxglove_bridge --ros-args -p port:=8765 -p address:=127.0.0.1
```

Terminal C: `python labs/09-bridges/foxglove_client.py`

Control messages are JSON; data is **binary**: 13 header bytes, then the ROS message in CDR 序列化 exactly as ROS uses it. The Foxglove app can connect to this port to plot and view your robot.

## 5 · Which one?

| | Own gateway (Labs 03–08) | rosbridge | Foxglove bridge |
|---|---|---|---|
| Server code to write | all of it | none | none |
| The app must know ROS | no | yes, topic and type names | yes, plus CDR |
| Login, roles, lease, deadman | yes, ours | no | no |
| Data size | only the fields you choose | full message as JSON | full message as binary |
| Good for | product app and console | prototypes, internal tools | debugging, visualization |

The script outputs give sizes. The odometry message is mostly zero covariance values, which are short as text (`0.0`) but 8 bytes each in binary, so binary is not automatically smaller. Our `state` telemetry is smaller than both because it carries only what the screen needs. Measure with your own data.

## 6 · Exercise

Change `rosbridge_readonly.yaml` so that a client may also call `/dog/set_mode`, but nothing else.

<details><summary>Answer</summary>

```yaml
services_glob: "['/dog/set_mode']"
```

Think about it first: this also lets an unknown client make the robot stand or walk.

</details>

## Check

```bash
python labs/09-bridges/check.py
```

## Interview questions

1. *When is rosbridge a good choice?* Prototypes and internal tools on a trusted network. A product app also needs login and control ownership.
2. *rosbridge must run on the robot. How do you reduce the risk?* Listen only on `127.0.0.1` or a protected network, set allow-lists, and keep the e-stop latch and watchdog on the robot.

Previous: [Lab 08](../08-mobile/README.md) · Next: [Lab 10](../10-debugging/README.md)
