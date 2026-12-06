export type TimelineEvent =
  | { type: 'user'; id: number; text: string }
  | { type: 'text-chunk'; id: number; requestId: string; segmentId: string; text: string }
  | { type: 'tool'; id: number; callId?: string; text: string; status?: 'SUCCEEDED' | 'NOT_VERIFIED' | 'FAILED' | 'DENIED' | 'INVALID' }
  | { type: 'system'; id: number; text: string }
  | { type: 'approval'; id: number; callId: string; tool: string; description: string; expiresAt: number }

export function appendTimelineEvent(
  timeline: TimelineEvent[],
  event: TimelineEvent,
): TimelineEvent[] {
  if (event.type === 'text-chunk') {
    const last = timeline[timeline.length - 1]
    if (last?.type === 'text-chunk' && last.segmentId === event.segmentId) {
      return [...timeline.slice(0, -1), { ...last, text: last.text + event.text }]
    }
    return [...timeline, event]
  }
  if (event.type === 'tool' && event.callId) {
    const index = timeline.findIndex((item) => item.type === 'tool' && item.callId === event.callId)
    if (index >= 0) {
      return timeline.map((item, itemIndex) => itemIndex === index ? event : item)
    }
  }
  return [...timeline, event]
}

export function discardTextSegment(timeline: TimelineEvent[], segmentId: string): TimelineEvent[] {
  return timeline.filter((item) => item.type !== 'text-chunk' || item.segmentId !== segmentId)
}
