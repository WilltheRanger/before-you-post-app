import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

// from the top of the landing page down
const PICTURES = ['[data-hero-photo]', '[aria-labelledby=why-title] > div:last-child', '.find-photo', '#how li > :first-child', 'img[alt^="A white board"]']

test('a pull at any picture of the landing page takes no photo along and marks no words', async (t) => {
  const page = await open(t)
  await page.js(`addEventListener('dragstart', (e) => (window.taken = e.target.tagName), true)`)
  for (const picture of PICTURES) {
    await page.show(picture, 120)
    const { from, to, on } = await page.js(`(() => {
      const b = document.querySelector('${picture}').getBoundingClientRect()
      const [top, foot] = [Math.max(100, b.top), Math.min(innerHeight, b.bottom)]
      const at = (x, y) => [b.left + b.width * x, top + (foot - top) * y]
      const from = at(0.8, 0.45)
      return { from, to: at(0.6, 0.55), on: !!document.elementFromPoint(...from)?.closest('${picture}') }
    })()`)
    assert.ok(on, `${picture} isn't there`)
    await page.mouse.drag(from, to)
    assert.deepEqual(await page.js(`[window.taken ?? 'nothing', String(getSelection())]`), ['nothing', ''], picture)
  }
})

test('the row of photos stands still out of sight, and goes on evenly spaced', async (t) => {
  const page = await open(t)
  const row = `document.getAnimations().filter((a) => a.animationName?.startsWith('tgh-o'))`
  const all = (state) => `(${row}.length > 0 && ${row}.every((a) => a.playState === '${state}' && !a.pending))`
  const where = `${row}.map((a) => a.currentTime)`
  await page.until(all('paused'))
  for (let i = 0; i < 3; i++) {
    await page.show('#why-title', 200)
    await page.until(all('running'))
    await page.js(`scrollTo({ top: document.body.scrollHeight, behavior: 'instant' })`)
    await page.until(all('paused'))
    const there = await page.js(where)
    await wait(200)
    assert.deepEqual(await page.js(where), there)
  }
  const photos = await page.js(where)
  assert.ok(photos.length > 2 && Math.max(...photos) - Math.min(...photos) < 1, photos.join(', '))
})

// what stands on the first screen's photo and can be seen: the names, "Before" and "After"
const SEEN = `[...document.querySelectorAll('[data-hero-photo] span')]
  .filter((e) => !e.children.length && e.textContent && +getComputedStyle(e).opacity === 1 && !e.closest('[style*="opacity: 0"]'))
  .map((e) => ({ name: e.textContent, ...e.getBoundingClientRect().toJSON() }))`

for (const [width, height] of [[320, 568], [390, 844], [1440, 812]])
  test(`at ${width} px no name on the first screen's photo covers another, and the line cuts none`, async (t) => {
    const page = await open(t, '#/', { phone: width < 700, width, height, still: true })
    await page.show('[data-hero-photo]', 0)
    await page.until(`${SEEN}.length >= ${width < 340 ? 4 : 5}`) // the number's own name has no room on the smallest phone
    const names = await page.js(SEEN)
    const line = await page.js(`(() => { const b = document.querySelector('[data-hero-photo] [role=slider]').getBoundingClientRect(); return b.x + b.width / 2 })()`)
    for (const a of names) {
      assert.ok(a.left >= 0 && a.right <= width, `${a.name} leaves the window`)
      assert.ok(a.right < line || a.left > line, `the line runs through ${a.name}`)
      for (const b of names) assert.ok(a === b || a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top, `${a.name} lies on ${b.name}`)
    }
  })
