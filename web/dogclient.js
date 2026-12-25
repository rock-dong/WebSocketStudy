// Protocol v1 client for browsers. Shared by the PC console and the mobile page.
// It owns the socket: login, clock sync, heartbeat, reconnect. The page only reacts.
class DogClient {
  constructor(options) {
    this.options = options          // { channels, getToken, onStatus, onTelemetry, onEvent, onTask, onSnapshot, onError, onLog }
    this.pending = new Map()
    this.lease = null
    this.offset = 0                 // server time minus local time, seconds
    this.rtt = null
    this.delay = 500
    this.ready = false
    this.counter = 0
    this.heartbeatTimer = setInterval(() => {
      if (this.lease) this.send('control.heartbeat', { lease: this.lease })
    }, 1000)
    this.pingTimer = setInterval(() => this.watchLink(), 2000)
  }

  emit(name, ...args) { this.options[name]?.(...args) }
  now() { return performance.now() / 1000 }
  serverNow() { return this.now() + this.offset }

  connect() {
    this.disconnect()
    this.emit('onStatus', 'connecting')
    const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
    const ws = this.ws = new WebSocket(`${scheme}://${location.host}/ws`, 'dog.v1')
    this.lastMessage = this.now()
    ws.onmessage = event => this.receive(JSON.parse(event.data))
    ws.onclose = event => this.lost(event.code)
  }

  // Drop the current socket without waiting for a close handshake.
  disconnect() {
    clearTimeout(this.retry)
    if (this.ws) {
      this.ws.onmessage = this.ws.onclose = null
      this.ws.close()
      this.ws = null
    }
    this.pending.forEach(p => p.reject({ code: 'DISCONNECTED' }))
    this.pending.clear()
    this.ready = false
    this.lease = null               // control is never taken back automatically
  }

  lost(code) {
    this.disconnect()
    if (code === 4401) return this.emit('onStatus', 'login failed')
    this.emit('onStatus', 'offline')
    const wait = this.delay * (0.5 + Math.random() / 2)
    this.delay = Math.min(this.delay * 2, 8000)
    this.retry = setTimeout(() => this.connect(), wait)
  }

  // A dead Wi-Fi link does not close the socket. Silence is the only sign.
  watchLink() {
    if (!this.ready) return
    if (this.now() - this.lastMessage > 5) return this.lost(1006)
    this.ping().catch(() => {})
  }

  send(type, data = {}) {
    if (this.ws?.readyState !== 1) return null
    const id = `${++this.counter}-${Math.random().toString(36).slice(2, 8)}`
    const message = { v: 1, type, id, data }
    this.emit('onLog', 'out', message)
    this.ws.send(JSON.stringify(message))
    return id
  }

  request(type, data = {}) {
    return new Promise((resolve, reject) => {
      const id = this.send(type, data)
      if (!id) return reject({ code: 'DISCONNECTED' })
      const timer = setTimeout(() => { this.pending.delete(id); reject({ code: 'TIMEOUT' }) }, 5000)
      this.pending.set(id, {
        resolve: value => { clearTimeout(timer); resolve(value) },
        reject: error => { clearTimeout(timer); reject(error) },
      })
    })
  }

  receive(message) {
    this.lastMessage = this.now()
    this.emit('onLog', 'in', message)
    if (message.type === 'hello') this.start(message.data)
    else if (message.type === 'ack') {
      const waiting = this.pending.get(message.ref)
      this.pending.delete(message.ref)
      if (waiting) message.ok ? waiting.resolve(message.data) : waiting.reject(message.error)
      else if (!message.ok) this.emit('onError', message.error)
    } else if (message.type === 'telemetry') this.emit('onTelemetry', message.channel, message.data)
    else if (message.type === 'event') this.emit('onEvent', message.name, message.data)
    else if (message.type === 'task') this.emit('onTask', message.data)
  }

  async start(hello) {
    try {
      let role = 'operator'
      if (hello.auth_required) {
        const token = this.options.getToken?.()
        if (!token) {
          this.disconnect()
          return this.emit('onStatus', 'login needed')
        }
        role = (await this.request('auth', { token })).role
      }
      this.offset = 0
      this.rtt = null
      for (let i = 0; i < 3; i++) await this.ping()
      await this.request('telemetry.subscribe', { channels: this.options.channels, flow: false })
      this.emit('onSnapshot', await this.request('state.get'))
      this.ready = true
      this.delay = 500
      this.emit('onStatus', 'online', role)
    } catch (error) {
      this.emit('onError', error)
    }
  }

  async ping() {
    const sent = this.now()
    const reply = await this.request('ping', { t: sent })
    const received = this.now(), rtt = received - sent
    // Trust the fastest round trips most.
    if (this.rtt === null || rtt <= this.rtt * 1.5) this.offset = reply.server_time - (sent + received) / 2
    this.rtt = rtt
  }

  async claim() { this.lease = (await this.request('control.claim')).lease }

  async release() {
    const lease = this.lease
    this.lease = null
    if (lease) await this.request('control.release', { lease })
  }

  move(vx, vy, wz) {
    if (this.lease) this.send('robot.move', { lease: this.lease, vx, vy, wz, expires: this.serverNow() + 0.5 })
  }

  stop() {
    if (this.lease) this.send('robot.stop', { lease: this.lease })
  }
}

// Hold-to-drive: repeats the velocity at 10 Hz and always ends with a stop.
class Teleop {
  constructor(client) {
    this.client = client
    this.velocity = null
    this.timer = null
  }

  set(vx, vy, wz) {
    if (!vx && !vy && !wz) return this.end()
    this.velocity = [vx, vy, wz]
    if (this.timer) return
    this.client.move(...this.velocity)
    this.timer = setInterval(() => this.client.move(...this.velocity), 100)
  }

  end() {
    if (!this.timer) return
    clearInterval(this.timer)
    this.timer = null
    this.client.stop()
  }
}
