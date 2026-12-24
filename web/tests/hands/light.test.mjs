import { after, before, describe, test } from 'node:test'
import assert from 'node:assert/strict'
import { open, serve, wait } from './browser.mjs'

let site
before(async () => (site = await serve()))
after(() => site.close())

// where the light of "You be the AI" is, whose it is, and how well it can be seen
const LIGHT = `(() => {
  const game = document.getElementById('game')
  const lens = [...game.querySelectorAll('div')].filter((d) => d.style.translate).at(-1)
  const b = lens.getBoundingClientRect()
  return { x: b.x + b.width / 2, y: b.y + b.height / 2, as: game.dataset.light, opacity: +getComputedStyle(lens).opacity, cursor: getComputedStyle(game).cursor }
})()`
const near = (a, b) => Math.hypot(a.x - b.x, a.y - b.y)

describe('the light of the game', { concurrency: true }, () => {
  test('the light is where the mouse is, in every frame', async (t) => {
    const page = await open(t, site.url)
    await page.show('#game')
    await page.mouse.glide([900, 300], [940, 340], [940, 340, 400])
    await page.js(`(() => {
      let mouse
      window.behind = []
      addEventListener('pointermove', (e) => (mouse = e), true)
      const frame = new MessageChannel()
      frame.port1.onmessage = () => { const { x, y } = ${LIGHT}; if (mouse) behind.push(Math.hypot(mouse.clientX - x, mouse.clientY - y)) }
      const next = () => { frame.port2.postMessage(0); requestAnimationFrame(next) }
      next()
    })()`)
    await page.mouse.glide([1300, 600], [640, 180], [700, 640], [560, 400])
    const behind = await page.js('behind')
    assert.ok(behind.length > 30 && Math.max(...behind) < 2, `at most ${Math.max(...behind)} px behind in ${behind.length} frames`)
  })

  test('on the words the arrow is back and the light gone, and beside them it is the other way round', async (t) => {
    const page = await open(t, site.url)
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

  test('after a turn of the wheel the light comes back to the mouse', async (t) => {
    const page = await open(t, site.url)
    await page.show('#game')
    await page.mouse.glide([900, 300], [950, 420])
    assert.ok((await page.mouse.wheel(120)) > 60)
    await wait(500)
    assert.ok(near(await page.js(LIGHT), { x: 950, y: 420 }) < 2)
  })

  test('a finger pulls the light any way, by any part of it, and the page stays', async (t) => {
    const page = await open(t, site.url, { phone: true })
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

  test('a finger on its way past scrolls the page, on the light as beside it, and two zoom it', async (t) => {
    const page = await open(t, site.url, { phone: true })
    for (const [from, pull, how] of [[[0, 0], [0, -260], { ms: 120 }], [[0, 95], [0, -150], { rest: 130 }], [[-60, 210], [0, -150], { rest: 130 }]]) {
      await page.show('#game', 60)
      await page.finger.tap(200, 290)
      const { x, y } = await page.js(LIGHT)
      const scrolled = await page.finger.pull([x + from[0], y + from[1]], pull, how)
      assert.ok(scrolled > 60, `from ${from}, pulled ${pull}: ${scrolled} px`)
      assert.ok(Math.abs((await page.js(LIGHT)).y + scrolled - y) < 2, 'the light stayed on the street')
    }
    await page.show('#game', 60)
    await page.finger.spread(200, 290)
    assert.ok((await page.js('visualViewport.scale')) > 1.5)
  })
})
