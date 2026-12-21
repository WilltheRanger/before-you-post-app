import test from 'node:test'
import assert from 'node:assert/strict'

test('tap or drag in any direction selects a bounded area of the edited image', async () => {
  const { selection, canFill } = await import('../src/lib/selection.ts')
  assert.deepEqual(selection([0.3, 0.8], [0.1, 0.6]), [0.1, 0.6, 0.3, 0.8])
  assert.deepEqual(selection([0.1, 0.6], [0.3, 0.8]), [0.1, 0.6, 0.3, 0.8])
  const picked = selection([0.997, 0.99], [0.997, 0.99])
  assert.ok(canFill(picked))
  assert.ok(picked[0] < 0.997 && picked[2] === 1 && picked[3] === 1)
  assert.equal(canFill([0.1, 0.3, 0.8, 0.9]), false)
  assert.equal(canFill([0.1, 0.3, 0.8, 0.301]), false)
  assert.equal(canFill([0.1, 0.3, 1.01, 0.32]), false)
  assert.equal(canFill([NaN, 0.2, 0.31, 0.3]), false)
})

test('keyboard selection moves and resizes without wrapping past the photo edge', async () => {
  const { nudge } = await import('../src/lib/selection.ts')
  const initial = [0.25, 0.25, 0.45, 0.38]
  const wide = nudge(initial, 'ArrowRight', true)
  assert.ok(wide[2] > initial[2] && wide[0] === initial[0])
  let atEdge = initial
  for (let i = 0; i < 100; i++) atEdge = nudge(atEdge, 'ArrowLeft', false)
  assert.equal(atEdge[0], 0)
  assert.ok(Math.abs(atEdge[2] - 0.2) < 1e-5)
  assert.deepEqual(nudge(atEdge, 'End', false), atEdge)
})

test('a new repair retires only covered alerts and stand-ins', async () => {
  const { uncovered } = await import('../src/worker/recheck.ts')
  const items = [
    { kind: 'street_sign', box: [0.1, 0.1, 0.6, 0.2] },
    { kind: 'house_number', box: [0.26, 0.11, 0.29, 0.16] },
    { kind: 'business_name', box: [0.68, 0.2, 0.9, 0.3] },
  ]
  assert.deepEqual(uncovered(items, [{ box: [0.23, 0.1, 0.32, 0.19] }]), [items[0], items[2]])
  assert.deepEqual(uncovered(items, [{ box: [0.07, 0.08, 0.64, 0.21] }]), [items[2]])
  assert.deepEqual(uncovered(items, []), items)
})
