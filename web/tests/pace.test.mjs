import assert from 'node:assert/strict'
import test from 'node:test'
import { paced } from '../src/lib/pace.ts'

const found = { type: 'found', clues: [] }
const fixed = (kind) => ({ type: 'fixed', kind, box: [0, 0, 1, 1] })
const checking = { type: 'checking' }

/* a clock the test turns by hand: each wait ends when `next` is called */
function clock() {
  const waits = []
  return {
    waits,
    wait: (ms) => new Promise((done) => waits.push({ ms, done })),
    async next() {
      waits.at(-1).done()
      await new Promise(setImmediate)
    },
  }
}

test('lines that come all at once are shown one after the other, each for a moment', async () => {
  const seen = []
  const { waits, wait, next } = clock()
  const steps = paced((p) => seen.push(p.type), new AbortController().signal, wait)
  for (const p of [found, fixed('street_sign'), fixed('house_number'), checking]) steps.add(p)
  let ended = false
  steps.end().then(() => (ended = true))
  await new Promise(setImmediate)
  assert.deepEqual(seen, ['found'], 'the rest waits')
  for (const type of ['fixed', 'fixed', 'checking']) {
    await next()
    assert.equal(seen.at(-1), type)
    assert.equal(ended, false, 'the answer waits for the last step')
  }
  await next()
  assert.equal(ended, true)
  assert.equal(seen.length, 4)
  assert.ok(waits.every(({ ms }) => ms > 0) && waits.reduce((sum, { ms }) => sum + ms, 0) < 3000, 'and nobody waits long')
})

test('a line that comes on its own shows at once', async () => {
  const seen = []
  const steps = paced((p) => seen.push(p.type), new AbortController().signal, async () => {})
  steps.add(found)
  await steps.end()
  steps.add(checking)
  await new Promise(setImmediate)
  assert.deepEqual(seen, ['found', 'checking'])
  steps.add({ type: 'something newer' }) // from a newer server: no pause, and nothing breaks
  await steps.end()
})

test('leaving the step drops the lines still to come', async () => {
  const seen = []
  const ctrl = new AbortController()
  const steps = paced((p) => (seen.push(p.type), ctrl.abort()), ctrl.signal, async () => {})
  for (const p of [found, checking]) steps.add(p)
  await steps.end()
  assert.deepEqual(seen, ['found'])
})
