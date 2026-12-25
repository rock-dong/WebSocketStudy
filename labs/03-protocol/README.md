# Lab 03 · Protocol design

**Goal:** turn "some JSON" into a contract that a PC team, a mobile team and you can all build against.

> **Depth:** learn the envelope, `id`/`ref`, error codes and validation well. For repeated ids and versions, run the script and know the reason; skip the code.

Read [PROTOCOL.md](../../PROTOCOL.md) first, then [gateway/protocol.py](../../gateway/protocol.py).

## 1 · Run

Terminal A: `python -m board.node`
Terminal B: `python -m gateway`
Terminal C:

```bash
python labs/03-protocol/try_protocol.py
curl -s localhost:8100/api/state | python -m json.tool
```

## 2 · Design questions and the answers chosen here

| Question | Choice | Why |
|---|---|---|
| How does the app know what happened? | every request has an `id`, every answer a `ref` | WebSocket has no request/reply |
| What if the app resends? | repeated `id` returns the first ack | a retry must not move the robot twice |
| Errors | fixed `code` for programs, `message` for people | the app can translate and react |
| Versions | `v` field + `dog.v1` subprotocol | old apps fail loudly, not strangely |
| Validation | strict at the gateway | never pass unchecked input to motors |
| Format | JSON | readable in DevTools. Protobuf is smaller and typed, but harder to debug |

## 3 · Break it

1. In `protocol.py` change `extra="forbid"` to `extra="ignore"`, restart B and run the script. Now a typo such as `"vX": 0.3` next to `"vx": 0` would be silently accepted. Put it back.
2. An old app sends `v: 0`. Read the answer. Without a version field you could not tell an old app from a broken one.

## 4 · Exercise

Add a request `robot.describe` that returns the speed limits. A viewer must be allowed to call it.

<details><summary>Answer</summary>

`protocol.py`, in `MESSAGES`: `"robot.describe": NoData,`

`app.py`: add `"robot.describe"` to `VIEWER_ALLOWED`, and in `dispatch`, next to `ping`:

```python
if kind == "robot.describe":
    return {"vx": 0.6, "vy": 0.4, "wz": 1.0}
```

Also add a row to `PROTOCOL.md`. It is a new type, so `v` stays 1.

</details>

## Check

```bash
python labs/03-protocol/check.py
```

## Interview questions

1. *How do you change the protocol without breaking installed apps?* Only add optional things; clients ignore unknown server fields; breaking changes get a new version and the server supports both for a time.
2. *When would you move to Protobuf or binary?* High-rate data (joints, images, point clouds) or a slow link. Keep commands readable as long as size is not a measured problem.
3. *Why not only HTTP for commands?* It works for slow actions, but hold-to-drive needs 10 messages a second and server push on the same connection.

Previous: [Lab 02](../02-first-bridge/README.md) · Next: [Lab 04](../04-safe-motion/README.md)
