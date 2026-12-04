import { useCallback, useRef, useState } from 'react'
import { useAgentConnection } from './useAgentConnection'
import type { ConnectionStatus, ServerMessage } from '../services/websocket'

export type ChatMessage = {
  id: number
  role: 'user' | 'pet' | 'system' | 'tool'
  text: string
  toolStatus?: 'SUCCEEDED' | 'NOT_VERIFIED' | 'FAILED' | 'DENIED' | 'INVALID'
}

export type ApprovalRequest = {
  callId: string
  tool: string
  description: string
  expiresAt: number
}

export type AgentState = 'IDLE' | 'THINKING' | 'EXECUTING' | 'WAITING_APPROVAL' | 'ERROR'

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
  const [approval, setApproval] = useState<ApprovalRequest | null>(null)
  const [agentState, setAgentState] = useState<AgentState>('IDLE')
  const approvalClicked = useRef(false)

  const add = useCallback((role: ChatMessage['role'], text: string, toolStatus?: ChatMessage['toolStatus']) => {
    const id = nextMessageId.current++ // outside the updater, which React may run twice
    setMessages((m) => [...m, { id, role, text, toolStatus }])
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
      } else if (m.type === 'agent_state') {
        setAgentState(m.state)
      } else if (m.type === 'tool_started') {
        add('tool', `${m.summary}...`)
      } else if (m.type === 'tool_finished') {
        add('tool', m.summary, m.status)
      } else if (m.type === 'approval_request') {
        approvalClicked.current = false
        setApproval({
          callId: m.call_id,
          tool: m.tool,
          description: m.description,
          expiresAt: Date.now() + m.expires_in_s * 1000,
        })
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
      if (s !== 'connected') setApproval(null)
    },
    [add, finish],
  )

  const { status, sendChat, sendCancel, sendApproval } = useAgentConnection(handleServerMessage, handleStatus)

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
    sendCancel()
    setApproval(null)
    if (active.current) finish() // partial text stays on screen
  }, [sendCancel, finish])

  const respondApproval = useCallback((approved: boolean) => {
    if (!approval || approvalClicked.current) return
    approvalClicked.current = true
    sendApproval(approval.callId, approved)
    setApproval(null)
  }, [approval, sendApproval])

  return { messages, send, stop, busy, status, agentState, approval, respondApproval }
}