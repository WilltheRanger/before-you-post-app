import assert from 'node:assert/strict'
import { readFile, readdir } from 'node:fs/promises'
import test from 'node:test'

const folder = new URL('../src/assets/recordings/', import.meta.url)
const names = (await readdir(folder)).filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5))
const recordings = await Promise.all(
  names.map(async (name) => ({ name, photo: `${name}.webp`, ...JSON.parse(await readFile(new URL(`${name}.json`, folder), 'utf8')) })),
)
// a sample as it is before it plays, with answers somebody prepared
const prepared = { recording: {}, photo: { original: 'before', fixed: 'prepared' }, clues: [{ n: 1, fix: 'Prepared' }], before: 'block' }

test('a recorded sample ends on a pass that adds up, with what the server changed', async () => {
  const { played } = await import('../src/lib/recording.ts')
  assert.ok(recordings.length)
  for (const recording of recordings) {
    const { sample, outcome } = played(prepared, recording)
    const result = recording.lines.at(-1)
    assert.equal(outcome, 'result', recording.name)
    assert.equal(sample.after, 'far')
    assert.equal(sample.before, result.before.band)
    assert.deepEqual(sample.photo, { original: 'before', fixed: recording.photo })
    // the server's own clues, and none of the prepared ones
    assert.equal(sample.clues.length, result.fixes.length + result.not_fixed.length)
    assert.ok(sample.clues.every((c) => c.rect && c.fix !== 'Prepared'))
    // the house is made up, so no street is near it, or isn't
    assert.deepEqual([...new Set(sample.clues.filter((c) => c.type === 'Street sign').map((c) => c.fix))], ['Another street name'])
  }
})

test('a recording that did not pass is never played as a pass', async () => {
  const { played } = await import('../src/lib/recording.ts')
  const [recording] = recordings
  const ending = (after) => {
    const lines = structuredClone(recording.lines)
    Object.assign(lines.at(-1).after, after)
    return played(prepared, { ...recording, lines }).outcome
  }
  assert.equal(ending({ passed: false, band: 'town', reasons: ['readable_location_text'] }), 'miss')
  assert.equal(ending({ clues: [{ kind: 'street_sign', box: [0, 0, 0.1, 0.1], confirmed: null, warning_only: false }] }), 'unknown')
  assert.equal(ending({ band: 'unknown' }), 'unknown')
})

test('it plays in the order the server answered, and marks each clue once it has changed', async () => {
  const { play } = await import('../src/lib/recording.ts')
  const { track } = await import('../src/lib/api.ts')
  for (const recording of recordings) {
    const seen = []
    let clues = []
    const waits = []
    const wait = async (ms) => void waits.push(ms)
    assert.equal(
      await play(recording, (p) => (seen.push(p), (clues = track(clues, p))), new AbortController().signal, wait),
      true,
    )
    assert.deepEqual(seen, recording.lines.slice(0, -1))
    const found = seen[0].clues.length
    assert.ok(found && clues.length >= found)
    assert.ok(clues.filter((c) => c.changed).length >= recording.lines.at(-1).fixes.length)
    assert.ok(waits.every((ms) => ms > 0) && waits.reduce((a, b) => a + b) < 15_000, 'nobody waits long for a sample')
  }
})

test('leaving the sample stops the recording', async () => {
  const { play } = await import('../src/lib/recording.ts')
  const ctrl = new AbortController()
  const seen = []
  const done = await play(recordings[0], (p) => (seen.push(p), ctrl.abort()), ctrl.signal, async () => {})
  assert.deepEqual([done, seen.length], [false, 1])
})

test('a recording holds what the app reads and nothing else: no words of the AI, no place, no photo', () => {
  const may = {
    found: ['type', 'clues'],
    fixed: ['type', 'kind', 'box'],
    checking: ['type'],
    result: ['type', 'fixes', 'not_fixed', 'before', 'after'],
  }
  const after = ['band', 'passed', 'reasons', 'clues', 'checklist_hits', 'hidden_data', 'near_chance', 'tested_against']
  for (const { on, lines } of recordings) {
    assert.match(on, /^[A-Z][a-z]{2} \d{1,2}$/)
    for (const line of lines) assert.deepEqual(Object.keys(line).filter((k) => !may[line.type].includes(k)), [], line.type)
    const result = lines.at(-1)
    assert.equal(result.type, 'result')
    assert.deepEqual(Object.keys(result.after).filter((k) => !after.includes(k)), [])
    for (const c of [...lines[0].clues, ...result.after.clues, ...result.fixes, ...result.not_fixed])
      assert.deepEqual(Object.keys(c).filter((k) => !['kind', 'box', 'action', 'reason', 'confirmed', 'warning_only'].includes(k)), [])
  }
})
