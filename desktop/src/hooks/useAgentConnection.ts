import { useCallback, useEffect, useRef, useState } from 'react'
import { BackendClient } from '../services/websocket'
import type { ConnectionStatus, ServerMessage } from '../services/websocket'

export function useAgentConnection(onMessage: (message: ServerMessage) => void) {
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const clientRef = useRef<BackendClient | null>(null)

  // Always call the latest onMessage without reconnecting when it changes.
  const onMessageRef = useRef(onMessage)
  useEffect(() => {
    onMessageRef.current = onMessage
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
        onStatus: setStatus,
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
    (text: string) => clientRef.current?.send({ type: 'chat', text }) ?? false,
    [],
  )

  return { status, sendChat }
}