# Lab 07 · PC console (Vue 3 + Element Plus)

**Goal:** an operator screen for motion, mapping, navigation, motors, system and battery, built on protocol v1.

## 1 · Run

Terminal A: `python -m board.node` · Terminal B: `python -m gateway` · Browser: <http://localhost:8100>

Do this tour. Keep DevTools → Network → WS → Messages open.

1. **Take control** → **WALK** → hold **W** (keyboard or button) → release.
2. **Start mapping** → drive and turn → **Save map** → **Localize here**.
3. Click the map. Watch the task table. Try **Cancel**.
4. **E-STOP**, then **Reset e-stop**.
5. **low_battery**, **hot_motor**, **clear**.
6. Open a second window. It can watch and press E-STOP, but "Take control" is refused.

No build step: edit a file and reload the page.

## 2 · How it is split

| File | Job |
|---|---|
| [web/dogclient.js](../../web/dogclient.js) | socket, login, clock sync, ack matching, heartbeat, reconnect. No UI |
| `Teleop` (same file) | repeat the velocity at 10 Hz, always finish with stop |
| [web/console/app.js](../../web/console/app.js) | UI state: what is shown, which button is enabled |
| [web/console/index.html](../../web/console/index.html) | layout |

A UI must stop motion on: button release, `pointercancel`, key up, window `blur`, hidden tab, lost control, lost connection. Find each one in the code.

## 3 · Break it: old data shown as live

Open <http://localhost:8100/?break=stale>, then stop the **board** (terminal A), and then stop the **gateway** too. The numbers stay and look normal. An operator would trust them.

Open the page without `?break=stale` and repeat: the screen is greyed, marked **STALE**, and the values become `—`.

**Stale data 过期数据 is more dangerous than no data.**

## 4 · Exercise

Add a **Go home** button that navigates to (0, 0).

<details><summary>Answer</summary>

`index.html`, in the map card:

```html
<el-button :disabled="!mine || !state.localized" @click="goHome">Go home</el-button>
```

`app.js`, next to `localize` (and add `goHome` to the returned object):

```js
const goHome = () => act('nav.go', { request_id: `ui-${Date.now()}`, x: 0, y: 0, yaw: 0 })
```

</details>

## Check

```bash
python labs/07-console/check.py
```

## Interview questions

1. *Where do you keep the socket in a Vue app?* In one client object outside the components; components read reactive state. Then page changes do not reconnect.
2. *10 Hz state for 50 widgets: too slow?* Vue batches updates. For high-rate charts or maps, draw on a canvas and throttle.

Previous: [Lab 06](../06-tasks/README.md) · Next: [Lab 08](../08-mobile/README.md)
