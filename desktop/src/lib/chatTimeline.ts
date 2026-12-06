export type TimelineEvent =
  | { type: 'user'; id: number; text: string }
  | { type: 'text-chunk'; id: number; requestId: string; text: string }
  | { type: 'tool'; id: number; text: string; status?: 'SUCCEEDED' | 'NOT_VERIFIED' | 'FAILED' | 'DENIED' | 'INVALID' }
  | { type: 'system'; id: number; text: string }
  | { type: 'approval'; id: number; callId: string; tool: string; description: string; expiresAt: number }

export function appendTimelineEvent(
  timeline: TimelineEvent[],
  event: TimelineEvent,
): TimelineEvent[] {
  if (event.type === 'text-chunk') {
    const last = timeline[timeline.length - 1]
    if (last?.type === 'text-chunk' && last.requestId === event.requestId) {
      return [...timeline.slice(0, -1), { ...last, text: last.text + event.text }]
    }
    return [...timeline, event]
  }
  return [...timeline, event]
}
