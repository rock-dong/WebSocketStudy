# Lab 05 · Telemetry, alerts and state sync

**Goal:** the app shows the true, current state, also after a slow phone, a restart or a lost robot.

> **Depth:** learn rates, alerts, reconnect and "gateway connected ≠ robot online" well. For `--flow`, run the two commands and compare; skip the code.

Read [gateway/telemetry.py](../../gateway/telemetry.py) and `tick` / `full_state` in [gateway/app.py](../../gateway/app.py).

| Traffic | Kind | Policy |
|---|---|---|
| state, motors, battery, system, map | telemetry 遥测 | newest value only; each client picks a rate |
| ack, event, task | reliable | queued in order; a client that falls 200 behind is closed (1013) |

## 1 · Run

Terminal A: `python -m board.node` · Terminal B: `python -m gateway` · Terminal C:

```bash
python labs/05-telemetry/alerts.py
```

The low-battery alert is raised **once** and cleared once. It raises below 20 % but clears only above 25 % (hysteresis 滞回), so it cannot flicker.

## 2 · Break it: a slow client causes backpressure 背压

```bash
python labs/05-telemetry/slow_client.py --slow 0.2
python labs/05-telemetry/slow_client.py --slow 0.2 --flow
```

Without `--flow` the data gets older every second, although the gateway keeps only the newest value. Why? The messages are already in **TCP buffers**, so the gateway does not notice anything. With `--flow` the gateway sends the next state only after `telemetry.ack`, so it can skip old values.

## 3 · Break it: restart and lost robot

1. `python labs/05-telemetry/reconnect.py`, then stop and restart the gateway (terminal B). Watch the retry delays grow, then the new snapshot.
2. Stop the **board** (terminal A). The gateway is still reachable, but `online=False` and the values become `null`.

Rules to remember:

- After reconnect: log in again, subscribe again, call `state.get`. Never assume the old state.
- Control is **not** restored automatically. The person must press the button again.
- "Connected to gateway" and "robot online" are two different lights in the UI.

## 4 · Exercise

`alerts.py` prints CPU. Add an alert `RAM_HIGH` above 90 %, cleared below 80 %.

<details><summary>Answer</summary>

`telemetry.py`, add to `RULES`:

```python
("RAM_HIGH", "warning", "Gateway memory above 90%", "ram", lambda v: v >= 90, lambda v: v < 80),
```

`app.py`, in `tick`, add to `values`: `"ram": (system or {}).get("ram"),`

</details>

## Check

```bash
python labs/05-telemetry/check.py
```

## Interview questions

1. *The gateway keeps only the newest value. Why did a slow app still see old data?* Old messages were already in TCP buffers. Use an application-level ack, or a lower rate.
2. *What must the app do after it reconnects?* Log in, subscribe, read the full state, and ask for control again. Assume nothing.

Previous: [Lab 04](../04-safe-motion/README.md) · Next: [Lab 06](../06-tasks/README.md)
