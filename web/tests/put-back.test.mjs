import assert from 'node:assert/strict'
import test from 'node:test'
import { cellsToPutBack } from '../src/lib/put-back.ts'
import { copyOf, fixed, mayKeep, withYours, yours, yoursLead, yoursTitle } from '../src/lib/outcome.ts'
import { components, heard } from './render.mjs'

globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {}, removeEventListener() {} })

const SIDE = 100 // px, and so a cell is one pixel and a percent
/** A grey photo, and its fixed copy with each of `parts` painted over. */
function photos(...parts) {
  const grey = () => ({ data: new Uint8ClampedArray(SIDE * SIDE * 4).fill(100), width: SIDE, height: SIDE })
  const [original, copy] = [grey(), grey()]
  for (const { x, y, w, h } of parts)
    for (let r = y; r < y + h; r++) for (let c = x; c < x + w; c++) copy.data.fill(200, (r * SIDE + c) * 4, (r * SIDE + c) * 4 + 3)
  return [original, copy]
}
const back = (painted, boxes, which) => {
  const { cells, cols } = cellsToPutBack(...photos(...painted), boxes, which)
  return (x, y) => cells[y * cols + x] === 1
}

test('a clue goes back with what was painted past its box, and nothing else does', () => {
  const [sign, plate] = [{ x: 20, y: 20, w: 20, h: 10 }, { x: 70, y: 70, w: 10, h: 5 }]
  const is = back([{ x: 15, y: 15, w: 30, h: 20 }, plate], [sign, plate], [true, false])
  assert.ok(is(30, 25) && is(16, 16) && is(44, 34)) // in the box, and in what spilled over
  assert.ok(!is(75, 72) && !is(55, 50) && !is(10, 10)) // another clue, and where nothing changed
})

test('of two clues that touch, the other one keeps its fix', () => {
  const [left, right] = [{ x: 10, y: 40, w: 30, h: 20 }, { x: 40, y: 40, w: 30, h: 20 }]
  const is = back([{ x: 8, y: 38, w: 64, h: 24 }], [left, right], [true, false])
  assert.ok(is(12, 50) && is(9, 50))
  for (const x of [42, 55, 69, 71]) assert.ok(!is(x, 50), `${x}`)
})

test('a number on a house: each can go back without the other', () => {
  const [house, number] = [{ x: 10, y: 10, w: 80, h: 80 }, { x: 45, y: 45, w: 10, h: 6 }]
  const alone = back([house], [house, number], [false, true])
  assert.ok(alone(50, 48) && !alone(20, 20))
  const around = back([house], [house, number], [true, false])
  assert.ok(!around(50, 48) && around(20, 20))
})

const clue = (key, type, group, fix = 'A stand-in') => ({ n: key, key, type, group, fix, rect: { x: 10, y: 10, w: 20, h: 10 } })
const sign = clue(1, 'Street sign', 'Text')
const plate = clue(2, 'Licence plate', 'Plates and codes')
const plants = clue(3, 'Trees or plants', 'Scene')
const file = { n: 4, key: 4, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' }
const hills = clue(5, 'Skyline', 'Landmarks', 'Kept')

test('only what was changed in the picture can be put back, never the location in the file', () => {
  assert.deepEqual([sign, plate, plants, file, hills].map(mayKeep), [true, true, true, false, false])
  const [mine] = withYours([{ ...sign, still: true }], [1])
  assert.ok(yours(mine) && mayKeep(mine) && !mine.still) // and its fix can come back
})

test('the words say what was kept, what that can tell, and that nobody checked it', () => {
  const kept = (...keys) => withYours([sign, plate, plants, file], keys)
  assert.equal(yoursTitle(kept(1)), 'You kept the street sign')
  assert.equal(yoursTitle(kept(1, 2)), 'You kept the street sign and the licence plate')
  assert.equal(yoursTitle(kept(1, 2, 3)), 'You kept 3 clues')
  assert.match(yoursLead(kept(3, 1)), /^A street sign can show exactly where this was taken\./) // the worst comes first
  assert.match(yoursLead(kept(2, 3)), /^Anyone who sees a plate/)
  for (const keys of [[1], [2], [3], [1, 2, 3]]) {
    const words = yoursLead(kept(...keys))
    assert.match(words, /We haven’t checked this version\.$/)
    assert.doesNotMatch(words, /\bsafe\b/i)
  }
})

test('with every clue put back, nobody calls the copy fixed', () => {
  const clues = withYours([sign, plate], [1, 2])
  assert.equal(fixed(clues), false)
  assert.equal(copyOf('result', new Blob(['x']), clues, 'normal').name, 'photo-copy.jpg')
})

test('a copy with a clue put back shows no answer of ours, on the photo or read out', async (t) => {
  const { load, html } = await components(t)
  const { Stage, Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const { spoken } = await load('lib/spoken.ts')
  const porch = getSample('porch')
  const clues = porch.clues.map((c) => ({ ...c, key: c.n }))
  for (const step of ['result', 'unscored', 'miss']) {
    const own = { scored: true, clues: [], shares: false, accounts: true }
    const at = (list, after) => staticCtx({ sample: { ...porch, before: 'town', after, clues: list }, step, own, keep() {} })
    const before = at(clues, 'far')
    assert.match(html(Panel, { ctx: before }), /Keep original/, step)
    const ctx = at(withYours(clues, [1]), undefined)
    assert.match(heard(html(Stage, { ctx })), /Not checked/, step)
    assert.doesNotMatch(heard(html(Stage, { ctx })), /Far off/, step)
    const panel = html(Panel, { ctx })
    assert.match(panel, /You kept the house number/, step)
    assert.match(panel, /Use the fix/, step)
    assert.doesNotMatch(panel, /couldn’t place it|Save to your account/, step)
    assert.match(spoken(ctx), /We haven’t checked this version\.$/, step)
  }
})
