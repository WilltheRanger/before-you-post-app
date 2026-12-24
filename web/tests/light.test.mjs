import { test } from 'node:test'
import assert from 'node:assert/strict'
import { along, closing, lowest, nearest, round, wantsLight } from '../src/lib/light.ts'

const after = (gap, ms, held) => {
  for (let t = 0; t < ms; t += 16) gap = closing(gap, 16, held)
  return Math.hypot(gap.x, gap.y)
}

test('a light picked up from across the street is in the hand within a third of a second', () => {
  assert.ok(after({ x: 800, y: -300 }, 330, true) < 3)
  assert.ok(after({ x: 800, y: -300 }, 330, false) > 200) // by itself it walks
})

test('the gap closes the same way at any frame rate, and never grows', () => {
  const slow = closing({ x: 100, y: 0 }, 32, true)
  const fast = closing(closing({ x: 100, y: 0 }, 16, true), 16, true)
  assert.ok(Math.abs(slow.x - fast.x) < 1e-9)
  assert.deepEqual(closing({ x: 100, y: 40 }, -3, true), { x: 100, y: 40 }) // a frame can begin before the event that asked for it
})

test('in a hand the light goes along as far as the hand went, and no further', () => {
  assert.equal(along(12, 12), 12)
  assert.equal(along(-97, -2), -2) // the words begin there, so its place is suddenly far higher up
  assert.equal(along(3, 40), 3) // it is held back at an edge
  assert.equal(along(-3, 5), 0)
  assert.equal(along(0, 5), 0)
})

test('a finger on the light pulls it any way, and one that flicks past scrolls the page', () => {
  assert.equal(wantsLight(0, -12, 150, true), true)
  assert.equal(wantsLight(6, 12, 150, true), true)
  assert.equal(wantsLight(0, -12, 40, true), false)
  // on a busy phone the first move heard can come late, and is a long one
  assert.equal(wantsLight(0, -78, 117, true), false)
})

test('beside the light a finger scrolls up and down, and has the light come when it moves sideways', () => {
  assert.equal(wantsLight(0, -12, 400, false), false)
  assert.equal(wantsLight(5, 12, 400, false), false)
  assert.equal(wantsLight(12, 5, 20, false), true)
  // a thumb rolls a little to the side before it goes up, and in a tap
  assert.equal(wantsLight(1, -0.3, 8, false), false)
  assert.equal(wantsLight(6, 0, 60, false), false)
  // zoomed in, sideways is a way to push the page too
  assert.equal(wantsLight(12, 5, 20, false, true), false)
  assert.equal(wantsLight(0, -12, 150, true, true), true)
})

test('the light stops where its edge would touch the words', () => {
  const words = [
    { left: 40, right: 240, top: 500 },
    { left: 40, right: 400, top: 560 },
  ]
  assert.equal(lowest(140, 80, words), 420)
  assert.equal(lowest(300, 100, words), 420) // beside the first line, by its corner
  assert.equal(lowest(340, 80, words), 480) // too far from it: down to the second
  assert.equal(lowest(490, 80, words), Infinity)
})

test('between two clues the light is on the nearer one', () => {
  const clues = [
    { id: 'upper', box: [0, 0, 100, 20] },
    { id: 'lower', box: [40, 36, 80, 60] },
  ]
  assert.deepEqual([nearest({ x: 60, y: 26 }, clues).clue.id, nearest({ x: 60, y: 26 }, clues).away], ['upper', 6])
  assert.deepEqual([nearest({ x: 60, y: 31 }, clues).clue.id, nearest({ x: 60, y: 31 }, clues).away], ['lower', 5])
  assert.equal(nearest({ x: 50, y: 10 }, clues).away, 0)
})

test('beside the words the light first goes up, a step at a time, and then over them', () => {
  const words = [{ left: 300, right: 700, top: 500 }]
  let at = { x: 200, y: 700 }
  for (let i = 0; i < 400; i++) {
    // on its way to 900, 300, and a tenth of the way each time
    const now = { x: at.x + (900 - at.x) * 0.1, y: at.y + (300 - at.y) * 0.1 }
    const next = round(at, now, lowest(now.x, 84, words), 15)
    assert.ok(next.y <= lowest(next.x, 84, words) + 1e-9, `${next.x}, ${next.y} is off the words`)
    assert.ok(at.y - next.y < 45 && next.x >= at.x)
    at = next
  }
  assert.ok(Math.hypot(at.x - 900, at.y - 300) < 0.2)
})
