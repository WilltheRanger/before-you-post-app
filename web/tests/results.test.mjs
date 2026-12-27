import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ONLY_WORDS, range, RESULTS, rowsOf, slips } from '../src/lib/results.ts'
import { components } from './render.mjs'

const group = { name: 'made up', from: 'Nowhere', photos: 20, original: 18, blurred: 11, fixed: 3, passed: 15, passedButPlaced: 1 }

test('the counts on the page add up and are the ones in the report', () => {
  const report = readFileSync(new URL('../../docs/thursday.md', import.meta.url), 'utf8').split(/\r?\n/)
  RESULTS.groups.forEach((g, i) => {
    assert.deepEqual(slips(g), [], g.name)
    const name = ['Commons', 'DoxBench'][i]
    const counts = rowsOf(g).map((r) => `${r.placed} (${range(r.placed, g.photos)})`)
    assert.ok(report.includes(`| ${name}, ${g.photos} photos, within 3 miles | ${counts.join(' | ')} |`), g.name)
    assert.ok(report.some((line) => line.startsWith(`| ${name} | ${g.passedButPlaced} of ${g.passed}`)), g.name)
  })
})

test('what the AI said a day later is what the report says', () => {
  const report = readFileSync(new URL('../../docs/thursday.md', import.meta.url), 'utf8')
  const [g, other] = RESULTS.groups
  assert.equal(ONLY_WORDS.photos, g.photos)
  const counts = [...rowsOf(g.again).map((r) => r.placed), ONLY_WORDS.placed].map((k) => `${k} (${range(k, g.photos)})`)
  assert.ok(report.includes(`| Within 3 miles, asked again | ${counts.join(' | ')} |`))
  assert.equal(other.again, undefined) // the other photos were shown to it only once
})

test('the count above the row of photos is the one in the report', () => {
  const [page, report] = ['../src/pages/Landing.tsx', '../../docs/thursday.md'].map((f) => readFileSync(new URL(f, import.meta.url), 'utf8'))
  const [, placed, all] = page.match(/put (\d+) of (\d+) new phone photos within 3 miles/)
  assert.ok(report.includes(`| Wikimedia Commons | ${all} | ${placed} (${range(+placed, +all)}) |`))
})

test('from the first drawing on, each block has one dot for a photo, filled where the AI still found the place', async (t) => {
  const app = await components(t)
  const { Results } = await app.load('components/site/results.tsx')
  const page = app.html(Results)
  assert.ok(!page.includes('data-lit=')) // what lights every dot for a moment comes later, and only on a screen with motion
  const blocks = page.split('<dt').slice(1).map((block) => ['found', 'change'].map((c) => block.split(` border-${c}`).length - 1))
  assert.deepEqual(blocks, RESULTS.groups.flatMap((g) => rowsOf(g).map((r) => [r.placed, g.photos - r.placed])))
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
    { name: 'As taken', placed: 18 },
    { name: 'Blur boxes', placed: 11 },
    { name: 'Our fix', placed: 3 },
  ])
})
