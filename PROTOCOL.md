# Dog protocol v1

The contract between the apps (PC, mobile) and the gateway. New to this? See the [slides](web/slides/index.html) first. Code: [gateway/protocol.py](gateway/protocol.py).

## Connection

| Item | Value |
|---|---|
| URL | `ws://localhost:8100/ws` (`wss://` with `--tls`) |
| Subprotocol | `dog.v1` (`Sec-WebSocket-Protocol`) |
| Frames | UTF-8 JSON text, one message per frame, client → server at most 4 KiB |
| Protocol ping | gateway pings every 5 s and closes after 5 s without a pong |

## Envelope

```json
{"v": 1, "type": "robot.move", "id": "m-17", "data": {"lease": "9f2c41aa", "vx": 0.3, "vy": 0, "wz": 0, "expires": 5123.6}}
```

- `v` protocol version. `type` what it is. `id` chosen by the client, 1–64 characters, unique per connection.
- Input is strict: unknown fields, wrong types, out-of-range numbers, `NaN` are refused.

## Server messages

```json
{"v":1,"type":"hello","data":{"session":"a1b2c3","server_time":5120.2,"auth_required":false,"lease_ttl":3,"deadman":0.3}}
{"v":1,"type":"ack","ref":"m-17","ok":true,"data":{}}
{"v":1,"type":"ack","ref":"m-18","ok":false,"error":{"code":"STALE","message":"command expired 120 ms ago"}}
{"v":1,"type":"telemetry","channel":"state","seq":42,"stamp":5121.0,"data":{}}
{"v":1,"type":"event","name":"alert","data":{"state":"raised","code":"BATTERY_LOW","level":"warning","message":"Battery below 20%"}}
{"v":1,"type":"task","data":{"task_id":"nav-1","request_id":"r-1","state":"running","distance":1.4,"goal":{"x":2,"y":0,"yaw":0}}}
```

Rules:

1. Every request gets an `ack` with `ref` = its `id`. The only exception is `telemetry.ack`.
2. Acks may arrive **out of order**: slow requests (`robot.mode`, `map.*`, `nav.go`) do not block fast ones. Match by `ref`.
3. A repeated `id` is not executed again. You get the first ack back with `"duplicate": true` (last 200 ids).
4. `ok: true` means **accepted by the gateway**. Proof that the robot moved comes from telemetry.
5. Clients must ignore unknown fields and unknown message types **from the server**, so the server can add things without breaking old apps. A breaking change needs `v: 2`.

## Requests

| type | data | Lease | Viewer |
|---|---|---|---|
| `auth` | `token` | – | ✓ |
| `ping` | `t` → reply `{t, server_time}` | – | ✓ |
| `state.get` | → full snapshot (state, battery, motors, alerts, tasks, owner) | – | ✓ |
| `telemetry.subscribe` | `channels: {name: Hz}`, `flow` | – | ✓ |
| `telemetry.unsubscribe` | `channels: [name]` | – | ✓ |
| `telemetry.ack` | `channel`, `seq` | – | ✓ |
| `control.claim` | → `{lease, ttl, deadman}` | – | |
| `control.heartbeat` | `lease` | ✓ | |
| `control.release` | `lease` | ✓ | |
| `robot.mode` | `lease`, `mode: STAND \| WALK` | ✓ | |
| `robot.move` | `lease`, `vx` ±0.6, `vy` ±0.4, `wz` ±1.0, `expires` | ✓ | |
| `robot.stop` | `lease` | ✓ | |
| `estop.engage` | – (always allowed, never rate limited) | – | ✓ |
| `estop.reset` | `lease` | ✓ | |
| `map.start` / `map.save` | `lease` | ✓ | |
| `nav.localize` | `lease`, `x`, `y`, `yaw` | ✓ | |
| `nav.go` | `lease`, `request_id`, `x`, `y`, `yaw` | ✓ | |
| `nav.cancel` | `lease`, `task_id` | ✓ | |
| `sim.fault` | `name: low_battery \| hot_motor \| clear` (simulation only) | – | |

Channels: `state`, `motors`, `battery`, `system`, `map`. Rate 0.1–50 Hz. A channel is `null` when the robot is offline. `map` is sent only when it changes, run-length encoded: `[[value, count], …]` with -1 unknown, 0 free, 100 wall.

Events: `control` (owner changed), `motion_stopped` (deadman, sent to the owner), `estop`, `alert`, `robot` (online/offline).

## Safety rules

| Rule | Value |
|---|---|
| Lease: control ends without a message from the owner | 3 s |
| Deadman 失能保护: motion stops without a new `robot.move` | 0.3 s (send at 10 Hz) |
| Command expiry: `expires` is in **server** time, at most 1 s ahead | client learns the offset from `ping` |
| Board watchdog, independent of the gateway | 0.5 s |
| Disconnect | release control, stop. A navigation task **continues** |
| E-stop | latched on the board until `estop.reset` |

## Error codes

`BAD_JSON` `BAD_MESSAGE` `UNSUPPORTED_VERSION` `UNKNOWN_TYPE` `IN_PROGRESS` `RATE_LIMITED`
`UNAUTHORIZED` `FORBIDDEN` `BUSY` `NOT_OWNER` `STALE` `ROBOT_OFFLINE` `ESTOPPED` `NOT_IN_WALK`
`TASK_ACTIVE` `NO_MAP` `NOT_LOCALIZED` `NOT_FOUND` `REJECTED` `UNAVAILABLE` `INTERNAL`

## Close codes

| Code | Meaning |
|---|---|
| 1008 | wrong `Origin` (refused during the handshake) |
| 1009 | message bigger than 4 KiB |
| 1013 | client too slow |
| 4401 | login failed or timed out; in the web terminal also logged out or time limit |

## HTTP

The web terminal (`--terminals`) has its own addresses, see [Lab 11](labs/11-terminal/README.md).

`GET /api/health` (open) · `GET /api/state` (with `--auth`: header `Authorization: Bearer <token>`)
