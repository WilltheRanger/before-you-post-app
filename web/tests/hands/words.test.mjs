import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

/* The owner on the landing page, Dec 25: "some of them show text and info after I scroll so it forces me to scroll up again". */

/** Looks twenty times a second at every line that is whole in the window, and off its edges, and counts how often it could be read. */
const WATCH = `(() => {
  const lines = new Map()
  const clear = (e) => {
    let there = 1
    for (let part = e; part; part = part.parentElement) {
      const { opacity, visibility } = getComputedStyle(part)
      there *= visibility === 'hidden' ? 0 : +opacity
    }
    return there
  }
  setInterval(() => {
    for (const e of document.querySelectorAll('main :is(h2, h3, p, th, td, a, button, summary)')) {
      const { top, bottom, width } = e.getBoundingClientRect()
      if (width < 4 || top < innerHeight * 0.12 || bottom > innerHeight * 0.88 || e.closest('.sr-only') || !e.textContent.trim()) continue
      const line = lines.get(e) ?? lines.set(e, { looked: 0, read: 0 }).get(e)
      line.looked++
      if (clear(e) > 0.85) line.read++
    }
  }, 50)
  window.__lines = () => [...lines].map(([e, line]) => ({ words: e.innerText.slice(0, 50), ...line }))
})()`

for (const [who, how] of [
  ['the wheel', {}],
  ['the wheel in a low window', { height: 600 }],
  ['a finger', { phone: true }],
])
  test(`whoever scrolls down the landing page with ${who} can read each line while it passes`, async (t) => {
    const page = await open(t, '#/', how)
    await page.js(WATCH)
    if (!how.phone) await page.mouse.glide([1300, 300])
    for (let went = 1; went > 0; ) went = how.phone ? await page.finger.pull([360, 700], [0, -520], { ms: 260 }) : await page.mouse.wheel(480)
    assert.ok(await page.js(`scrollY + innerHeight > document.documentElement.scrollHeight - 4`), 'the end of the page')
    await wait(200)
    const lines = await page.js('__lines()')
    assert.ok(lines.length > 40, `${lines.length} lines`)
    // one that was there for less than a fifth of a second nobody could read anyway
    assert.deepEqual(lines.filter(({ looked, read }) => looked > 3 && read < looked * 0.85), [])
  })
