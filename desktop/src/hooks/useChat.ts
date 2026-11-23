import { useCallback, useRef, useState } from 'react'
import { useAgentConnection } from './useAgentConnection'
import type { ServerMessage } from '../services/websocket'

export type ChatMessage = {
  id: number
  role: 'user' | 'pet' | 'system'
  text: string
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 0,
      role: 'system',
      text: 'The backend echoes your messages for now. The AI model arrives in the next step.',
    },
  ])
  const nextId = useRef(1)

  const add = useCallback((role: ChatMessage['role'], text: string) => {
    const id = nextId.current++ // outside the updater, which React may run twice
    setMessages((m) => [...m, { id, role, text }])
  }, [])

  const handleServerMessage = useCallback(
    (m: ServerMessage) => {
      if (m.type === 'chat_reply') add('pet', m.text)
      else if (m.type === 'error') add('system', `Backend error: ${m.message}`)
    },
    [add],
  )

  const { status, sendChat } = useAgentConnection(handleServerMessage)

  const send = useCallback(
    (text: string) => {
      const trimmed = text.trim()
      if (!trimmed) return
      add('user', trimmed)
      if (!sendChat(trimmed)) {
        add('system', 'Not connected to the backend, so that message was not delivered.')
      }
    },
    [add, sendChat],
  )

  return { messages, send, status }
}