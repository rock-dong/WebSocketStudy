# Lab 04 · Safe motion control

**Goal:** the robot stops when anything goes wrong. This is the most important lab for a robot job.

> **Depth:** the most important lab, do all of it. For command expiry, run `stale` and know why old commands are dangerous; skip the clock calculation.

```text
App       ── repeats robot.move at 10 Hz while the button is held
Gateway   ── lease (who may drive) · deadman 0.3 s · expiry · stop on disconnect
Board     ── watchdog 0.5 s · e-stop latch          (works even if the gateway dies)
```

Read [gateway/control.py](../../gateway/control.py) (50 lines) and `Dog.step` in [board/model.py](../../board/model.py).

## 1 · Run

Terminal A: `python -m board.node` · Terminal B: `python -m gateway` · Terminal C:

```bash
python labs/04-safe-motion/drive.py walk
python labs/04-safe-motion/drive.py second-user
python labs/04-safe-motion/drive.py stale
python labs/04-safe-motion/drive.py estop
python labs/04-safe-motion/drive.py vanish
```

## 2 · Break it: peel off the safety layers one by one

Run `drive.py vanish` after each step and write down the stop time.

| Step | Board (A) | Gateway (B) | Stops after | Saved by |
|---|---|---|---|---|
| 1 | `python -m board.node` | `python -m gateway` | | |
| 2 | same | `python -m gateway --break disconnect` | | |
| 3 | same | `… --break disconnect,deadman` | | |
| 4 | `python -m board.node --no-watchdog` | same as step 3 | | |
| 5 | same | `… --break disconnect,deadman,lease` | | |

<details><summary>Expected</summary>

1: at once (disconnect) · 2: about 0.3 s (deadman) · 3: about 0.5 s (board watchdog) · 4: about 3 s (lease) · 5: never; only e-stop saves it.

</details>

**Restart both without flags afterwards.**

## 3 · Why each piece exists

- **Lease 控制租约**: two people must not drive one robot.
- **Deadman**: the release message may never arrive, so motion must need *new* messages.
- **Expiry**: after a Wi-Fi stall, queued commands arrive late and all at once. Old commands must die. Expiry is in server time, so the app first measures the clock offset with `ping` (see `sync_clock` in [tools/dogclient.py](../../tools/dogclient.py)).
- **Heartbeat ≠ move**: a heartbeat keeps control, it never keeps the robot moving.
- **Board watchdog**: the gateway is a single point of failure.
- A software e-stop is **not** a safety-rated hardware e-stop. Say this in an interview.

## 4 · Exercise

`robot.stop` and `estop.engage` both stop the robot. Write three differences.

<details><summary>Answer</summary>

`stop` needs the lease, `estop` does not. `estop` is latched: motion and WALK are refused until reset. `estop` also cancels navigation. (`stop` only ends the current manual motion.)

</details>

## Check

```bash
python labs/04-safe-motion/check.py
```

## Interview questions

1. *The finger leaves the button, but the `stop` message is lost. What stops the robot?* The gateway deadman, then the board watchdog. Motion needs fresh messages.
2. *Why must a heartbeat not keep the robot moving?* It proves the app is alive, not that the person still wants to move.

Previous: [Lab 03](../03-protocol/README.md) · Next: [Lab 05](../05-telemetry/README.md)
