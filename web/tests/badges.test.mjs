import assert from 'node:assert/strict'
import test from 'node:test'
import { besideClues } from '../src/lib/badges.ts'

const clue = (n, x, y, w, h, b) => ({ n, type: 'Car plate', group: 'Text', fix: '', rect: { x, y, w, h, b } })
const spots = (...clues) => besideClues(clues, 3 / 4).map((c) => c.rect?.b)
const BESIDE = ['above', 'out', 'below', 'before']

test('a large box has its number on the corner', () => {
  assert.deepEqual(spots(clue(1, 20, 20, 50, 50)), ['tl'])
})

test('a small box has its number beside it, never on it', () => {
  assert.deepEqual(spots(clue(1, 40, 40, 6, 3)), ['above'])
})

test('at the edges of the photo the number stays in it', () => {
  assert.deepEqual(spots(clue(1, 40, 0, 6, 3)), ['out'])
  assert.deepEqual(spots(clue(1, 40, 97, 6, 3)), ['above'])
  assert.deepEqual(spots(clue(1, 94, 0, 6, 3)), ['below'])
})

test('the number of a sign keeps off the sign above it', () => {
  const [, lower] = spots(clue(1, 40, 40, 14, 4), clue(2, 40, 45, 14, 4))
  assert.ok(BESIDE.includes(lower) && lower !== 'above')
})

test('two small clues side by side both stay clear, and so do their numbers', () => {
  const both = spots(clue(1, 40, 40, 5, 3), clue(2, 46, 40, 5, 3))
  assert.ok(both.every((s) => BESIDE.includes(s)))
  assert.notDeepEqual(both, ['above', 'above'])
})

test('a place picked by hand stays, and a clue without a box is left alone', () => {
  assert.deepEqual(spots(clue(1, 40, 40, 6, 3, 'l'), { n: 2, type: 'Hidden data', group: 'File', fix: '' }), ['l', undefined])
})
