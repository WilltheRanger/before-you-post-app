import test from 'node:test'
import assert from 'node:assert/strict'

const { listed } = await import('../src/lib/listed.ts')
const { track } = await import('../src/lib/api.ts')
const { missLead, viewLeft } = await import('../src/lib/outcome.ts')

const box = (x, y, w, h) => ({ x, y, w, h })
const clue = (n, type, rect, fix = '') => ({ n, type, group: '', rect, fix })
const says = (clues) => clues.map((c) => `${c.n} ${c.type}`)

test('a sign in front of the trees keeps its own number and close-up, whichever comes first', () => {
  const [trees, sign] = [box(0, 10, 40, 60), box(12, 30, 10, 6)] // the sign stands in the middle of the trees
  const found = [clue(1, 'Trees or plants', trees), clue(2, 'Street sign', sign)]
  const [a, b] = [clue(1, 'Street sign', box(11, 29, 12, 8), 'A street not near you'), clue(2, 'Trees or plants', trees, 'Kept')]
  for (const answer of [[a, b], [b, a]]) {
    const by = Object.fromEntries(listed(answer, found).map((c) => [c.type, c]))
    assert.deepEqual([by['Trees or plants'].n, by['Trees or plants'].rect], [1, trees])
    assert.deepEqual([by['Street sign'].n, by['Street sign'].rect], [2, sign]) // as it was drawn during the wait
  }
})

test('a clue with another name in the answer is known by its box, and never takes a much larger one', () => {
  const found = [clue(1, 'Trees or plants', box(0, 10, 40, 60)), clue(2, 'Yard sign', box(12, 30, 10, 6))]
  const [c] = listed([clue(1, 'Street sign', box(12, 30, 10, 7), 'Cleared')], found)
  assert.deepEqual(c.rect, found[1].rect)
  const alone = listed([clue(1, 'Street sign', box(12, 30, 10, 7), 'Cleared')], found.slice(0, 1))
  assert.deepEqual(alone[0].rect, box(12, 30, 10, 7))
})

test('one edit over several clues shows them all', () => {
  const found = [clue(1, 'Street sign', box(10, 10, 10, 5)), clue(2, 'Street sign', box(10, 16, 10, 5))]
  const edit = box(9, 9, 12, 13)
  assert.deepEqual(listed([clue(1, 'Street sign', edit, 'Cleared')], found).map((c) => [c.n, c.rect]), [[1, edit]])
})

test('the numbers have no gaps, and what the wait never showed comes last', () => {
  const at = (i) => box(i * 20, 0, 10, 10)
  const found = ['House number', 'Street sign', 'Skyline'].map((type, i) => clue(i + 1, type, at(i)))
  const answer = [clue(1, 'Landmark', at(4), 'Cleared'), clue(2, 'Skyline', at(2), 'Cleared'), clue(3, 'House number', at(0), 'Cleared')]
  answer.push({ n: 4, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' })
  assert.deepEqual(says(listed(answer, found)), ['3 Landmark', '2 Skyline', '1 House number', '4 Location in the file'])
  assert.deepEqual(says(listed([])), [])
})

test('the parts of the view that stay are one row, during the wait and in the answer', () => {
  const [palms, hill, house, sign] = [[0.1, 0.2, 0.3, 0.6], [0.3, 0.3, 0.9, 0.7], [0.7, 0.5, 0.8, 0.6], [0.5, 0.4, 0.6, 0.5]]
  const stays = (kind, box) => ({ kind, box, stays: true })
  const wait = track([], { type: 'found', clues: [stays('vegetation', palms), { kind: 'street_sign', box: sign }, stays('skyline', hill), stays('house', house)] })
  const now = listed(wait)
  assert.deepEqual(says(now).sort(), ['1 View', '2 Street sign'])
  const view = now.find((c) => c.type === 'View')
  assert.equal(view.fix, 'Kept')
  assert.ok(Math.abs(view.rect.w - 60) < 1e-6) // the hill, its largest part

  // the sign in front of the hill is swapped, and the hill isn't ticked off with it
  const after = track(wait, { type: 'fixed', kind: 'street_sign', box: [0.45, 0.35, 0.75, 0.65] })
  assert.deepEqual(after.filter((c) => c.changed).map((c) => c.type), ['Street sign'])

  // the answer lists what stayed last, and a server that doesn't say so during the wait gives the same list in the end
  const kept = [palms, hill, house].map((b, i) => clue(i + 2, ['Trees or plants', 'Skyline', 'House style'][i], box(b[0] * 100, b[1] * 100, (b[2] - b[0]) * 100, (b[3] - b[1]) * 100), 'Kept'))
  const answer = [clue(1, 'Street sign', box(50, 40, 10, 10), 'A street not near you'), ...kept]
  assert.deepEqual(says(listed(answer, now)).sort(), ['1 View', '2 Street sign'])
  assert.deepEqual(says(listed(answer, wait.map((c) => ({ ...c, fix: '' })))).sort(), ['1 Street sign', '2 View']) // the hill was third

  // one part, or several of one kind, keep their name
  assert.deepEqual(says(listed([answer[0], kept[2]])), ['1 Street sign', '2 House style'])
  assert.deepEqual(says(listed([kept[0], { ...kept[1], type: 'Trees or plants' }])), ['1 Trees or plants'])

  // and the headline above the list says the same
  assert.equal(viewLeft(listed(answer, now)), 'The view')
  assert.equal(viewLeft(listed([answer[0], kept[2]])), 'The house')
  const tower = clue(5, 'Power or radio tower', box(80, 0, 5, 30), 'Kept: too big to change quietly')
  assert.match(missLead(listed([...answer, tower], now), 'town', 'strong'), /^We swapped the street sign\. The view and the power or radio tower still show\./)
})
