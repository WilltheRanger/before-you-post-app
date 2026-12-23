import assert from 'node:assert/strict'
import test from 'node:test'
import { rest } from '../src/lib/rest.ts'

const BLOCK = 90 // px, how wide the labels are in the app
const TOWN = 87
const FAR = 65

/** How much the resting divider takes off each label, in px, and whether the original's is hidden. */
function resting(at, width, [left, right]) {
  const place = rest(at, width, [left, right])
  const x = (place.at / 100) * width
  const hidden = place.at < place.hides
  return { ...place, hidden, cut: [hidden ? 0 : Math.max(0, left - x), Math.max(0, x - (width - right))] }
}

test('with nothing in the way the divider rests where it was meant to', () => {
  assert.deepEqual(rest(46, 390, [BLOCK, FAR]), { at: 46, hides: 0 })
  assert.deepEqual(rest(50, 673, [0, 0]), { at: 50, hides: 0 })
})

test('on a narrow photo it rests between the two labels', () => {
  // from a camera, for a story, and a tall one, each in a small phone's window; and a try that wasn't enough
  for (const [width, ...labels] of [[193, BLOCK, FAR], [159, BLOCK, FAR], [181, BLOCK, TOWN]]) {
    const { cut, hides } = resting(46, width, labels)
    assert.deepEqual([cut, hides], [[0, 0], 0], `${width} px`)
  }
})

test('two labels that meet share what is missing, and one that would lose its words makes way for the answer', () => {
  for (const [width, ...labels] of [[153, BLOCK, FAR], [145, BLOCK, FAR], [170, BLOCK, TOWN]]) {
    const { cut, hides } = resting(46, width, labels)
    assert.equal(hides, 0, `${width} px`)
    assert.ok(cut[0] < 8 && cut[1] < 8, `${width} px: ${cut} of the 12 px around the words`)
  }
  for (const [width, ...labels] of [[122, BLOCK, FAR], [159, BLOCK, TOWN]]) {
    const { cut, hidden, hides } = resting(46, width, labels)
    assert.deepEqual([cut, hidden], [[0, 0], true], `${width} px`)
    // dragged far enough to the right, the original shows its label again, whole
    const back = (hides / 100) * width
    assert.ok(back >= labels[0] && back < width, `${width} px: back at ${back}`)
  }
  // without a first answer there is nothing to make way
  assert.equal(resting(46, 119, [0, FAR]).hides, 0)
})

test('it keeps off a number, and off what still shows as long as there is room', () => {
  const number = [[165, 190]]
  assert.equal(rest(46, 390, [BLOCK, FAR], number).at, 49)
  const sign = [[60, 230]]
  assert.equal(rest(46, 390, [BLOCK, FAR], number, sign).at, 59)
  const house = [[110, 390]]
  assert.equal(rest(46, 390, [BLOCK, FAR], number, house).at, 28)
  // a house that leaves no place beside it: the divider goes through the house, and still not through the number
  assert.equal(rest(46, 276, [BLOCK, FAR], [[116, 141]], [[70, 276]]).at, 42)
})

test('both copies show, whatever is in the way', () => {
  const { at } = rest(50, 673, [BLOCK, FAR], [[170, 500]], [[100, 600]])
  assert.ok(at >= 24 && at <= 76)
})
