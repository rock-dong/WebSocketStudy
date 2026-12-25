# Lab 02 · First bridge: browser ⇄ FastAPI + rclpy ⇄ board

**Goal:** move the dog from a web page, and understand the two worlds inside the gateway 网关.

```text
asyncio event loop (FastAPI, all sockets)          ROS thread (rclpy executor)
  downlink: ws JSON ── publish Twist ───────────────▶ /dog/cmd_vel
  uplink:   snapshot() ◀── lock ── latest value ◀──── /dog/status, /dog/odom
  service:  await_ros(future) ◀── call_soon_threadsafe ── /dog/set_mode reply
```

## 1 · Run

Terminal A: `python -m board.node`
Terminal B: `python labs/02-first-bridge/gateway.py`
Browser: <http://localhost:8100> → **WALK** → hold **forward**.

Terminal C, look from the ROS side:

```bash
ros2 topic echo /dog/cmd_vel
```

## 2 · Read [gateway.py](gateway.py)

- The ROS callback does almost nothing: update a value under a lock.
- `await_ros` turns an rclpy future into an asyncio future. This is the key pattern for services and actions.
- `publish` returns at once. It does **not** mean the robot moved. The proof is the new position in the uplink.

## 3 · Break it: block the event loop 事件循环

Stop B and run `python labs/02-first-bridge/gateway.py --block`. Open **two** browser windows. Press **reset** in the second, then **WALK** in the first.

The second page freezes for 2 seconds, although it did nothing. One event loop serves every socket.

**Fix:** never call `time.sleep`, `spin_until_future_complete`, serial reads or slow SDK calls in an `async` handler. Use `await`, or `asyncio.to_thread(...)` for blocking code.

## 4 · Exercise

Add the battery percentage to the state. Topic `/dog/battery_state`, type `sensor_msgs/msg/BatteryState`.

<details><summary>Answer</summary>

```python
from sensor_msgs.msg import BatteryState
# in __init__
self.create_subscription(BatteryState, "battery_state", self.on_battery, 1)
# new method
def on_battery(self, msg):
    with self.lock:
        self.state["battery"] = round(msg.percentage * 100, 1)
```

</details>

## What is still wrong here (the next labs fix it)

| Problem | Fixed in |
|---|---|
| No message version, no validation, no error reply | Lab 03 |
| Two users can drive at once; closing the page relies on the board watchdog | Lab 04 |
| Everything is sent at one rate; no reconnect | Lab 05 |

## Check

```bash
python labs/02-first-bridge/check.py
```

## Interview questions

1. *How do you call a ROS 2 service from an `async` handler?* Use `call_async`, pass the result to an asyncio future with `call_soon_threadsafe`, and set a timeout. Never block the event loop.
2. *Publish succeeded. Did the robot move?* You do not know. Confirm with telemetry, such as odometry.

Previous: [Lab 01](../01-websocket-basics/README.md) · Next: [Lab 03](../03-protocol/README.md)
