# Lab 06 · Mapping, localization, navigation (long tasks)

**Goal:** handle work that takes seconds or minutes: start it, follow it, cancel it, and find it again after a disconnect.

Needs `ros-humble-nav2-msgs` (Lab 00). The mock board drives in a **straight line**; it does not run SLAM or Nav2. The messages and the states are the point.

```text
app: nav.go {request_id}      ─▶ gateway ─▶ action goal  /dog/navigate_to_pose
app: ◀─ ack {task_id}                     ◀─ accepted
app: ◀─ task {running, distance}          ◀─ feedback (5 Hz)
app: nav.cancel {task_id}     ─▶          ─▶ cancel
app: ◀─ task {succeeded|canceled|aborted} ◀─ result
```

Order on a real robot too: **map → save → localize → navigate**.

## 1 · Run

Terminal A: `python -m board.node` · Terminal B: `python -m gateway` · Terminal C:

```bash
python labs/06-tasks/mission.py
python labs/06-tasks/mission.py --cancel
python labs/06-tasks/mission.py --drop
```

## 2 · Read [gateway/tasks.py](../../gateway/tasks.py) and `navigate` in [app.py](../../gateway/app.py)

- A **task** belongs to the robot, not to the socket. Its updates go to every client.
- `request_id` makes `nav.go` idempotent 幂等: the app can safely resend after a lost ack. (`id` only protects within one connection.)
- A finished task never changes again.
- Slow requests run beside the reader, so an e-stop is not stuck behind them.

## 3 · Break it: state sync after a gateway restart

Start a long goal (click the far side of the map in the console, Lab 07), then stop and restart the **gateway**. The robot keeps driving, but `state.get` now shows **no task**, while telemetry says `navigating: true`. Trying to drive by hand has no effect, because the board ignores velocity while it navigates. **E-STOP** still ends it.

This happens because the task list lives in gateway memory. Real fixes: rebuild it from the robot after a restart, or keep the truth about tasks on the robot side. Spotting two sources of truth that disagree is a common 联调 task.

## 4 · Design question

`--drop` shows that navigation continues when the app disconnects, but manual driving stops. Why are they different? When would you want navigation to stop too?

<details><summary>One good answer</summary>

Manual driving has a person in the loop; without the person, stop. Autonomous navigation has its own obstacle handling and is often meant to run without a phone. If the site requires a supervisor (public area, weak sensors), require a heartbeat for tasks too and cancel when it stops. It is a product decision: write it in the protocol document.

</details>

## 5 · Exercise

Cancel navigation when the **owner** of the task disconnects. Where do you add it?

<details><summary>Answer</summary>

Remember `session.id` for each task in `Gateway.navigate`, and in `Gateway.disconnect` call `self.cancel(task_id)` if the active task belongs to that session. Lab 06 check will then fail at "the task continues", which is expected.

</details>

## Check

```bash
python labs/06-tasks/check.py
```

## Interview questions

1. *Why a ROS 2 action, not a service, for navigation?* It runs for a long time and needs feedback, cancel and a final result.
2. *The network drops before the `nav.go` ack arrives. How do you retry safely?* Send the same `request_id`; the gateway returns the same task. This works only while the gateway has not restarted.

Previous: [Lab 05](../05-telemetry/README.md) · Next: [Lab 07](../07-console/README.md)
