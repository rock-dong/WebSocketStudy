# Lab 00 · Setup and the mock board

**Goal:** run a simulated robot dog in WSL2 and see its ROS 2 topics, before any WebSocket.

```text
board/node.py  (pretends to be the RK3588 + motors)
  subscribes: /dog/cmd_vel  /dog/estop  /dog/fault  /dog/initialpose
  services:   /dog/set_mode  /dog/mapping
  publishes:  /dog/status  /dog/odom  /dog/joint_states  /dog/battery_state
              /dog/diagnostics  /dog/map
  action:     /dog/navigate_to_pose
```

## 1 · Install

```bash
cd ~/WebSocketLearn
bash scripts/setup.sh
```

Navigation (Labs 06 and 07) also needs one package (type this yourself, `sudo` asks for your password):

```bash
sudo apt install ros-humble-nav2-msgs
```

Only if you want to **run** Lab 09, which is optional: `sudo apt install ros-humble-rosbridge-suite ros-humble-foxglove-bridge`

ROS 2 Humble itself must already be installed (your `2dayschatgpt` course did that).

## 2 · Run

Every terminal starts with these two lines:

```bash
cd ~/WebSocketLearn
source scripts/env.sh
```

Terminal A:

```bash
python -m board.node
```

Terminal B:

```bash
ros2 topic list -t
ros2 topic echo /dog/status --once
ros2 topic hz /dog/odom
ros2 service call /dog/set_mode std_srvs/srv/SetBool "{data: true}"
ros2 topic pub --once /dog/cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.3}}"
```

Watch terminal A: `reason=manual`, then about 0.5 s later `reason=watchdog`. The board stops by itself when commands stop coming. Remember this; it is the last safety layer in Lab 04.

## 3 · Break it, then fix it

In terminal B only:

```bash
export ROS_DOMAIN_ID=44
ros2 topic list        # the dog is gone
export ROS_DOMAIN_ID=43
ros2 topic list        # back
```

**Lesson:** "no data in the app" often starts below the app: wrong domain, missing `source`, or a node that is not running. Check the ROS side first.

## 4 · Exercise

Which topic is published at 20 Hz, and which at 2 Hz? Use `ros2 topic hz`.

<details><summary>Answer</summary>

`/dog/odom` and `/dog/joint_states` are 20 Hz. `/dog/battery_state` and `/dog/diagnostics` are 2 Hz. An app does not need motor data at 20 Hz, so the gateway lowers the rate (Lab 05).

</details>

## Check

```bash
python labs/00-setup/check.py
```

## Interview question

*Why not let the phone join the ROS 2 network directly?* DDS discovery needs multicast and a full ROS stack, it is weak over Wi-Fi, and anyone on the network could command the robot. A gateway gives one controlled door.

Next: [Lab 01 · WebSocket basics](../01-websocket-basics/README.md)
