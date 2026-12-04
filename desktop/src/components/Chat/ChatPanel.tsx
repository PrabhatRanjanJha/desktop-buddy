import { useEffect, useRef, useState } from 'react'
import type { ApprovalRequest, AgentState, ChatMessage } from '../../hooks/useChat'
import { setHover } from '../../lib/interactive'
import type { ConnectionStatus } from '../../services/websocket'

const STATUS_LABEL: Record<ConnectionStatus, string> = {
  connecting: 'Connecting...',
  connected: 'Connected',
  disconnected: 'Offline',
}

type Props = {
  messages: ChatMessage[]
  status: ConnectionStatus
  busy: boolean
  agentState: AgentState
  approval: ApprovalRequest | null
  onApproval: (approved: boolean) => void
  onSend: (text: string) => void
  onStop: () => void
  onClose: () => void
}

export default function ChatPanel({
  messages,
  status,
  busy,
  agentState,
  approval,
  onApproval,
  onSend,
  onStop,
  onClose,
}: Props) {
  const [draft, setDraft] = useState('')
  const [secondsLeft, setSecondsLeft] = useState(0)
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    window.pet?.focus()
    const t = window.setTimeout(() => inputRef.current?.focus(), 50)
    return () => {
      window.clearTimeout(t)
      setHover('chat', false)
    }
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' })
  }, [messages])

  useEffect(() => {
    if (!approval) {
      return
    }
    const update = () => setSecondsLeft(Math.max(0, Math.ceil((approval.expiresAt - Date.now()) / 1000)))
    update()
    const timer = window.setInterval(update, 1000)
    return () => window.clearInterval(timer)
  }, [approval])

  const submit = () => {
    if (busy || !draft.trim()) return // keep the draft while a reply is streaming
    onSend(draft)
    setDraft('')
  }

  return (
    <div
      className="chat"
      onMouseEnter={() => setHover('chat', true)}
      onMouseLeave={() => setHover('chat', false)}
    >
      <div className="chat-header">
        <span>Buddy</span>
        <span className={`chat-status chat-status-${status}`}>
          {STATUS_LABEL[status]} · {agentState.toLowerCase().replace('_', ' ')}
        </span>
        <button className="chat-close" onClick={onClose} aria-label="Close chat">
          ×
        </button>
      </div>

      <div className="chat-messages">
        {messages.map((m) => (
          <div key={m.id} className={`chat-msg chat-msg-${m.role}${m.toolStatus ? ` tool-${m.toolStatus.toLowerCase().replace('_', '-')}` : ''}`}>
            {m.text || '...'}
          </div>
        ))}
        {approval && (
          <div className="approval-card">
            <div className="approval-title">Allow {approval.tool}?</div>
            <div className="approval-description">{approval.description}</div>
            <div className="approval-actions">
              <button onClick={() => onApproval(true)} disabled={secondsLeft === 0}>Allow</button>
              <button className="deny" onClick={() => onApproval(false)}>Deny</button>
              <span>{secondsLeft}s</span>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="chat-input-row">
        <input
          ref={inputRef}
          value={draft}
          placeholder="Say something..."
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') submit()
            if (e.key === 'Escape') onClose()
          }}
        />
        {busy ? (
          <button className="chat-stop" onClick={onStop}>
            Stop
          </button>
        ) : (
          <button onClick={submit}>Send</button>
        )}
      </div>
    </div>
  )
}