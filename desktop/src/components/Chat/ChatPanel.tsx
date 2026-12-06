import { useEffect, useRef, useState } from 'react'
import type { ApprovalRequest, AgentState } from '../../hooks/useChat'
import type { TimelineEvent } from '../../lib/chatTimeline'
import { setHover } from '../../lib/interactive'
import type { ConnectionStatus } from '../../services/websocket'

const STATUS_LABEL: Record<ConnectionStatus, string> = {
  connecting: 'Connecting...',
  connected: 'Connected',
  disconnected: 'Offline',
}

const TOOL_STATUS_LABEL: Record<NonNullable<Extract<TimelineEvent, { type: 'tool' }>['status']>, string> = {
  SUCCEEDED: 'verified',
  NOT_VERIFIED: 'not verified',
  FAILED: 'failed',
  DENIED: 'denied',
  INVALID: 'invalid',
}

type Props = {
  timeline: TimelineEvent[]
  status: ConnectionStatus
  busy: boolean
  stopping: boolean
  agentState: AgentState
  approval: ApprovalRequest | null
  onApproval: (approved: boolean) => void
  onSend: (text: string) => void
  onStop: () => void
  onClose: () => void
}

export default function ChatPanel({
  timeline,
  status,
  busy,
  stopping,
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
  }, [timeline])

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
        {timeline.map((item) => {
          if (item.type === 'approval') {
            if (approval?.callId !== item.callId) return null
            return (
              <div key={item.id} className="approval-card">
                <div className="approval-title">Allow {item.tool}?</div>
                <div className="approval-description">{item.description}</div>
                <div className="approval-actions">
                  <button onClick={() => onApproval(true)} disabled={secondsLeft === 0}>Allow</button>
                  <button className="deny" onClick={() => onApproval(false)}>Deny</button>
                  <span>{secondsLeft}s</span>
                </div>
              </div>
            )
          }
          const role = item.type === 'text-chunk' ? 'pet'
            : item.type === 'tool' ? 'tool'
              : item.type === 'user' ? 'user'
                : 'system'
          const statusClass = item.type === 'tool' && item.status
            ? ` tool-${item.status.toLowerCase().replace('_', '-')}`
            : ''
          return (
            <div key={item.id} className={`chat-msg chat-msg-${role}${statusClass}`}>
              {item.type === 'tool' ? (
                <>
                  <span>{item.text || '...'}</span>
                  {item.status && <span className="tool-status-badge">{TOOL_STATUS_LABEL[item.status]}</span>}
                </>
              ) : 'text' in item ? item.text || '...' : ''}
            </div>
          )
        })}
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
        {stopping ? (
          <button className="chat-stop" disabled>Stopping...</button>
        ) : busy ? (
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