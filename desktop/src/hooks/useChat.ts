import { useCallback, useRef, useState } from 'react'

export type ChatMessage = {
  id: number
  role: 'user' | 'system'
  text: string
}

export function useChat() {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 0,
      role: 'system',
      text: 'Chat is local-only for now. The AI backend arrives in a later milestone.',
    },
  ])
  const nextId = useRef(1)

  const send = useCallback((text: string) => {
    const trimmed = text.trim()
    if (!trimmed) return

    const userId = nextId.current++
    const replyId = nextId.current++
    setMessages((m) => [...m, { id: userId, role: 'user', text: trimmed }])

    window.setTimeout(() => {
      setMessages((m) => [
        ...m,
        { id: replyId, role: 'system', text: 'No AI is connected yet, so nothing can answer.' },
      ])
    }, 400)
  }, [])

  return { messages, send }
}