import test from 'node:test'
import assert from 'node:assert/strict'
import { appendTimelineEvent, discardTextSegment } from '../src/lib/chatTimeline.ts'

test('text segments restart after tool items', () => {
  let timeline: Parameters<typeof appendTimelineEvent>[0] = []
  timeline = appendTimelineEvent(timeline, { type: 'user', id: 1, text: 'open it' })
  timeline = appendTimelineEvent(timeline, { type: 'text-chunk', id: 2, requestId: 'r1', segmentId: 's1', text: 'Checking.' })
  timeline = appendTimelineEvent(timeline, { type: 'tool', id: 3, callId: 'c1', text: 'Opening...', status: undefined })
  timeline = appendTimelineEvent(timeline, { type: 'text-chunk', id: 4, requestId: 'r1', segmentId: 's2', text: 'Done.' })
  assert.equal(timeline.length, 4)
  assert.equal(timeline[3].type, 'text-chunk')
})

test('discard removes only the named streamed segment', () => {
  const timeline = [
    { type: 'text-chunk' as const, id: 1, requestId: 'r1', segmentId: 'discard', text: 'temporary' },
    { type: 'text-chunk' as const, id: 2, requestId: 'r1', segmentId: 'keep', text: 'final' },
  ]
  assert.deepEqual(discardTextSegment(timeline, 'discard'), [timeline[1]])
})

test('tool finish updates the existing activity line', () => {
  const started = { type: 'tool' as const, id: 1, callId: 'c1', text: 'Opening notepad...' }
  const next = appendTimelineEvent([started], {
    type: 'tool', id: 2, callId: 'c1', text: 'Opening notepad', status: 'SUCCEEDED',
  })
  assert.equal(next.length, 1)
  assert.equal(next[0].text, 'Opening notepad')
  assert.equal(next[0].status, 'SUCCEEDED')
})
