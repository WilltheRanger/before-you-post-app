import assert from 'node:assert/strict'
import test from 'node:test'
import { grip } from '../src/lib/light.ts'
import { components } from './render.mjs'

/** What the light does as the pointers go about. Each step: what happens, whether that is off the street, where, and which pointer. */
const play = (pointerType, steps) => {
  const light = grip()
  return steps.map(([what, off = false, clientX = 0, clientY = 0, pointerId = 1]) =>
    light({ type: `pointer${what}`, pointerType, pointerId, isPrimary: pointerId === 1, clientX, clientY }, () => off),
  )
}

test('the light lets go of a mouse that goes onto the words, and lets it be until it is back on the street', () => {
  const went = play('mouse', [['move'], ['move', true], ['move', true], ['down', true], ['up', true], ['move', true], ['move']])
  // "Show me" is pressed in between: the moves after it must not call the light back
  assert.deepEqual(went, ['follow', 'rest', undefined, undefined, undefined, undefined, 'follow'])
})

test('the light lets go of a mouse that leaves the street, but only of one that had it', () => {
  assert.deepEqual(play('mouse', [['move'], ['leave'], ['move']]), ['follow', 'rest', 'follow'])
  assert.deepEqual(play('mouse', [['move', true], ['leave']]), [undefined, undefined])
  // the browser takes the mouse over, to drag something: where it says it is then means nothing
  assert.deepEqual(play('mouse', [['move'], ['cancel']]), ['follow', 'rest'])
})

test('a finger takes the light sideways or with a tap, and it stays where it was left', () => {
  const at = (x, y) => [false, x, y]
  const drag = [['down', ...at(10, 10)], ['move', ...at(40, 14)], ['move', ...at(44, 90)], ['up', ...at(44, 90)], ['leave', ...at(44, 90)]]
  assert.deepEqual(play('touch', drag), [undefined, 'follow', 'follow', undefined, undefined])
  assert.deepEqual(play('touch', [['down', ...at(10, 10)], ['up', ...at(10, 10)], ['leave', ...at(10, 10)]]), [undefined, 'follow', undefined])
})

test('a finger that scrolls the page leaves the light alone', () => {
  const scroll = [['down', false, 10, 10], ['move', false, 14, 40], ['cancel'], ['move', false, 90, 40], ['up', false, 90, 40]]
  assert.deepEqual(play('touch', scroll), Array(5).fill(undefined))
})

test('no light is left lying on the words by a finger, and one that comes down on them moves nothing', () => {
  const onto = [['down', false, 90, 10], ['move', false, 60, 12], ['move', true, 20, 60], ['up', true, 20, 60]]
  assert.deepEqual(play('touch', onto), [undefined, 'follow', 'follow', 'rest'])
  assert.deepEqual(play('touch', [['down', true, 10, 10], ['move', true, 60, 12], ['move', false, 90, 12], ['up', false, 90, 12]]), Array(4).fill(undefined))
  // a tap that slips onto them
  assert.deepEqual(play('touch', [['down', false, 10, 10], ['up', true, 10, 13]]), [undefined, undefined])
})

test('a drag that is broken off over the words lets go of the light', () => {
  const drag = [['down', false, 90, 10], ['move', false, 60, 12]]
  assert.deepEqual(play('touch', [...drag, ['cancel', true]]), [undefined, 'follow', 'rest'])
  assert.deepEqual(play('pen', [...drag, ['leave', true]]), [undefined, 'follow', 'rest'])
  assert.deepEqual(play('touch', [...drag, ['cancel']]), [undefined, 'follow', undefined])
})

test('the light follows the finger that took it, whatever another one does', () => {
  for (const words of [true, false]) {
    const thumb = (what, x = 20) => [what, words, x, 90, 2] // on the words, or on the street
    const went = play('touch', [['down', false, 90, 10], ['move', false, 60, 12], thumb('down'), thumb('move', 45), ['move', false, 50, 12], thumb('up'), ['up', true, 40, 60]])
    assert.deepEqual(went, [undefined, 'follow', undefined, undefined, 'follow', undefined, 'rest'])
  }
})

test('two thumbs can take turns, also when one comes down before the other is lifted', () => {
  const left = (what, x) => [what, false, x, 40, 1]
  const right = (what, x) => [what, false, x, 60, 2]
  const turn = [left('down', 20), left('move', 60), right('down', 300), left('up', 60), right('move', 250), right('up', 250)]
  assert.deepEqual(play('touch', turn), [undefined, 'follow', undefined, undefined, 'follow', undefined])
  // both are there before one moves
  assert.deepEqual(play('touch', [left('down', 20), right('down', 300), left('move', 60)]), [undefined, undefined, 'follow'])
})

test('a finger can take the light while a thumb holds the phone, or when the last one never said that it left', () => {
  const thumb = (what, x = 20) => [what, false, x, 90, 1]
  const finger = (what, x, id = 2) => [what, false, x, 10, id]
  // the thumb slips a little, and lifts at the end
  const went = play('touch', [thumb('down'), thumb('move', 26), finger('down', 90), finger('move', 60), finger('up', 60), thumb('up')])
  assert.deepEqual(went, [undefined, undefined, undefined, 'follow', undefined, undefined])
  assert.deepEqual(play('touch', [finger('down', 90), finger('move', 60), thumb('down'), thumb('up')]), [undefined, 'follow', undefined, 'follow'])
})

test('a hand that rests on the screen takes nothing from the pen', () => {
  const light = grip()
  const point = (pointerType, what, clientX) => light({ type: `pointer${what}`, pointerType, pointerId: pointerType === 'pen' ? 1 : 2, isPrimary: true, clientX, clientY: 10 }, () => false)
  const went = [point('pen', 'down', 90), point('pen', 'move', 60), point('touch', 'down', 200), point('pen', 'move', 50), point('touch', 'up', 200), point('pen', 'move', 40)]
  assert.deepEqual(went, [undefined, 'follow', undefined, 'follow', undefined, 'follow'])
})

test('a pen that only hovers moves nothing', () => {
  assert.deepEqual(play('pen', [['move'], ['move', true], ['leave']]), Array(3).fill(undefined))
})

test('the light waits clear of the words and the clues in every window', async (t) => {
  const { load } = await components(t)
  const { CLUES, layout } = await load('components/site/you-be-the-ai.tsx')
  for (let w = 320; w <= 2600; w += 4)
    for (const vh of [390, 600, 720, 800, 900, 1080, 1366]) {
      const g = layout(w, vh)
      const x = g.x + g.rest[0] * g.s
      const y = g.y + g.rest[1] * g.s
      // the words: a column 432 px wide at the most, whose letters end a little before it does
      const [right, top] = g.phone ? [w, g.y + 670 * g.s] : [Math.max(0, (w - 1344) / 2) + 480, g.h - 300]
      const clear = Math.hypot(Math.max(0, x - right), Math.max(0, top - y)) - g.r
      assert.ok(clear > -3, `${w} x ${vh}: ${Math.round(clear)} px from the words`)
      assert.ok(x + g.r < w, `${w} x ${vh}: out of the window`)
      for (const { id, box } of CLUES) {
        const off = g.s * Math.hypot(Math.max(box[0] - g.rest[0], 0, g.rest[0] - box[2]), Math.max(box[1] - g.rest[1], 0, g.rest[1] - box[3]))
        assert.ok(off > g.r / 2, `${w} x ${vh}: ${Math.round(off)} px from the ${id}`)
      }
    }
})

test('in a window of another width the light waits at the place for that one, or stays on its clue', async (t) => {
  const { load } = await components(t)
  const { CLUES, layout, moved } = await load('components/site/you-be-the-ai.tsx')
  for (const [from, to] of [[[1000, 900], [1920, 900]], [[1920, 1000], [960, 1000]], [[390, 844], [844, 390]]]) {
    const was = layout(...from)
    const g = layout(...to)
    const at = ([x, y]) => ({ x: was.x + x * was.s, y: was.y + y * was.s })
    assert.equal(moved(at(was.rest), was, g), g.rest)
    assert.equal(moved(at([480, 330]), was, g), g.rest) // where a finger left it
    for (const { aim } of CLUES) assert.equal(moved(at(aim), was, g), aim)
  }
})

test('the light sets off for a tap on the street, not for one just above the words, and for home when a mouse comes onto them', async (t) => {
  const { load, html } = await components(t)
  const { YouBeTheAI } = await load('components/site/you-be-the-ai.tsx')
  let street
  html(() => ((street = YouBeTheAI().props), null))
  const box = (left, top, right, bottom) => ({ getBoundingClientRect: () => ({ left, top, right, bottom, width: right - left, height: bottom - top }) })
  street.ref.current = { ...box(0, 0, 390, 800), querySelectorAll: () => [box(24, 500, 240, 538)] } // the section, and its headline
  let went = 0 // how often the light has set off
  globalThis.requestAnimationFrame = () => (went++, 0)
  t.after(() => delete globalThis.requestAnimationFrame)
  const point = (pointerType, what, clientY, words = null) =>
    street[`onPointer${what}`]({ type: `pointer${what.toLowerCase()}`, pointerType, pointerId: 1, isPrimary: true, clientX: 100, clientY, target: { closest: () => words } })
  const tap = (y) => (point('touch', 'Down', y), point('touch', 'Up', y), went)
  assert.deepEqual([tap(430), tap(480)], [1, 1]) // 70 px above the headline, then 20: the ring reaches 58
  point('mouse', 'Move', 300)
  for (const y of [520, 521]) point('mouse', 'Move', y, 'the words') // let go once, and sent home
  assert.equal(went, 3)
})

test('the words are marked, so that the light keeps off them', async (t) => {
  const { load, html } = await components(t)
  const { YouBeTheAI } = await load('components/site/you-be-the-ai.tsx')
  assert.match(html(YouBeTheAI), /<div data-still.*<h2 id="ai-title".*Show me<\/button>/s)
})
