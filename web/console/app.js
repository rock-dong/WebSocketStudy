// PC console. All protocol work is in /dogclient.js; this file is UI state.
const { createApp, ref, computed, watch, onMounted } = Vue

createApp({
  setup() {
    // ?break=stale (Lab 07): keep showing old values as if they were live.
    const broken = new URLSearchParams(location.search).get('break') === 'stale'
    const status = ref('connecting'), role = ref(''), rtt = ref(null)
    const state = ref({}), battery = ref(null), motors = ref(null), system = ref(null)
    const alerts = ref([]), tasks = ref({}), log = ref([]), showAll = ref(false)
    const lastState = ref(0), clock = ref(performance.now())
    const needLogin = ref(false), token = ref(sessionStorage.getItem('dogToken') || '')
    const pressed = ref([]), scale = ref(60), canvas = ref(null)
    const lease = ref(null)
    let grid = null, counter = 0
    const quiet = new Set(), taskStates = new Map()

    const live = computed(() => broken || (status.value === 'online' && clock.value - lastState.value < 1500))
    const mine = computed(() => !!lease.value && status.value === 'online')
    const canDrive = computed(() => mine.value && live.value && state.value.mode === 'WALK' && !state.value.estop)
    const taskList = computed(() => Object.values(tasks.value).slice(-4).reverse())

    const keys = [
      { key: 'q', label: 'turn left', v: [0, 0, 1] }, { key: 'w', label: 'forward', v: [0.6, 0, 0] },
      { key: 'e', label: 'turn right', v: [0, 0, -1] }, { key: 'a', label: 'left', v: [0, 0.4, 0] },
      { key: 's', label: 'back', v: [-0.6, 0, 0] }, { key: 'd', label: 'right', v: [0, -0.4, 0] },
    ]

    const fail = error => ElementPlus.ElMessage({ type: 'error', grouping: true, message: `${error.code} ${error.message || ''}` })

    const client = new DogClient({
      channels: { state: 10, motors: 2, battery: 1, system: 1, map: 1 },
      getToken: () => token.value,
      onStatus(value, newRole) {
        status.value = value
        if (newRole) role.value = newRole
        if (value !== 'online') {
          lease.value = null
          release([...pressed.value])
          if (!broken) { battery.value = motors.value = system.value = null; alerts.value = [] }
        }
        needLogin.value = value === 'login needed' || value === 'login failed'
      },
      onSnapshot(snapshot) {
        state.value = snapshot.state || {}
        alerts.value = snapshot.alerts
        tasks.value = Object.fromEntries(snapshot.tasks.map(t => [t.task_id, t]))
      },
      onTelemetry(channel, data) {
        rtt.value = client.rtt === null ? null : client.rtt * 1000
        if (channel === 'state') {
          state.value = data
          lastState.value = performance.now()
          draw()
        } else if (channel === 'battery') battery.value = data
        else if (channel === 'motors') motors.value = data
        else if (channel === 'system') system.value = data
        else if (channel === 'map') { grid = data; draw() }
      },
      onEvent(name, data) {
        if (name === 'alert') {
          alerts.value = alerts.value.filter(a => a.code !== data.code)
          if (data.state === 'raised') alerts.value.push(data)
        } else if (name === 'control' && data.owner === null && lease.value) {
          lease.value = client.lease = null
          release([...pressed.value])
          ElementPlus.ElMessage({ type: 'warning', message: `control lost: ${data.reason}` })
        }
      },
      onTask(task) { tasks.value = { ...tasks.value, [task.task_id]: task }; draw() },
      onError: fail,
      onLog(dir, message) {
        // Hide the repetitive traffic, and the successful acks that belong to it.
        const noisy = ['telemetry', 'control.heartbeat', 'ping'].includes(message.type)
        if (dir === 'out' && (noisy || message.type === 'robot.move')) quiet.add(message.id)
        let boring = noisy || (message.type === 'ack' && message.ok && quiet.delete(message.ref))
        if (message.type === 'task') {             // progress repeats; show state changes only
          boring = taskStates.get(message.data.task_id) === message.data.state
          taskStates.set(message.data.task_id, message.data.state)
        }
        if (boring && !showAll.value) return
        const text = JSON.stringify(dir === 'out' && message.type === 'auth' ? { ...message, data: { token: '***' } } : message)
        log.value = [{ n: ++counter, dir, text: text.slice(0, 220) }, ...log.value.slice(0, 59)]
      },
    })
    const teleop = new Teleop(client)

    function drive() {
      const sum = [0, 0, 0]
      for (const k of keys) if (pressed.value.includes(k.key)) k.v.forEach((v, i) => sum[i] += v * scale.value / 100)
      teleop.set(...sum.map(v => Math.round(v * 100) / 100))
    }
    function press(key) {
      if (!canDrive.value || pressed.value.includes(key)) return
      pressed.value = [...pressed.value, key]
      drive()
    }
    function release(which) {
      const names = Array.isArray(which) ? which : [which]
      if (!names.some(n => pressed.value.includes(n))) return
      pressed.value = pressed.value.filter(k => !names.includes(k))
      drive()
    }
    function down(event, key) {
      event.currentTarget.setPointerCapture(event.pointerId)
      press(key)
    }

    async function act(type, data = {}, needsLease = true) {
      try {
        await client.request(type, needsLease ? { lease: client.lease, ...data } : data)
      } catch (error) { fail(error) }
    }
    async function toggle() {
      try {
        mine.value ? await client.release() : await client.claim()
        lease.value = client.lease
      } catch (error) { fail(error) }
    }
    function estop() {
      release([...pressed.value])
      act('estop.engage', {}, false)
    }
    const localize = () => act('nav.localize', { x: state.value.x, y: state.value.y, yaw: state.value.yaw })
    function goTo(event) {
      if (!mine.value || !grid) return
      const box = event.target.getBoundingClientRect()
      const size = grid.width * grid.resolution
      const x = grid.origin[0] + (event.clientX - box.left) / box.width * size
      const y = grid.origin[1] + (1 - (event.clientY - box.top) / box.height) * size
      const round = v => Math.max(-4.5, Math.min(4.5, Math.round(v * 100) / 100))
      act('nav.go', { request_id: `ui-${Date.now()}`, x: round(x), y: round(y), yaw: 0 })
    }
    function login() {
      sessionStorage.setItem('dogToken', token.value)
      needLogin.value = false
      client.connect()
    }

    function draw() {
      const c = canvas.value?.getContext('2d')
      if (!c) return
      c.clearRect(0, 0, 400, 400)
      const origin = grid ? grid.origin[0] : -5, size = grid ? grid.width * grid.resolution : 10
      const px = x => (x - origin) / size * 400
      const py = y => 400 - (y - origin) / size * 400   // map y points up, canvas y points down
      if (grid) {
        const cell = 400 / grid.width
        let index = 0
        for (const [value, count] of grid.rle) {
          for (let i = 0; i < count; i++, index++) {
            if (value < 0) continue
            c.fillStyle = value ? '#111827' : '#f9fafb'
            c.fillRect((index % grid.width) * cell, 400 - (Math.floor(index / grid.width) + 1) * cell, cell, cell)
          }
        }
      }
      for (const t of Object.values(tasks.value)) {
        if (t.state !== 'running') continue
        c.fillStyle = '#16a34a'
        c.beginPath(); c.arc(px(t.goal.x), py(t.goal.y), 7, 0, 7); c.fill()
      }
      const s = state.value
      if (s.x === undefined) return
      c.save()
      c.translate(px(s.x), py(s.y))
      c.rotate(-s.yaw)
      c.fillStyle = '#2563eb'
      c.beginPath(); c.moveTo(12, 0); c.lineTo(-8, 8); c.lineTo(-8, -8); c.fill()
      c.restore()
    }

    watch(canDrive, ok => { if (!ok) release([...pressed.value]) })
    const show = v => live.value && v !== undefined && v !== null ? v.toFixed(2) : '—'

    onMounted(() => {
      client.connect()
      setInterval(() => { clock.value = performance.now() }, 250)
      window.addEventListener('keydown', e => {
        if (!e.repeat && !e.ctrlKey && !e.metaKey && e.target.tagName !== 'INPUT') press(e.key.toLowerCase())
      })
      window.addEventListener('keyup', e => release(e.key.toLowerCase()))
      window.addEventListener('blur', () => release([...pressed.value]))
      document.addEventListener('visibilitychange', () => {
        if (document.hidden && mine.value) {       // nobody is looking: give up control
          release([...pressed.value])
          client.release().catch(() => {})
          lease.value = null
        }
      })
      draw()
    })

    return { status, role, rtt, state, battery, motors, system, alerts, log, showAll, needLogin, token,
      pressed, scale, canvas, live, mine, canDrive, taskList, keys, down, up: release, act, toggle, estop,
      localize, goTo, login, show }
  },
}).use(ElementPlus).mount('#app')
