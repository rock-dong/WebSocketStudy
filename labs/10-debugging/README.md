# Lab 10 · Joint debugging: communication, timing, state sync

**Goal:** find **which link** is broken, with evidence, before anyone argues about whose bug it is. This is JD item 7.

> **Depth:** learn the five questions, `show_trace.py`, and mystery cases 1–4. Skim `--duplicate` and `--reorder`; you meet repeated ids in case 3.

## 1 · Method: go down the chain

```text
app ──(1 network)── gateway ──(2 protocol)──(3 control rules)──(4 ROS)── board ──(5 motion)
```

| Question | Look at |
|---|---|
| 1 Is the link slow or silent? | ping RTT, longest state gap, close code, DevTools → WS |
| 2 Was the message accepted? | the `ack` for its `id`, `show_trace.py --id` |
| 3 Which rule refused it? | error code: `STALE`, `NOT_OWNER`, `NOT_IN_WALK`, `ESTOPPED`… |
| 4 Did it reach ROS? | `ros2 topic echo /dog/cmd_vel`, `ros2 topic hz /dog/status`, `ros2 node list` |
| 5 Did the robot act? | board log, `/dog/odom` |

## 2 · Make a bad network

Terminal A: `python -m board.node` · B: `python -m gateway` · C:

```bash
python tools/fault_proxy.py --stall-every 1.5 --stall-ms 900
```

D:

```bash
python labs/10-debugging/probe.py                              # direct: your baseline
python labs/10-debugging/probe.py --url ws://127.0.0.1:8103/ws  # through the proxy
python labs/10-debugging/show_trace.py --errors
python labs/10-debugging/show_trace.py --id <first failed id>
```

Restart C with other faults and compare: `--delay-ms 700`, `--jitter-ms 300`, `--duplicate 0.3`, `--reorder 0.2`.

WebSocket runs on TCP, so a real link gives **delay and stalls**, not lost or reordered messages. The last three flags model faulty relays and resends. See [tools/fault_proxy.py](../../tools/fault_proxy.py).

## 3 · Mystery cases

Keep A and B running. Do not open `mystery.py` first.

```bash
python labs/10-debugging/mystery.py 1     # then 2, 3, 4
python labs/10-debugging/mystery.py 1 --reveal
```

For each case write three lines: **symptom → evidence → cause**, and one fix.

## 4 · Exercise

A teammate says: "Just set `expires` 10 seconds ahead, then we never see STALE." What happens in case 4, and after a long stall?

<details><summary>Answer</summary>

The gateway refuses it (`BAD_MESSAGE`: more than 1 s ahead). If it did not, old commands would run seconds late: the robot walks after the finger has left the button. Fix the link or slow the robot down; do not accept older commands.

</details>

## Check

```bash
python labs/10-debugging/check.py
```

## Interview story to practise

"The app showed the command as sent, but the robot did not move. I compared the request id in the app log with the gateway trace. It arrived with `STALE`. Ping RTT was 20 ms, so it was not the network: the app used its own clock instead of the server offset. After the fix, STALE disappeared." Change it to match what **you** really saw in this lab, and say it was a simulation.

Previous: [Lab 09](../09-bridges/README.md) · Next: [Lab 11](../11-terminal/README.md)
