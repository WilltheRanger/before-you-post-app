import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

// where the light of "You be the AI" is, whose it is, and how well it can be seen
const LIGHT = `(() => {
  const game = document.getElementById('game')
  const lens = [...game.querySelectorAll('div')].filter((d) => d.style.translate).at(-1)
  const b = lens.getBoundingClientRect()
  return { x: b.x + b.width / 2, y: b.y + b.height / 2, as: game.dataset.light, opacity: +getComputedStyle(lens).opacity, cursor: getComputedStyle(game).cursor }
})()`
const near = (a, b) => Math.hypot(a.x - b.x, a.y - b.y)
// how far its ring lies over a line of the words, in px, while it can be seen
const OVER = `(() => {
  const game = document.getElementById('game')
  const lens = [...game.querySelectorAll('div')].filter((d) => d.style.translate).at(-1)
  const { x, y, width } = lens.getBoundingClientRect()
  const r = width / 2
  const from = (t) => Math.hypot(Math.max(t.left - x - r, 0, x + r - t.right), Math.max(t.top - y - r, 0, y + r - t.bottom))
  const lines = [...game.querySelectorAll('h2, p > span, dl, a, button')].flatMap((el) => [...el.getClientRects()])
  return +getComputedStyle(lens).opacity < 0.02 ? 0 : Math.max(0, ...lines.map((t) => r - from(t)))
})()`
const LEFT = `document.querySelectorAll('#game dd .sr-only').length`
// where a place in the photo is in the window: the picture of the street begins 1500 px to its left and 220 above it
const inPhoto = (x, y) => `(() => {
  const b = document.querySelector('#game img[src*=street-night]').getBoundingClientRect()
  const s = b.width / 3068
  return [b.x + ${1500 + x} * s, b.y + ${220 + y} * s]
})()`

test('the light is where the mouse is, in every frame', async (t) => {
  const page = await open(t)
  await page.show('#game')
  await page.mouse.glide([900, 300], [940, 340], [940, 340, 400])
  await page.js(`(() => {
    let mouse, then // now, and when the frame began: on a busy computer it can be heard once more in between
    window.behind = []
    addEventListener('pointermove', (e) => (mouse = e), true)
    const frame = new MessageChannel()
    frame.port1.onmessage = () => { const { x, y } = ${LIGHT}; if (then) behind.push(Math.hypot(then.clientX - x, then.clientY - y)) }
    const next = () => { then = mouse; frame.port2.postMessage(0); requestAnimationFrame(next) }
    next()
  })()`)
  await page.mouse.glide([1300, 600], [640, 180], [700, 640], [560, 400])
  const behind = await page.js('behind')
  assert.ok(behind.length > 30 && Math.max(...behind) < 2, `at most ${Math.max(...behind)} px behind in ${behind.length} frames`)
})

test('on the words the arrow is back and the light gone, and beside them it is the other way round', async (t) => {
  const page = await open(t)
  await page.show('#game')
  await page.mouse.glide([900, 300], [900, 640], [300, 640])
  await wait(300)
  const words = await page.js(LIGHT)
  assert.deepEqual([words.as, words.opacity, words.cursor], ['aside', 0, 'auto'])
  await page.mouse.glide([900, 500])
  await wait(300)
  const street = await page.js(LIGHT)
  assert.deepEqual([street.as, street.opacity, street.cursor], ['held', 1, 'none'])
})

test('the light never lies on the words, in a hand or on its way, in a low window either', async (t) => {
  const page = await open(t, '#/', { width: 900, height: 640 })
  await page.show('#game')
  const { x, y } = await page.at('You be the AI')
  const over = await page.frames(OVER, async () => {
    await page.mouse.glide([700, 300, 200], [x + 100, y - 60], [x + 200, y + 60], [x + 500, y + 40], [x + 350, y - 20], [x + 440, y + 180])
    const { cx, cy } = await page.at('Show me')
    await page.mouse.click(cx, Math.min(cy, 636))
    await wait(1500)
  })
  assert.ok(over.length > 60 && Math.max(...over) < 2, `up to ${Math.max(...over)} px in ${over.length} frames`)
})

// What the light does in every frame: it never lies on the words, and never leaps, but for what the hand itself went. On a
// busy computer the hand's moves come several at once, and the light follows a frame later.
const goesRound = async (page, gesture) => {
  await page.js(`(window.hand = ${LIGHT}, addEventListener('pointermove', (e) => (hand = { x: e.clientX, y: e.clientY }), true))`)
  const seen = await page.frames(`[${OVER}, ${LIGHT}, hand, document.timeline.currentTime]`, gesture)
  const speed = Math.max(...seen.slice(2).map(([, light, hand, time], i) => (near(light, seen[i + 1][1]) - near(hand, seen[i][2])) / Math.max(8, time - seen[i + 1][3])))
  assert.ok(speed < 5, `at most ${speed} px a ms`)
  assert.ok(Math.max(...seen.map(([over]) => over)) < 2)
}
test('from beside the words the light goes round them, without a leap', async (t) => {
  const page = await open(t, '#/', { width: 1920, height: 1080 })
  await page.show('#game', 40)
  await page.mouse.glide([200, 780, 200], [200, 900])
  await goesRound(page, async () => {
    await page.mouse.glide([200, 1075, 240])
    await wait(1500)
  })
})

test('so it does under a finger that pulls it round their corner and back', async (t) => {
  const page = await open(t, '#/', { phone: true, width: 820, height: 1180 })
  await page.show('#game')
  await page.finger.tap(660, 980)
  await goesRound(page, () => page.finger.pull([660, 980], [-240, 0], { ms: 700, rest: 130 }))
  const { x, y } = await page.js(LIGHT)
  assert.ok(x < 430 && y < 860, `it is over the words, at ${x}, ${y}`)
  await goesRound(page, () => page.finger.pull([x, y], [260, 180], { ms: 700, rest: 130 }))
})

test('the mouse has its arrow on the words, also when a finger has scrolled them there', async (t) => {
  const page = await open(t)
  await page.show('#game')
  const { x, y } = await page.at('You be the AI')
  await page.mouse.glide([700, 200], [x + 60, y - 100])
  assert.equal((await page.js(LIGHT)).cursor, 'none')
  assert.ok((await page.finger.pull([900, 600], [0, -160], { ms: 300 })) > 60)
  await page.mouse.glide([x + 160, y - 96])
  assert.equal((await page.js(LIGHT)).cursor, 'auto')
})

test('a light that was left in the street stays off the words when a tablet is turned', async (t) => {
  const page = await open(t, '#/', { phone: true, width: 1180, height: 820 })
  await page.show('#game')
  await page.finger.tap(650, 640)
  assert.ok(near(await page.js(LIGHT), { x: 650, y: 640 }) < 3)
  await page.turn(820, 1180)
  await page.until(`innerWidth === 820`)
  await wait(500)
  const over = await page.js(OVER)
  assert.ok(over < 2, `${over} px`)
  const top = await page.js(`document.getElementById('game').getBoundingClientRect().top`)
  assert.ok(Math.abs(top) < 3, `the page went ${top} px away from it`)
  // and turned back, it is where it was
  await page.turn(1180, 820)
  await page.until(`innerWidth === 1180`)
  await page.show('#game')
  await wait(200)
  assert.ok(near(await page.js(LIGHT), { x: 650, y: 640 }) < 4)
  // one at the far right comes along into the narrow window
  await page.finger.tap(1130, 420)
  await page.turn(820, 1180)
  await page.until(`innerWidth === 820`)
  await wait(500)
  const { x } = await page.js(LIGHT)
  assert.ok(x > 700 && x < 822, `the light is at ${x}`)
})

test('the light stays on a sign it has found, also right above the words', async (t) => {
  const page = await open(t, '#/', { width: 783, height: 730 }) // 768 beside the scrollbar
  await page.show('#game')
  const [x, y] = await page.js(inPhoto(181, 372))
  await page.mouse.glide([x + 200, y - 120], [x, y])
  await page.until(`document.querySelector('#game dl').textContent.includes('Oak St')`)
  await page.mouse.glide([x - 8, y + 6], [x + 8, y + 2])
  await wait(300)
  const { as, opacity } = await page.js(LIGHT)
  assert.deepEqual([as, opacity], ['held', 1])
})

test('the street goes on to both ends of a very wide window', async (t) => {
  const page = await open(t, '#/', { width: 3440, height: 1300 })
  await page.show('#game')
  const ends = await page.js(`(() => {
    // the larger ones are what the lens shows
    const b = [...document.querySelectorAll('#game img[src*=street-night]')].map((img) => img.getBoundingClientRect()).filter((b, i, all) => b.width < all[0].width + 1)
    return [Math.min(...b.map((b) => b.left)), Math.max(...b.map((b) => b.right)) - innerWidth]
  })()`)
  assert.ok(ends[0] <= 0 && ends[1] >= 0, `it ends ${ends} px from the window's`)
})

test('the light stays with the mouse while the page scrolls under it', async (t) => {
  const page = await open(t)
  await page.show('#game')
  await page.mouse.glide([900, 300], [950, 420])
  await wait(300)
  // some browsers say of every scroll that two fingers could have moved what is seen, too
  await page.js(`addEventListener('scroll', () => visualViewport.dispatchEvent(new Event('scroll')))`)
  let scrolled
  const off = await page.frames(`(({ x, y }) => Math.hypot(x - 950, y - 420))(${LIGHT})`, async () => (scrolled = await page.mouse.wheel(240)))
  assert.ok(scrolled > 120)
  assert.ok(Math.max(...off) < 2, `up to ${Math.max(...off)} px away in ${off.length} frames`)
})

test('with the whole page marked a mouse pulls the light, and not the words', async (t) => {
  const page = await open(t)
  await page.show('#game')
  await page.js('getSelection().selectAllChildren(document.body)')
  await page.mouse.glide([900, 250])
  await page.mouse.press()
  await page.mouse.glide([1100, 400])
  const light = await page.js(LIGHT)
  await page.mouse.release()
  assert.ok(light.as === 'held' && near(light, { x: 1100, y: 400 }) < 2, JSON.stringify(light))
})

test('on the mouse’s way out past the header the light goes home and stays there', async (t) => {
  const page = await open(t)
  await page.show('#game')
  await page.mouse.glide([900, 300], [960, 240], [960, 6, 900], [968, 8, 300])
  await page.until(`${LIGHT}.as === 'alone'`)
  await wait(600)
  const { as, x, y } = await page.js(LIGHT)
  assert.equal(as, 'alone')
  assert.ok(near({ x, y }, { x: 960, y: 6 }) > 200)
})

test('gone on the words, the light comes back at its resting place out of nothing', async (t) => {
  const page = await open(t)
  await page.show('#game')
  let seen = []
  // once more if a busy computer left out the words between two moves
  for (let i = 0; i < 5 && !seen.some((light) => light.as === 'aside'); i++) {
    await page.mouse.glide([800, 400], [690, 640])
    seen = await page.frames(LIGHT, async () => {
      await page.mouse.glide([560, 826, 200])
      await page.until(`__seen.at(-1).as === 'alone' && __seen.at(-1).opacity === 1`)
    })
  }
  const there = seen.findIndex((light, i) => i && near(light, seen[i - 1]) > 100)
  assert.ok(there > 0 && seen[there].opacity < 0.2, `it is there with an opacity of ${seen[there]?.opacity}`)
  assert.equal(seen.at(-1).opacity, 1)
})

test('a tap brings the light to the finger, also one that rolls', async (t) => {
  const page = await open(t, '#/', { phone: true })
  await page.show('#game', 60)
  // on the street, and then on the light itself for as long as a slow tap takes
  for (const [x, y, ms] of [[200, 290, 70], [330, 350, 70], [345, 356, 150]]) {
    await page.finger.tap(x, y, ms)
    await wait(500)
    assert.ok(near(await page.js(LIGHT), { x, y }) < 3, `tapped at ${x}, ${y}`)
  }
})

test('a finger that only stops the gliding page leaves the light on its walk', async (t) => {
  const page = await open(t, '#/', { phone: true })
  await page.show('#game', 1000)
  await page.finger.pull([200, 700], [0, -300], { ms: 110 })
  assert.ok((await page.finger.tap(200, 200)) > 0, 'it came down on a page that was gliding')
  await page.show('#game', 60)
  await page.until(`${LEFT} === 1`, 14000)
})

test('a finger pulls the light any way, by any part of it, and the page stays', async (t) => {
  const page = await open(t, '#/', { phone: true })
  await page.show('#game', 60)
  for (const [grip, pull] of [[[0, 0], [0, -60]], [[0, 52], [0, -110]], [[-52, 0], [10, 90]], [[0, 66], [60, -90]]]) {
    await page.finger.tap(200, 290)
    const { x, y } = await page.js(LIGHT)
    const scrolled = await page.finger.pull([x + grip[0], y + grip[1]], pull, { rest: 130 })
    // above the finger, where it can be seen
    const wanted = { x: x + grip[0] + pull[0], y: Math.max(60 + 84, y + grip[1] + pull[1] - 68) }
    const light = await page.js(LIGHT)
    assert.ok(near(light, wanted) < 3, `held at ${grip}, pulled ${pull}: ${near(light, wanted)} px off`)
    assert.equal(scrolled, 0, `held at ${grip}, pulled ${pull}`)
  }
})

test('a finger pulls the light down to the words and no further', async (t) => {
  const page = await open(t, '#/', { phone: true })
  await page.show('#game', 60)
  await page.finger.tap(200, 290)
  const { x, y } = await page.js(LIGHT)
  const over = await page.frames(OVER, () => page.finger.pull([x, y], [-60, 330], { rest: 130 }))
  assert.ok(Math.max(...over) < 2, `up to ${Math.max(...over)} px`)
  assert.ok((await page.js(LIGHT)).y > y + 60)
})

test('pulled up, the light stays below the header, also when the street has scrolled', async (t) => {
  const page = await open(t, '#/', { phone: true, width: 844, height: 390 })
  await page.show('#game', -165)
  await page.finger.tap(464, 215)
  await page.finger.pull([464, 215], [0, -120], { rest: 130 })
  const { y } = await page.js(LIGHT)
  assert.ok(y > 80, `its middle is at ${y}`)
})

test('whoever goes on pressing where "Show me" was doesn’t leave the page with it', async (t) => {
  const page = await open(t)
  await page.show('#game')
  const { cx, cy } = await page.at('Show me')
  const press = () => page.mouse.click(cx, cy)
  while (!(await page.js(`!!document.querySelector('#game a')`))) await press()
  await press()
  await press()
  assert.equal(await page.js('location.hash'), '#/')
  await wait(1300)
  await press()
  await page.until(`location.hash === '#/check'`)
  await wait(300)
  assert.deepEqual(page.errors, [])
})

test('a press that comes with the last buttons isn’t for them, with less motion either', async (t) => {
  const page = await open(t, '#/', { still: true })
  await page.show('#game')
  const { cx, cy } = await page.at('Show me')
  for (const left of [2, 1, 0]) {
    await page.mouse.click(cx, cy)
    await page.until(`${LEFT} === ${left}`)
  }
  await page.until(`!!document.querySelector('#game a')`, 9000)
  await page.mouse.click(cx, cy)
  await wait(100)
  assert.equal(await page.js('location.hash'), '#/')
})

test('"Show me" brings the clue into a low window, and quick presses find one each', async (t) => {
  const page = await open(t, '#/', { width: 844, height: 390 })
  for (const left of [2, 1, 0]) {
    const { cx, cy } = await page.at('Show me')
    await page.js(`scrollBy({ top: ${cy} - 200, behavior: 'instant' })`)
    await page.mouse.click(cx, 200)
    await page.mouse.click(cx, 200)
    await page.until(`${LEFT} === ${left}`)
    await wait(700)
    const light = await page.js(LIGHT)
    assert.ok(light.y > 90 && light.y < 300 && (await page.js(LEFT)) === left, `${left} left, the light at ${Math.round(light.y)} of 390`)
  }
})

test('with the keyboard, the focus is always on something that can be seen, and the page stays', async (t) => {
  const page = await open(t)
  await page.show('#game')
  await page.js(`document.querySelector('#game button').focus({ focusVisible: true })`)
  const at = await page.js('scrollY')
  for (const left of [2, 1, 0]) {
    await page.keys.press('Enter')
    await page.until(`${LEFT} === ${left}`)
  }
  await page.keys.press(' ')
  const focus = `(({ textContent, tagName }) => tagName === 'BODY' ? '' : textContent)(document.activeElement)`
  assert.deepEqual([await page.js(focus), await page.js('scrollY')], ['Show me', at])
  await page.until(`${focus} === 'Fix a photo'`, 9000)
  await page.keys.press('Enter') // somebody who goes on
  assert.deepEqual([await page.js('location.hash'), await page.js('scrollY')], ['#/', at])
  await wait(1000)
  await page.keys.press('Enter')
  await page.until(`location.hash === '#/check'`)
})

test('the keyboard keeps its place when a mouse finds the clues', async (t) => {
  const page = await open(t)
  await page.show('#game')
  await page.js(`document.querySelector('#game button').focus({ focusVisible: true })`)
  for (const [i, aim] of [[258, 276], [181, 372], [696, 570]].entries()) {
    await page.mouse.glide(await page.js(inPhoto(...aim)))
    await page.until(`${LEFT} === ${2 - i}`)
  }
  await page.until(`document.activeElement.textContent === 'Fix a photo'`, 9000)
})

test('the light walks on by itself when the mouse has left over the words', async (t) => {
  const page = await open(t)
  await page.show('#game', -60)
  const { cx, cy } = await page.at('Show me')
  await page.mouse.click(cx, cy)
  await page.until(`${LEFT} === 2`)
  await page.mouse.glide([cx, 800, 200])
  await wait(600)
  assert.equal(await page.js(LEFT), 2, 'one press finds one')
  await page.until(`${LEFT} === 1`)
})

test('two thumbs take turns with the light, one that only holds the phone is in nobody’s way, and two that move zoom', async (t) => {
  const page = await open(t, '#/', { phone: true })
  await page.show('#game', 60)
  const top = await page.js('scrollY')
  const pull = (ms, [x, y, id], [dx, dy], ...others) => Array.from({ length: 20 }, (_, i) => [ms + i * 16, 'touchMove', [x + (dx * (i + 1)) / 20, y + (dy * (i + 1)) / 20, id], ...others])
  const is = async (x, y, what) => {
    await wait(300)
    const off = near(await page.js(LIGHT), { x, y })
    assert.ok(off < 3, `${what}: ${off} px off`)
    assert.deepEqual([await page.js('scrollY'), await page.js('visualViewport.scale')], [top, 1], what)
  }
  const above = (y) => y - 68 // the light is above the finger that pulls it
  // the right one comes down before the left is lifted
  const [left, right] = [[70, 330, 0], [330, 300, 1]]
  await page.finger.play([0, 'touchStart', left], ...pull(60, left, [80, 0]), [500, 'touchStart', [150, 330, 0], right], [640, 'touchEnd', [150, 330, 0]], ...pull(700, right, [-90, 10]), [1100, 'touchEnd'])
  await is(240, above(310), 'the second thumb')
  // a thumb that lies there all the time, and is never quite still
  await page.finger.play([0, 'touchStart', left], [500, 'touchStart', left, right], [530, 'touchMove', [70.2, 330.4, 0], right], ...pull(560, right, [-130, 20], left), [1000, 'touchEnd', [200, 320, 1]], [1100, 'touchEnd'])
  await is(200, above(320), 'a finger beside a thumb')
  // which stays there, and still isn't, while the finger comes back
  const [low, more] = [[70.2, 330.6, 0], [300, 340, 1]]
  await page.finger.play([0, 'touchStart', left], [500, 'touchStart', left, right], ...pull(560, right, [-60, 0], left), [900, 'touchEnd', [270, 300, 1]], [960, 'touchMove', low], [1200, 'touchStart', low, more], ...pull(1260, more, [-60, 0], low), [1700, 'touchEnd', [240, 340, 1]], [1800, 'touchEnd'])
  await is(240, above(340), 'and once more')
  // the second one comes late, and both move
  const apart = Array.from({ length: 20 }, (_, i) => [760 + i * 12, 'touchMove', [180 - i * 3, 280 - i * 2, 0], [240 + i * 3, 340 + i * 2, 1]])
  await page.finger.play([0, 'touchStart', [180, 280, 0]], [700, 'touchStart', [180, 280, 0], [240, 340, 1]], ...apart, [1010, 'touchEnd'])
  assert.ok((await page.js('visualViewport.scale')) > 1.3)
})

test('a finger on its way past scrolls the page, on the light as beside it, and two zoom it', async (t) => {
  const page = await open(t, '#/', { phone: true })
  for (const [from, pull, how] of [[[0, 0], [0, -260], { ms: 120 }], [[0, 95], [0, -150], { rest: 130 }], [[-60, 210], [0, -150], { rest: 130 }]]) {
    await page.show('#game', 60)
    await page.finger.tap(200, 290)
    const STREET = `(() => { const { x, y } = ${LIGHT}; return { x, y, at: scrollY } })()`
    const { x, y, at } = await page.js(STREET)
    await page.finger.pull([x + from[0], y + from[1]], pull, how)
    const now = await page.js(STREET) // the page may still be gliding
    assert.ok(now.at - at > 60, `from ${from}, pulled ${pull}: ${now.at - at} px`)
    assert.ok(Math.abs(now.y + now.at - y - at) < 2, 'the light stayed on the street')
  }
  await page.show('#game', 60)
  await page.finger.spread(200, 290)
  assert.ok((await page.js('visualViewport.scale')) > 1.5)
})

test('two fingers zoom the page also with the edge of the street between them', async (t) => {
  const page = await open(t, '#/', { phone: true })
  await page.show('#game', 320)
  await page.finger.spread(200, 290) // the second one comes down 60 px further down
  assert.ok((await page.js('visualViewport.scale')) > 1.5)
})
