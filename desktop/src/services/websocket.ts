export type ConnectionStatus = 'connecting' | 'connected' | 'disconnected'

export type ServerMessage =
  | { type: 'ready'; version: string }
  | { type: 'chat_reply'; text: string }
  | { type: 'error'; message: string }

type BackendInfo = { url: string; token: string }

type Handlers = {
  onStatus: (status: ConnectionStatus) => void
  onMessage: (message: ServerMessage) => void
}

export class BackendClient {
  private info: BackendInfo
  private handlers: Handlers
  private ws: WebSocket | null = null
  private retryTimer: number | undefined
  private attempt = 0
  private stopped = false

  constructor(info: BackendInfo, handlers: Handlers) {
    this.info = info
    this.handlers = handlers
  }

  start() {
    this.stopped = false
    this.connect()
  }

  stop() {
    this.stopped = true
    window.clearTimeout(this.retryTimer)
    const ws = this.ws
    this.ws = null // so the old socket's onclose knows it is stale
    ws?.close()
  }

  // Returns false if the message could not be sent (not connected).
  send(message: object): boolean {
    if (this.ws?.readyState !== WebSocket.OPEN) return false
    this.ws.send(JSON.stringify(message))
    return true
  }

  private connect() {
    this.handlers.onStatus('connecting')
    const ws = new WebSocket(this.info.url)
    this.ws = ws

    ws.onopen = () => {
      // Authenticate immediately. We are NOT "connected" until the server says ready.
      ws.send(JSON.stringify({ type: 'auth', token: this.info.token }))
    }

    ws.onmessage = (event) => {
      let message: ServerMessage
      try {
        message = JSON.parse(String(event.data))
      } catch {
        return
      }
      if (message.type === 'ready') {
        this.attempt = 0
        this.handlers.onStatus('connected')
      }
      this.handlers.onMessage(message)
    }

    ws.onclose = () => {
      if (this.ws !== ws) return // stale socket from before stop()/reconnect
      this.ws = null
      this.handlers.onStatus('disconnected')
      this.scheduleRetry()
    }
  }

  private scheduleRetry() {
    if (this.stopped) return
    // Exponential backoff: 0.5s, 1s, 2s, 4s, then every 5s.
    const delay = Math.min(500 * 2 ** this.attempt, 5000)
    this.attempt += 1
    this.retryTimer = window.setTimeout(() => this.connect(), delay)
  }
}