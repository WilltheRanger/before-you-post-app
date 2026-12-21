import test from 'node:test'
import assert from 'node:assert/strict'
import { protectFixtures } from '../src/worker/fixtures.ts'
import { residual, review } from '../src/worker/recheck.ts'
import { alternateNotice, noticeSize } from '../src/worker/notice.ts'

test('a misread footer can move off the original pixels once, never over other text', () => {
  for (const [width, height] of [
    [704, 216],
    [960, 640],
    [720, 1280],
  ]) {
    const size = noticeSize(width, height)
    const box = [1 - (8 * size) / width, 1 - (1.9 * size) / height, 1 - size / width, 1 - size / height]
    const misread = { kind: 'business_name', text: 'Locatlon withhe', box }
    const move = alternateNotice(width, height, [misread], [])
    assert.ok(move)
    assert.ok(move[0] + size < width * box[0] || move[1] + size * 0.5 < height * box[1])
    assert.ok(move[0] - 8 * size > width * 0.6 && move[1] - size > height * 0.9)
    for (const other of [
      { ...misread, kind: 'street_sign' },
      { ...misread, kind: 'map_or_address_text' },
      { ...misread, kind: 'house_number' },
      { ...misread, text: 'Location 12' },
      { ...misread, text: 'SAMPLE MART' },
      { ...misread, box: [0.2, 0.74, 0.5, 0.9] },
    ])
      assert.equal(alternateNotice(width, height, [other], []), undefined)
    assert.equal(alternateNotice(width, height, [misread, misread], []), undefined)
    assert.equal(alternateNotice(width, height, [misread], [{ box }]), undefined)
    const [x, y] = move
    const earlier = { box: [(x - 6 * size) / width, (y - size) / height, x / width, y / height] }
    assert.equal(alternateNotice(width, height, [misread], [earlier]), undefined)
  }
})

test('zoom may read a round fitting as a digit. Keep the warning without erasing the dial', () => {
  const source = { width: 200, height: 200, data: new Uint8ClampedArray(4 * 200 * 200) }
  const meter = { kind: 'meter', box: [0.2, 0.1, 0.8, 0.98] }
  const digit = { kind: 'house_number', text: '0', box: [0.4, 0.5, 0.6, 0.7] }
  for (let y = 0; y < 200; y++)
    for (let x = 0; x < 200; x++) {
      const r = Math.hypot(x - 101, y - 120)
      const c = r < 10 ? 169 : r < 15 ? 48 : 128
      source.data.set([c, c, c, 255], 4 * (x + 200 * y))
    }
  const guarded = protectFixtures(source, [digit], [meter])
  assert.deepEqual(guarded, [{ ...digit, reviewOnly: true }])
  assert.equal(digit.reviewOnly, undefined)
  const remaining = residual(guarded, [], true, false)
  assert.deepEqual(review([], remaining), [{ kind: digit.kind, box: digit.box, action: 'remaining' }])
  for (const other of [
    { ...digit, text: '10' },
    { ...digit, kind: 'street_sign', text: 'ST' },
    { ...digit, box: [0.75, 0.1, 0.9, 0.22] },
  ])
    assert.deepEqual(protectFixtures(source, [other], [meter]), [other])
  assert.deepEqual(protectFixtures(source, [digit], []), [digit])
  // An ordinary stroke on flat paint lacks a surrounding rim.
  for (let y = 0; y < 200; y++)
    for (let x = 0; x < 200; x++) {
      const c = Math.abs(x - 100) < 4 ? 32 : 151
      source.data.set([c, c, c, 255], 4 * (x + 200 * y))
    }
  assert.deepEqual(protectFixtures(source, [digit], [meter]), [digit])
})
