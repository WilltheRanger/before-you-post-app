import { test } from 'node:test'
import assert from 'node:assert/strict'
import { range, RESULTS, rowsOf, slips } from '../src/lib/results.ts'

const group = { name: 'Made up', photos: 20, original: 18, blurred: 11, fixed: 3, passed: 15, passedButPlaced: 1 }

test('the counts on the page add up, or there are none yet', () => {
  for (const g of RESULTS?.groups ?? []) assert.deepEqual(slips(g), [], g.name)
  if (RESULTS) assert.ok(RESULTS.groups.length > 0)
})

test('a slip in the counts is noticed', () => {
  assert.deepEqual(slips(group), [])
  assert.deepEqual(slips({ ...group, blurred: 21 }), ['blurred'])
  assert.deepEqual(slips({ ...group, fixed: 2.5 }), ['fixed'])
  assert.deepEqual(slips({ ...group, passedButPlaced: 4 }), ['passedButPlaced'])
})

test('the range beside a count is the one in the report', () => {
  // what wilson() in pilot/eval/metrics.py gives for the same counts
  assert.equal(range(0, 26), '0 to 13%')
  assert.equal(range(3, 20), '5 to 36%')
  assert.equal(range(11, 20), '34 to 74%')
  assert.equal(range(20, 20), '84 to 100%')
})

test('a group has one row for each kind of photo, in the order of the test', () => {
  assert.deepEqual(rowsOf(group), [
    { name: 'As it was', placed: 18 },
    { name: 'Blurred', placed: 11 },
    { name: 'Fixed', placed: 3 },
  ])
})
