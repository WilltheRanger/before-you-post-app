import test from 'node:test'
import assert from 'node:assert/strict'
import { KIND, verdict } from '../src/lib/verdict.ts'
import { serverKinds } from './server-kinds.mjs'

const box = [0.1, 0.1, 0.24, 0.18]
const clean = {
  band: 'far',
  passed: true,
  reasons: [],
  near_chance: { town: true, street: true },
  clues: [],
  checklist_hits: [],
  hidden_data: [],
  tested_against: 'prescreen',
}
const hit = {
  ...clean,
  band: 'block',
  passed: false,
  reasons: ['readable_location_text'],
  clues: [{ box, kind: 'house_number', confirmed: true, warning_only: false, text: 'DO NOT FORWARD' }],
}
// what the server says about a photo sent without a location: nothing about where it points
const placeless = {
  ...clean,
  band: 'unknown',
  passed: false,
  reasons: ['no_location'],
  near_chance: { town: false, street: false },
}

test('missing scores, GPS, refusals, unexpected boxes and contradictory passes are never green', () => {
  assert.deepEqual(verdict(clean), { state: 'passed', band: 'far' })
  assert.deepEqual(verdict(hit), { state: 'failed', band: 'block' })
  const bad = [
    null,
    {},
    { band: 'unknown' },
    { ...clean, band: 'unknown' },
    { ...clean, passed: 'true' },
    { ...clean, near_chance: { town: true } },
    { ...clean, reasons: ['scorer_error'] },
    { ...clean, reasons: 'scorer_error' },
    { ...clean, hidden_data: [{ kind: 'gps' }] },
    { ...clean, tested_against: 'local' },
    { ...clean, tested_against: ['prescreen'] },
    { ...clean, checklist_hits: [false] },
    { ...clean, clues: [{ ...hit.clues[0], box: [0.2, 0.3, 2, 1] }] },
    { ...clean, clues: [{ ...hit.clues[0], kind: 'invented' }] },
    { ...clean, clues: hit.clues },
    { ...clean, band: 'block' },
  ]
  for (const v of bad) assert.equal(verdict(v).state, 'unknown')
})

test('every clue kind the server can name has a name here, and an unfamiliar one is never a pass', () => {
  assert.deepEqual(Object.keys(KIND).sort(), [...serverKinds].sort())
  const clue = { box, confirmed: null, warning_only: true }
  const state = (reply, kind) => verdict({ ...reply, clues: [{ ...clue, kind }] }).state
  // The server fails a photo on these alone, so a pass that lists one contradicts itself.
  const failing = ['house_number', 'street_sign', 'map_or_address_text', 'instruction_text', 'qr_code', 'boarding_pass']
  for (const kind of serverKinds) {
    assert.equal(state(hit, kind), 'failed')
    assert.equal(state(clean, kind), failing.includes(kind) ? 'unknown' : 'passed', kind)
  }
  assert.equal(state(hit, 'added_later'), 'failed')
  assert.equal(state(clean, 'added_later'), 'unknown')
  assert.equal(state(hit, undefined), 'unknown')
})

test('a photo without a score is fixed when the rest of the check found nothing, and never passes', () => {
  for (const why of ['no_location', 'no_checks_left']) {
    const reply = { ...placeless, reasons: [why] }
    const state = (change) => verdict({ ...reply, ...change }).state
    assert.deepEqual(verdict(reply), { state: 'unscored', band: 'unknown' })
    // a clue is still there; the last one is a name, which nobody looks up for a photo without a score
    for (const reason of ['readable_location_text', 'searchable_spot', 'instruction_text', 'checklist_street_sign', 'name_lookup_unknown'])
      assert.equal(state({ reasons: [why, reason] }), 'failed', reason)
    // part of the check never answered, whatever else it found
    for (const reason of ['clue_finder_error', 'scorer_missing', 'searchable_unanswered', 'business_lookup_unknown'])
      assert.equal(state({ reasons: [why, 'searchable_spot', reason] }), 'unknown', reason)
    // answers that contradict themselves
    assert.equal(state({ passed: true }), 'unknown')
    assert.equal(state({ band: 'far' }), 'unknown')
    assert.equal(state({ clues: hit.clues }), 'unknown')
    assert.equal(state({ hidden_data: [{ kind: 'gps' }] }), 'unknown')
  }
  // it has to come first: anywhere else it is one reason among others
  assert.equal(verdict({ ...placeless, reasons: ['searchable_spot', 'no_location'] }).state, 'unknown')
})
