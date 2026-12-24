import { test } from 'node:test'
import assert from 'node:assert/strict'
import { along, closing, grip, lowest, nearest, round, wantsLight } from '../src/lib/light.ts'
import { components } from './render.mjs'

const after = (gap, ms, held) => {
  for (let t = 0; t < ms; t += 16) gap = closing(gap, 16, held)
  return Math.hypot(gap.x, gap.y)
}

test('a light picked up from across the street is in the hand within a third of a second', () => {
  assert.ok(after({ x: 800, y: -300 }, 330, true) < 3)
  assert.ok(after({ x: 800, y: -300 }, 330, false) > 200) // by itself it walks
})

test('the gap closes the same way at any frame rate, and never grows', () => {
  const slow = closing({ x: 100, y: 0 }, 32, true)
  const fast = closing(closing({ x: 100, y: 0 }, 16, true), 16, true)
  assert.ok(Math.abs(slow.x - fast.x) < 1e-9)
  assert.deepEqual(closing({ x: 100, y: 40 }, -3, true), { x: 100, y: 40 }) // a frame can begin before the event that asked for it
})

test('in a hand the light goes along as far as the hand went, and no further', () => {
  assert.equal(along(12, 12), 12)
  assert.equal(along(-97, -2), -2) // the words begin there, so its place is suddenly far higher up
  assert.equal(along(3, 40), 3) // it is held back at an edge
  assert.equal(along(-3, 5), 0)
  assert.equal(along(0, 5), 0)
})

test('a finger on the light pulls it any way, and one that flicks past scrolls the page', () => {
  assert.equal(wantsLight(0, -12, 150, true), true)
  assert.equal(wantsLight(6, 12, 150, true), true)
  assert.equal(wantsLight(0, -12, 40, true), false)
  // on a busy phone the first move heard can come late, and is a long one
  assert.equal(wantsLight(0, -78, 117, true), false)
})

test('beside the light a finger scrolls up and down, and has the light come when it moves sideways', () => {
  assert.equal(wantsLight(0, -12, 400, false), false)
  assert.equal(wantsLight(5, 12, 400, false), false)
  assert.equal(wantsLight(12, 5, 20, false), true)
  // a thumb rolls a little to the side before it goes up, and in a tap
  assert.equal(wantsLight(1, -0.3, 8, false), false)
  assert.equal(wantsLight(6, 0, 60, false), false)
  // zoomed in, sideways is a way to push the page too
  assert.equal(wantsLight(12, 5, 20, false, true), false)
  assert.equal(wantsLight(0, -12, 150, true, true), true)
})

// What the light does as fingers go about. Each step: how many ms later, what happens, which finger, where, how it came down.
const play = (steps, { onLight = () => false, kind = 'touch' } = {}) => {
  const light = grip(onLight)
  let timeStamp = 0
  return steps.map(([later, what, pointerId, clientX, clientY, how]) => {
    timeStamp += later
    return light.hear({ type: `pointer${what}`, pointerType: kind, pointerId, isPrimary: pointerId === 1, clientX, clientY, timeStamp }, how)
  })
}
const no = undefined

test('a finger takes the light sideways or with a tap, and the light stays where it was left', () => {
  const drag = [[0, 'down', 1, 10, 10], [50, 'move', 1, 14, 11], [16, 'move', 1, 40, 14], [16, 'move', 1, 44, 90], [16, 'up', 1, 44, 90], [16, 'move', 1, 90, 90]]
  assert.deepEqual(play(drag), [no, no, 'follows', 'follows', no, no])
  assert.deepEqual(play([[0, 'down', 1, 10, 10], [40, 'move', 1, 14, 11], [40, 'up', 1, 14, 11]]), [no, no, 'comes'])
  // one that only stopped a gliding page, and one that the page took over
  assert.deepEqual(play([[0, 'down', 1, 10, 10, { far: true }], [60, 'up', 1, 10, 10]]), [no, no])
  assert.deepEqual(play([[0, 'down', 1, 10, 10], [60, 'cancel', 1, 10, 10], [9, 'move', 1, 90, 10]]), [no, no, no])
})

test('a finger that scrolls the page, or comes down on the words, leaves the light alone', () => {
  assert.deepEqual(play([[0, 'down', 1, 10, 10], [16, 'move', 1, 14, 40], [16, 'cancel', 1, 14, 40], [16, 'move', 1, 90, 40], [16, 'up', 1, 90, 40]]), Array(5).fill(no))
  const idle = { idle: true }
  assert.deepEqual(play([[0, 'down', 1, 10, 10, idle], [16, 'move', 1, 60, 12, idle], [16, 'move', 1, 90, 12], [16, 'up', 1, 90, 12]]), Array(4).fill(no))
})

test('the light follows the finger that took it, whatever another one does', () => {
  const went = play([[0, 'down', 1, 90, 10], [60, 'move', 1, 60, 12], [400, 'down', 2, 20, 90], [16, 'move', 2, 45, 90], [0, 'move', 1, 50, 12], [90, 'up', 2, 45, 90], [16, 'move', 1, 40, 60], [16, 'up', 1, 40, 60]])
  assert.deepEqual(went, [no, 'follows', no, no, 'follows', no, 'follows', no])
})

test('two thumbs can take turns, also when one comes down before the other is lifted', () => {
  const [left, right] = [1, 2]
  const turn = [[0, 'down', left, 20, 40], [60, 'move', left, 60, 40], [400, 'down', right, 300, 60], [90, 'up', left, 60, 40], [16, 'move', right, 280, 60], [90, 'up', right, 280, 60]]
  assert.deepEqual(play(turn), [no, 'follows', no, no, 'follows', no])
  // both are there before one moves
  assert.deepEqual(play([[0, 'down', left, 20, 40], [500, 'down', right, 300, 60], [90, 'move', left, 60, 40]]), [no, no, 'follows'])
  // the first can come back before the second is lifted
  assert.deepEqual(play([...turn.slice(0, 5), [100, 'down', 3, 20, 40], [90, 'up', right, 280, 60], [16, 'move', 3, 40, 40]]).slice(-3), [no, no, 'follows'])
})

test('a finger can take the light while a thumb holds the phone, or when the last one never said that it left', () => {
  const [thumb, finger] = [1, 2]
  // the thumb slips a little, and lifts at the end
  const went = play([[0, 'down', thumb, 20, 90], [200, 'move', thumb, 26, 90], [300, 'down', finger, 90, 10], [60, 'move', finger, 60, 10], [0, 'move', thumb, 27, 90], [90, 'up', finger, 60, 10], [90, 'up', thumb, 27, 90]])
  assert.deepEqual(went, [no, no, no, 'follows', no, no, no])
  // it can tap as well
  assert.deepEqual(play([[0, 'down', thumb, 20, 90], [500, 'down', finger, 90, 10], [70, 'up', finger, 90, 10]]), [no, no, 'comes'])
  assert.deepEqual(play([[0, 'down', finger, 90, 10], [60, 'move', finger, 60, 10], [900, 'down', thumb, 20, 90], [70, 'up', thumb, 20, 90]]), [no, 'follows', no, 'comes'])
})

test('two fingers that come down together, or that both move, zoom the page', () => {
  const spread = (later) => [[0, 'down', 1, 100, 100], [later, 'down', 2, 160, 160], [16, 'move', 1, 95, 97], [0, 'move', 2, 165, 163], [16, 'move', 1, 90, 94], [0, 'move', 2, 170, 166], [16, 'move', 1, 60, 80], [0, 'move', 2, 200, 180]]
  for (const later of [40, 700]) assert.deepEqual(play(spread(later)), Array(8).fill(no))
  // also right after the first began to pull it. Once one of them is lifted, the other can have it
  const went = play([[0, 'down', 1, 100, 100], [60, 'move', 1, 70, 100], [40, 'down', 2, 200, 100], [16, 'move', 1, 50, 100], [90, 'up', 1, 50, 100], [16, 'move', 2, 170, 100]])
  assert.deepEqual(went, [no, 'follows', no, no, no, 'follows'])
})

test('so do two with the edge of the street between them, and a thumb beside the street is in nobody’s way', () => {
  const pull = (light, pointerId, isPrimary, came) => {
    const hear = (what, clientX, timeStamp) => light.hear({ type: `pointer${what}`, pointerType: 'touch', pointerId, isPrimary, clientX, clientY: 10, timeStamp })
    return [hear('down', 90, came), hear('move', 60, came + 60)]
  }
  const first = grip(() => false)
  first.besides(1000)
  assert.deepEqual(pull(first, 2, false, 1045), [no, no])
  assert.equal(first.holds({ touches: [{}, {}], timeStamp: 1105 }, false), false)
  const second = grip(() => false)
  assert.deepEqual(pull(second, 1, true, 1000), [no, 'follows'])
  second.besides(1100) // right after the other began to pull the light
  assert.equal(second.holds({ touches: [{}, {}], timeStamp: 1120 }, false), false)
  const thumb = grip(() => false)
  thumb.besides(1000)
  assert.deepEqual(pull(thumb, 2, false, 1500), [no, 'follows'])
  // it was lifted again, or the next finger wouldn't be the only one
  const tapped = grip(() => false)
  tapped.besides(1000)
  assert.deepEqual(pull(tapped, 2, true, 1200), [no, 'follows'])
})

test('beside a thumb the page waits for a finger that goes sideways, and for no other', () => {
  // the thumb lies there, and `later` ms after it the finger comes and moves, once by a little and once by more
  const waits = (later, [dx, dy], thumb = [0, 0]) => {
    const light = grip(() => false)
    const hear = (what, pointerId, clientX, clientY, timeStamp) => light.hear({ type: `pointer${what}`, pointerType: 'touch', pointerId, isPrimary: pointerId === 1, clientX, clientY, timeStamp })
    hear('down', 1, 20, 90, 0)
    hear('down', 2, 90, 10, later)
    return [0.4, 1].map((u, i) => {
      hear('move', 1, 20 + u * thumb[0], 90 + u * thumb[1], later + 16 * (i + 1))
      hear('move', 2, 90 + u * dx, 10 + u * dy, later + 16 * (i + 1))
      return light.holds({ touches: [{}, {}], timeStamp: later + 16 * (i + 1) }, false)
    })
  }
  assert.deepEqual(waits(500, [-15, 3]), [true, true])
  assert.deepEqual(waits(500, [-15, 3], [0.2, -0.9]), [true, true]) // a thumb is never quite still
  assert.deepEqual(waits(500, [3, -15]), [false, false]) // it scrolls the page
  assert.deepEqual(waits(100, [-15, 3]), [false, false]) // they came together, for a zoom
  assert.deepEqual(waits(500, [-15, 3], [15, -3]), [false, false])
  // one that rolls while another moves beside the street
  const light = grip(() => false)
  const hear = (what, clientY, timeStamp) => light.hear({ type: `pointer${what}`, pointerType: 'touch', pointerId: 1, isPrimary: true, clientX: 20, clientY, timeStamp })
  hear('down', 90, 0)
  light.besides(500)
  hear('move', 90.4, 520)
  assert.equal(light.holds({ touches: [{}, {}], timeStamp: 520 }, false), false)
})

test('it waits as well for a thumb that rolls once the finger is gone, so that the finger can come back', () => {
  const light = grip(() => false)
  const hear = (what, pointerId, clientX, clientY, timeStamp) => light.hear({ type: `pointer${what}`, pointerType: 'touch', pointerId, isPrimary: pointerId === 1, clientX, clientY, timeStamp })
  const rolls = (y, timeStamp) => (hear('move', 1, 20, y, timeStamp), light.holds({ touches: [{ clientX: 20, clientY: y }], timeStamp }, false))
  hear('down', 1, 20, 90, 0)
  assert.equal(rolls(90.4, 200), false) // alone it is the page's, which waits for more of it by itself
  hear('down', 2, 90, 10, 500)
  hear('up', 2, 60, 10, 700)
  assert.deepEqual([rolls(90.8, 720), rolls(89.9, 740), rolls(80, 760)], [true, true, false]) // and then it scrolls
})

test('a hand that rests on the screen takes nothing from the pen, and a pen that only hovers moves nothing', () => {
  const light = grip(() => false)
  const point = (pointerType, what, clientX, timeStamp) => light.hear({ type: `pointer${what}`, pointerType, pointerId: pointerType === 'pen' ? 1 : 2, isPrimary: true, clientX, clientY: 10, timeStamp })
  const went = [point('pen', 'move', 20, 0), point('pen', 'down', 90, 50), point('pen', 'move', 60, 90), point('touch', 'down', 200, 120), point('pen', 'move', 50, 140), point('touch', 'up', 200, 200), point('pen', 'move', 40, 220)]
  assert.deepEqual(went, [no, no, 'follows', no, 'follows', no, 'follows'])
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

test('the light stops where its edge would touch the words', () => {
  const words = [
    { left: 40, right: 240, top: 500 },
    { left: 40, right: 400, top: 560 },
  ]
  assert.equal(lowest(140, 80, words), 420)
  assert.equal(lowest(300, 100, words), 420) // beside the first line, by its corner
  assert.equal(lowest(340, 80, words), 480) // too far from it: down to the second
  assert.equal(lowest(490, 80, words), Infinity)
})

test('between two clues the light is on the nearer one', () => {
  const clues = [
    { id: 'upper', box: [0, 0, 100, 20] },
    { id: 'lower', box: [40, 36, 80, 60] },
  ]
  assert.deepEqual([nearest({ x: 60, y: 26 }, clues).clue.id, nearest({ x: 60, y: 26 }, clues).away], ['upper', 6])
  assert.deepEqual([nearest({ x: 60, y: 31 }, clues).clue.id, nearest({ x: 60, y: 31 }, clues).away], ['lower', 5])
  assert.equal(nearest({ x: 50, y: 10 }, clues).away, 0)
})

test('beside the words the light first goes up, a step at a time, and then over them', () => {
  const words = [{ left: 300, right: 700, top: 500 }]
  let at = { x: 200, y: 700 }
  for (let i = 0; i < 400; i++) {
    // on its way to 900, 300, and a tenth of the way each time
    const now = { x: at.x + (900 - at.x) * 0.1, y: at.y + (300 - at.y) * 0.1 }
    const next = round(at, now, lowest(now.x, 84, words), 15)
    assert.ok(next.y <= lowest(next.x, 84, words) + 1e-9, `${next.x}, ${next.y} is off the words`)
    assert.ok(at.y - next.y < 45 && next.x >= at.x)
    at = next
  }
  assert.ok(Math.hypot(at.x - 900, at.y - 300) < 0.2)
})
