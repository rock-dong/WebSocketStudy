# Lab 01 · WebSocket basics (no ROS)

**Goal:** know what is on the wire, so you can debug it and explain it in an interview.

> **Depth:** do parts 1 and 3. **Skip part 2** (writing the protocol by hand) unless you are curious.

## 1 · Handshake 握手 and frames 帧

Terminal A: `python labs/01-websocket-basics/echo_server.py`
Terminal B: `python labs/01-websocket-basics/client.py`

You should see:

1. The connection starts as an HTTP `GET` with `Upgrade: websocket`. The server answers `101 Switching Protocols`.
2. A **text** frame and a **binary** frame. The same velocity is 34 characters as JSON and 12 bytes as three floats.
3. A ping and a pong. These are control frames; your application code does not see them.
4. A close with a **code** and a reason.

Also try it from the browser: open DevTools → Console and run

```js
const ws = new WebSocket('ws://localhost:8101')
ws.onmessage = e => console.log(e.data)
ws.onopen = () => ws.send('hello')
```

Then look at Network → WS → Messages.

## 2 · Write the protocol yourself (optional)

Terminal A: `python labs/01-websocket-basics/raw_server.py`
Terminal B: `python labs/01-websocket-basics/client.py --url ws://127.0.0.1:8102` (the text echo says `you said:`, then the binary step times out, because this server only handles text)

Read [raw_server.py](raw_server.py). Find:

- how `Sec-WebSocket-Accept` is made from the client key (SHA-1 + a fixed GUID, base64). It proves the server speaks WebSocket. It is **not** security.
- the frame header: FIN bit, opcode, mask bit, length (7, 16 or 64 bits)
- client frames are **masked**, server frames are not

| Opcode | Meaning | | Close code | Meaning |
|---|---|---|---|---|
| 0x1 | text | | 1000 | normal |
| 0x2 | binary | | 1001 | going away (page closed, server stops) |
| 0x8 | close | | 1006 | no close frame at all (seen locally, never sent) |
| 0x9 / 0xA | ping / pong | | 1008 | policy violation |
| | | | 1009 | message too big |
| | | | 1011 | server error, or keepalive timeout |
| | | | 4000–4999 | your own codes |

## 3 · Break it: a dead link that looks alive

Terminal A: `python labs/01-websocket-basics/echo_server.py --tick`
Terminal B: `python labs/01-websocket-basics/blackhole.py --after 5`
Terminal C: `python labs/01-websocket-basics/watch.py --ping 0`

After 5 s the ticks stop, but the state stays `OPEN`. TCP does not know the other side is gone. Fix it:

```bash
python labs/01-websocket-basics/watch.py --ping 1
```

Now the client detects it in about 2 s.

**Lesson for robots:** never treat "socket is open" as "robot is reachable". Use a heartbeat 心跳 in both directions. Browsers cannot send ping frames from JavaScript, so web apps add their own `ping` message (Lab 03).

## 4 · Exercise

Change `echo_server.py`: when the client sends `bye`, close with **your own** close code `4001` and the reason `said bye`. Restart it and test from the browser console:

```js
const ws = new WebSocket('ws://localhost:8101')
ws.onclose = e => console.log(e.code, e.reason)
ws.onopen = () => ws.send('bye')
```

<details><summary>Answer</summary>

First line inside `async for message in ws:`

```python
if message == "bye":
    await ws.close(4001, "said bye")
    break
```

The browser prints `4001 "said bye"`. Our gateway uses the same idea: `4401` means "login failed".

</details>

Optional, for part 2: make `raw_server.py` also echo binary frames. Add `elif opcode == 0x2: writer.write(frame(0x2, data))`.

## Check

```bash
python labs/01-websocket-basics/check.py
```

## Interview questions

1. *WebSocket vs HTTP polling vs SSE?* Polling repeats requests; SSE is server → client only; WebSocket is two-way on one connection, which fits command + telemetry.
2. *What does WebSocket not give you?* No request/reply matching, no message types, no login, no reconnect, no "was it executed". You design those (Lab 03).
3. *Can a WebSocket lose messages?* Not inside one healthy connection (TCP keeps order). But messages in flight can be lost when the connection breaks.

Previous: [Lab 00](../00-setup/README.md) · Next: [Lab 02](../02-first-bridge/README.md)
