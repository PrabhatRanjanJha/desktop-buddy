import { useCallback, useEffect, useRef, useState } from 'react'
import { BackendClient } from '../services/websocket'
import type { ConnectionStatus, ServerMessage } from '../services/websocket'

export function useAgentConnection(
  onMessage: (message: ServerMessage) => void,
  onStatus: (status: ConnectionStatus) => void,
) {
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const clientRef = useRef<BackendClient | null>(null)

  // Always call the latest callbacks without reconnecting when they change.
  const onMessageRef = useRef(onMessage)
  const onStatusRef = useRef(onStatus)
  useEffect(() => {
    onMessageRef.current = onMessage
    onStatusRef.current = onStatus
  })

  useEffect(() => {
    let cancelled = false
    let client: BackendClient | null = null

    window.pet?.getBackendInfo().then((info) => {
      if (cancelled) return
      if (!info) {
        setStatus('disconnected')
        return
      }
      client = new BackendClient(info, {
        onStatus: (s) => {
          setStatus(s)
          onStatusRef.current(s)
        },
        onMessage: (m) => onMessageRef.current(m),
      })
      clientRef.current = client
      client.start()
    })

    return () => {
      cancelled = true
      client?.stop()
      clientRef.current = null
    }
  }, [])

  const sendChat = useCallback(
    (id: string, text: string) => clientRef.current?.send({ type: 'chat', id, text }) ?? false,
    [],
  )
  const sendCancel = useCallback(() => clientRef.current?.send({ type: 'cancel' }) ?? false, [])
  const sendApproval = useCallback(
    (callId: string, approved: boolean) =>
      clientRef.current?.send({ type: 'approval_response', call_id: callId, approved }) ?? false,
    [],
  )

  return { status, sendChat, sendCancel, sendApproval }
}