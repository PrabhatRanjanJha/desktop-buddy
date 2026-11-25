import { useCallback, useRef, useState } from 'react'
import { useAgentConnection } from './useAgentConnection'
import type { ConnectionStatus, ServerMessage } from '../services/websocket'

export type ChatMessage = {
  id: number
  role: 'user' | 'pet' | 'system'
  text: string
}

type ActiveRequest = { requestId: string; petMessageId: number }

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 0,
      role: 'system',
      text: 'Replies come from a local model running on your PC. The first one can be slow.',
    },
  ])
  const [busy, setBusy] = useState(false)
  const nextMessageId = useRef(1)
  const nextRequestId = useRef(1)
  const active = useRef<ActiveRequest | null>(null)

  const add = useCallback((role: ChatMessage['role'], text: string) => {
    const id = nextMessageId.current++ // outside the updater, which React may run twice
    setMessages((m) => [...m, { id, role, text }])
    return id
  }, [])

  // Ends the current request. Removes the pet bubble if it never got any text.
  const finish = useCallback(() => {
    const current = active.current
    active.current = null
    setBusy(false)
    if (current) {
      setMessages((m) => m.filter((x) => x.id !== current.petMessageId || x.text !== ''))
    }
  }, [])

  const handleServerMessage = useCallback(
    (m: ServerMessage) => {
      const current = active.current
      if (m.type === 'chat_chunk') {
        if (!current || m.id !== current.requestId) return // stale chunk, e.g. after Stop
        setMessages((list) =>
          list.map((x) => (x.id === current.petMessageId ? { ...x, text: x.text + m.text } : x)),
        )
      } else if (m.type === 'chat_done') {
        if (current && m.id === current.requestId) finish()
      } else if (m.type === 'error') {
        if (current && (m.id == null || m.id === current.requestId)) finish()
        add('system', m.message)
      }
    },
    [add, finish],
  )

  const handleStatus = useCallback(
    (s: ConnectionStatus) => {
      if (s !== 'connected' && active.current) {
        finish()
        add('system', 'Connection lost before the reply finished.')
      }
    },
    [add, finish],
  )

  const { status, sendChat, sendCancel } = useAgentConnection(handleServerMessage, handleStatus)

  const send = useCallback(
    (text: string) => {
      const trimmed = text.trim()
      if (!trimmed || active.current) return

      add('user', trimmed)
      const requestId = String(nextRequestId.current++)
      if (!sendChat(requestId, trimmed)) {
        add('system', 'Not connected to the backend, so that message was not delivered.')
        return
      }
      const petMessageId = add('pet', '') // empty bubble shows "..." until text arrives
      active.current = { requestId, petMessageId }
      setBusy(true)
    },
    [add, sendChat],
  )

  const stop = useCallback(() => {
    if (!active.current) return
    sendCancel()
    finish() // partial text stays on screen
  }, [sendCancel, finish])

  return { messages, send, stop, busy, status }
}