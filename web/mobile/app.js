// Mobile page: joystick, little data, and careful handling of background and network changes.
const { createApp, ref, computed, watch, onMounted } = Vue

createApp({
  setup() {
    const status = ref('connecting'), role = ref(''), rtt = ref(null), message = ref('')
    const state = ref({}), battery = ref(null), alerts = ref([]), lease = ref(null)
    const lastState = ref(0), clock = ref(performance.now())
    const needLogin = ref(false), token = ref(sessionStorage.getItem('dogToken') || '')
    const knob = ref({ x: 0, y: 0 })
    let dragging = false, turn = 0, stick = [0, 0]

    const live = computed(() => status.value === 'online' && clock.value - lastState.value < 2000)
    const canDrive = computed(() => !!lease.value && live.value && state.value.mode === 'WALK' && !state.value.estop)
    const fail = error => { message.value = `${error.code} ${error.message || ''}` }

    const client = new DogClient({
      channels: { state: 5, battery: 0.5 },       // a phone needs less data than a PC
      getToken: () => token.value,
      onStatus(value, newRole) {
        status.value = value
        if (newRole) { role.value = newRole; message.value = '' }
        if (value !== 'online') { lease.value = null; halt(); battery.value = null; alerts.value = [] }
        needLogin.value = value === 'login needed' || value === 'login failed'
      },
      onSnapshot(snapshot) { state.value = snapshot.state || {}; alerts.value = snapshot.alerts },
      onTelemetry(channel, data) {
        rtt.value = client.rtt === null ? null : client.rtt * 1000
        if (channel === 'state') { state.value = data; lastState.value = performance.now() }
        else battery.value = data
      },
      onEvent(name, data) {
        if (name === 'alert') {
          alerts.value = alerts.value.filter(a => a.code !== data.code)
          if (data.state === 'raised') alerts.value.push(data)
        } else if (name === 'control' && data.owner === null && lease.value) {
          lease.value = client.lease = null
          halt()
          message.value = `control lost: ${data.reason}`
        }
      },
      onError: fail,
    })
    const teleop = new Teleop(client)
    const drive = () => canDrive.value ? teleop.set(stick[0], stick[1], turn) : teleop.end()

    function move(event) {
      const box = event.currentTarget.getBoundingClientRect()
      let x = (event.clientX - box.left) / box.width * 2 - 1
      let y = (event.clientY - box.top) / box.height * 2 - 1
      const length = Math.max(1, Math.hypot(x, y))
      x /= length; y /= length
      knob.value = { x: x * 70, y: y * 70 }
      const dead = v => Math.abs(v) < 0.15 ? 0 : v      // ignore a shaky thumb
      stick = [Math.round(-dead(y) * 50) / 100, Math.round(-dead(x) * 30) / 100]
      drive()
    }
    function start(event) {
      if (!canDrive.value) return
      event.currentTarget.setPointerCapture(event.pointerId)
      dragging = true
      move(event)
    }
    const drag = event => { if (dragging) move(event) }
    function end() { dragging = false; stick = [0, 0]; knob.value = { x: 0, y: 0 }; drive() }
    function turnStart(event, value) { event.currentTarget.setPointerCapture(event.pointerId); turn = value; drive() }
    function turnEnd() { turn = 0; drive() }
    function halt() { dragging = false; turn = 0; stick = [0, 0]; knob.value = { x: 0, y: 0 }; teleop.end() }

    async function act(type, data = {}) {
      message.value = ''
      try { await client.request(type, { lease: client.lease, ...data }) } catch (error) { fail(error) }
    }
    async function toggle() {
      message.value = ''
      try {
        lease.value ? await client.release() : await client.claim()
      } catch (error) { fail(error) }
      lease.value = client.lease
    }
    function estop() {
      halt()
      client.request('estop.engage').catch(fail)
    }
    function login() {
      sessionStorage.setItem('dogToken', token.value)
      needLogin.value = false
      client.connect()
    }

    watch(canDrive, ok => { if (!ok) halt() })

    onMounted(() => {
      client.connect()
      setInterval(() => { clock.value = performance.now() }, 250)
      window.addEventListener('blur', halt)
      document.addEventListener('visibilitychange', () => {
        if (!document.hidden) return
        halt()                                   // app in background: stop and give up control
        client.release().catch(() => {})
        lease.value = null
      })
      // Wi-Fi <-> mobile network: the old socket is usually dead. Do not wait for it.
      window.addEventListener('online', () => client.connect())
      window.addEventListener('offline', () => { client.lost(1006) })
    })

    return { status, role, rtt, message, state, battery, alerts, lease, needLogin, token, knob, live, canDrive,
      start, drag, end, turnStart, turnEnd, act, toggle, estop, login }
  },
}).mount('#app')
