import { useEffect, useRef, useState } from 'react'
import type { ChatMessage } from '../../hooks/useChat'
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
  onSend: (text: string) => void
  onStop: () => void
  onClose: () => void
}

export default function ChatPanel({ messages, status, busy, onSend, onStop, onClose }: Props) {
  const [draft, setDraft] = useState('')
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
        <span className={`chat-status chat-status-${status}`}>{STATUS_LABEL[status]}</span>
        <button className="chat-close" onClick={onClose} aria-label="Close chat">
          ×
        </button>
      </div>

      <div className="chat-messages">
        {messages.map((m) => (
          <div key={m.id} className={`chat-msg chat-msg-${m.role}`}>
            {m.text || '...'}
          </div>
        ))}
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