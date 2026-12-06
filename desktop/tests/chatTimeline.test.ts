import test from 'node:test'
import assert from 'node:assert/strict'
import { appendTimelineEvent } from '../src/lib/chatTimeline.ts'

test('text segments restart after tool items', () => {
  let timeline: Parameters<typeof appendTimelineEvent>[0] = []
  timeline = appendTimelineEvent(timeline, { type: 'user', id: 1, text: 'open it' })
  timeline = appendTimelineEvent(timeline, { type: 'text-chunk', id: 2, requestId: 'r1', text: 'Checking.' })
  timeline = appendTimelineEvent(timeline, { type: 'tool', id: 3, text: 'Opening...', status: 'SUCCEEDED' })
  timeline = appendTimelineEvent(timeline, { type: 'text-chunk', id: 4, requestId: 'r1', text: 'Done.' })
  assert.equal(timeline.length, 4)
  assert.equal(timeline[3].type, 'text-chunk')
})
