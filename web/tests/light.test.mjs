import assert from 'node:assert/strict'
import test from 'node:test'
import { grip } from '../src/lib/light.ts'
import { components } from './render.mjs'

/** What the light does as the pointers go about. Each step: what happens, whether that is off the street, where, and which pointer. */
const play = (pointerType, steps) => {
  const light = grip()
  return steps.map(([what, off = false, clientX = 0, clientY = 0, pointerId = 1]) =>
    light({ type: `pointer${what}`, pointerType, pointerId, clientX, clientY }, () => off),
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

test('the light follows the finger that took it, whatever another one does on the words', () => {
  const thumb = (what) => [what, true, 20, 90, 2]
  const went = play('touch', [['down', false, 90, 10], ['move', false, 60, 12], thumb('down'), thumb('move'), ['move', false, 50, 12], thumb('up'), ['up', true, 40, 60]])
  assert.deepEqual(went, [undefined, 'follow', undefined, undefined, 'follow', undefined, 'rest'])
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

test('the words are marked, so that the light keeps off them', async (t) => {
  const { load, html } = await components(t)
  const { YouBeTheAI } = await load('components/site/you-be-the-ai.tsx')
  assert.match(html(YouBeTheAI), /<div data-still.*<h2 id="ai-title".*Show me<\/button>/s)
})
