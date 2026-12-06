import { useCallback, useEffect, useRef, useState } from 'react'
import { useAgentConnection } from './useAgentConnection'
import type { ConnectionStatus, ServerMessage } from '../services/websocket'
import { appendTimelineEvent, discardTextSegment } from '../lib/chatTimeline'
import type { TimelineEvent } from '../lib/chatTimeline'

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
type ActiveRequest = { requestId: string }

export function useChat() {
  const [timeline, setTimeline] = useState<TimelineEvent[]>([])
  const [busy, setBusy] = useState(false)
  const [stopping, setStopping] = useState(false)
  const [approval, setApproval] = useState<ApprovalRequest | null>(null)
  const [agentState, setAgentState] = useState<AgentState>('IDLE')
  const nextId = useRef(1)
  const nextRequestId = useRef(1)
  const active = useRef<ActiveRequest | null>(null)
  const approvalClicked = useRef(false)
  const stoppingTimer = useRef<number | undefined>(undefined)

  const append = useCallback((event: TimelineEvent) => {
    setTimeline((items) => appendTimelineEvent(items, event))
  }, [])

  const finish = useCallback(() => {
    active.current = null
    setBusy(false)
    setStopping(false)
    setApproval(null)
  }, [])

  const handleServerMessage = useCallback(
    (m: ServerMessage) => {
      const current = active.current
      if (m.type === 'chat_chunk') {
        if (!current || m.id !== current.requestId) return
        append({ type: 'text-chunk', id: nextId.current++, requestId: m.id, segmentId: m.segment_id, text: m.text })
      } else if (m.type === 'text_discard') {
        if (current && m.id === current.requestId) {
          setTimeline((items) => discardTextSegment(items, m.segment_id))
        }
      } else if (m.type === 'chat_done') {
        if (current && m.id === current.requestId) finish()
      } else if (m.type === 'chat_cancelled') {
        if (current && m.id === current.requestId) finish()
      } else if (m.type === 'error') {
        if (current && (m.id == null || m.id === current.requestId)) finish()
        append({ type: 'system', id: nextId.current++, text: m.message })
      } else if (m.type === 'agent_state') {
        setAgentState(m.state)
      } else if (m.type === 'tool_started') {
        append({ type: 'tool', id: nextId.current++, callId: m.call_id, text: `${m.summary}...` })
      } else if (m.type === 'tool_finished') {
        append({ type: 'tool', id: nextId.current++, callId: m.call_id, text: m.summary, status: m.status })
      } else if (m.type === 'approval_request') {
        approvalClicked.current = false
        const request: ApprovalRequest = {
          callId: m.call_id,
          tool: m.tool,
          description: m.description,
          expiresAt: Date.now() + m.expires_in_s * 1000,
        }
        setApproval(request)
        append({
          type: 'approval',
          id: nextId.current++,
          callId: request.callId,
          tool: request.tool,
          description: request.description,
          expiresAt: request.expiresAt,
        })
      }
    },
    [append, finish],
  )

  const handleStatus = useCallback(
    (s: ConnectionStatus) => {
      if (s !== 'connected' && active.current) {
        finish()
        append({ type: 'system', id: nextId.current++, text: 'Connection lost before the reply finished.' })
      }
      if (s !== 'connected') setApproval(null)
    },
    [append, finish],
  )

  const { status, sendChat, sendCancel, sendApproval } = useAgentConnection(handleServerMessage, handleStatus)

  useEffect(() => () => window.clearTimeout(stoppingTimer.current), [])

  const send = useCallback(
    (text: string) => {
      const trimmed = text.trim()
      if (!trimmed) return
      if (busy || stopping) {
        append({ type: 'system', id: nextId.current++, text: 'Previous response is stopping. Please send again after it finishes.' })
        return
      }
      append({ type: 'user', id: nextId.current++, text: trimmed })
      const requestId = String(nextRequestId.current++)
      if (!sendChat(requestId, trimmed)) {
        append({ type: 'system', id: nextId.current++, text: 'Not connected to the backend, so that message was not delivered.' })
        return
      }
      active.current = { requestId }
      setBusy(true)
    },
    [append, busy, stopping, sendChat],
  )

  const stop = useCallback(() => {
    if (!active.current) return
    setStopping(true)
    setBusy(false)
    sendCancel()
    window.clearTimeout(stoppingTimer.current)
    stoppingTimer.current = window.setTimeout(() => {
      finish()
      append({ type: 'system', id: nextId.current++, text: 'Stop acknowledged locally after the backend did not respond.' })
    }, 2000)
  }, [sendCancel, finish, append])

  const respondApproval = useCallback((approved: boolean) => {
    if (!approval || approvalClicked.current) return
    approvalClicked.current = true
    sendApproval(approval.callId, approved)
    setApproval(null)
  }, [approval, sendApproval])

  const messages: ChatMessage[] = timeline.map((item) => {
    if (item.type === 'text-chunk') {
      return { id: item.id, role: 'pet', text: item.text }
    }
    if (item.type === 'tool') {
      return { id: item.id, role: 'tool', text: item.text, toolStatus: item.status }
    }
    if (item.type === 'user') {
      return { id: item.id, role: 'user', text: item.text }
    }
    if (item.type === 'system') {
      return { id: item.id, role: 'system', text: item.text }
    }
    return { id: item.id, role: 'system', text: `Approval: ${item.description}` }
  })

  return { messages, timeline, send, stop, busy: busy || stopping, stopping, status, agentState, approval, respondApproval }
}
