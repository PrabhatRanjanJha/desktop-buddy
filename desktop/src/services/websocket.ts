export type ConnectionStatus = 'connecting' | 'connected' | 'disconnected'

export type ServerMessage =
  | { type: 'ready'; version: string }
  | { type: 'chat_chunk'; id: string; segment_id: string; text: string }
  | { type: 'text_discard'; id: string; segment_id: string }
  | { type: 'chat_done'; id: string }
  | { type: 'chat_cancelled'; id: string }
  | { type: 'agent_state'; state: 'IDLE' | 'THINKING' | 'EXECUTING' | 'WAITING_APPROVAL' | 'ERROR' }
  | { type: 'tool_started'; id: string; call_id: string; tool: string; summary: string }
  | { type: 'tool_finished'; id: string; call_id: string; tool: string; status: 'SUCCEEDED' | 'NOT_VERIFIED' | 'FAILED' | 'DENIED' | 'INVALID'; summary: string }
  | { type: 'approval_request'; id: string; call_id: string; tool: string; description: string; expires_in_s: number }
  | { type: 'error'; message: string; id?: string | null }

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
    this.ws = null
    ws?.close()
  }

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
      if (this.ws !== ws) return
      this.ws = null
      this.handlers.onStatus('disconnected')
      this.scheduleRetry()
    }
  }

  private scheduleRetry() {
    if (this.stopped) return
    const delay = Math.min(500 * 2 ** this.attempt, 5000)
    this.attempt += 1
    this.retryTimer = window.setTimeout(() => this.connect(), delay)
  }
}