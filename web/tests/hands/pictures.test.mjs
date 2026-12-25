import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

const picture = (name) => `[role=img][aria-label="${name}"]`
// the magnifiers that can be seen, how clear each is and how far its middle is from the mouse, and whether there is an arrow
const MOUSE = `(() => {
  const { x, y } = window.mouse
  const lenses = [...document.querySelectorAll('.rounded-full.bg-no-repeat')].map((lens) => {
    const b = lens.getBoundingClientRect()
    return { clear: +getComputedStyle(lens).opacity, off: Math.hypot(b.x + b.width / 2 - x, b.y + b.height / 2 - y) }
  })
  return { lenses: lenses.filter((l) => l.clear), arrow: getComputedStyle(document.elementFromPoint(x, y)).cursor !== 'none' }
})()`

/** The page with a still mouse, one of the six pictures that came in under it, every frame of that, and where the picture is. */
async function magnify(t, name) {
  const page = await open(t)
  await page.js(`addEventListener('pointermove', (e) => (window.mouse = { x: e.clientX, y: e.clientY }), true)`)
  const { cx, h } = await page.at(picture(name))
  await page.mouse.glide([cx, 240 + h / 2])
  const there = `+getComputedStyle(document.querySelector('${picture(name)}').closest('[data-reveal]')).opacity`
  const coming = await page.frames(`({ ...${MOUSE}, there: ${there} })`, async () => {
    await page.show(picture(name), 240)
    await page.until(`${MOUSE}.lenses.some((l) => l.clear === 1)`)
  })
  return { page, at: await page.at(picture(name)), coming }
}

test('in every frame the magnifier is at the mouse, or the arrow is, also while the pictures come in or the page scrolls', async (t) => {
  const { page, at, coming } = await magnify(t, 'House number, original')
  const going = await page.frames(MOUSE, async () => {
    await page.mouse.glide([at.x - 50, at.cy], [at.cx, at.cy], [at.cx + 120, at.cy + 40])
    await page.mouse.wheel(60)
    await page.mouse.wheel(-60)
    await page.mouse.wheel(600) // the pictures go past
    await page.until(`!${MOUSE}.lenses.length`)
  })
  const frames = [...coming, ...going]
  const off = Math.max(...frames.flatMap(({ lenses }) => lenses.map((l) => l.off)))
  assert.ok(going.length > 60 && off < 2, `up to ${off} px off in ${frames.length} frames`)
  const neither = frames.filter(({ lenses, arrow }) => !arrow && !lenses.some((l) => l.clear > 0.4))
  assert.equal(neither.length, 0, `${neither.length} of ${frames.length} frames with neither`)
  const early = coming.filter(({ lenses, there }) => lenses.length && there < 1)
  assert.equal(early.length, 0, `${early.length} of ${coming.length} frames with a magnifier before the pictures`)
})

test('from one picture to the next, and along the gap between them, there is one clear magnifier', async (t) => {
  const { page, at } = await magnify(t, 'House number, original')
  const [right, below] = [await page.at(picture('House number, fixed')), await page.at(picture('Skyline, original'))]
  const gap = (at.x + at.w + right.x) / 2
  const frames = await page.frames(MOUSE, () => page.mouse.glide([right.x + 60, at.cy], [gap, at.cy], [gap, below.cy, 600], [at.cx, below.cy], [at.cx, at.cy]))
  const broken = frames.filter(({ lenses, arrow }) => lenses.length !== 1 || lenses[0].clear < 1 || arrow)
  assert.ok(frames.length > 60 && !broken.length, `${broken.length} of ${frames.length} frames without`)
})

test("at a photo's edge the magnifier is full, and the names of the pictures lie on top of it", async (t) => {
  const { page, at } = await magnify(t, 'Street signs, original')
  await page.mouse.glide([at.x + 2, at.cy])
  const shows = await page.js(`(() => {
    window.lens = [...document.querySelectorAll('.rounded-full.bg-no-repeat')].find((l) => +getComputedStyle(l).opacity)
    const { backgroundPositionX: from, backgroundSize: whole } = getComputedStyle(lens)
    return { from: parseFloat(from), to: parseFloat(from) + parseFloat(whole), size: lens.offsetWidth }
  })()`)
  assert.ok(shows.from <= 0 && shows.to >= shows.size, JSON.stringify(shows))
  const { x, y } = await page.js(`(window.words = [...document.querySelectorAll('span[aria-hidden]')].find((s) => s.textContent === 'Street signs')).getBoundingClientRect().toJSON()`)
  await page.mouse.glide([x + 30, y + 12])
  // the mouse goes through both, so for a moment it doesn't, and the upper one is found
  const top = await page.js(`(() => {
    for (const e of [words, lens]) e.style.pointerEvents = 'auto'
    return document.elementFromPoint(mouse.x, mouse.y).textContent
  })()`)
  assert.equal(top, 'Street signs')
})

test('a pull at the white board or at the phones takes no photo along and marks no words', async (t) => {
  const page = await open(t)
  await page.js(`addEventListener('dragstart', (e) => (window.taken = e.target.tagName), true)`)
  const board = 'img[alt^="A white board"]'
  await page.show(board, 120)
  await page.until(`document.querySelector('${board}').complete`)
  const { x, y, w, h } = await page.at(board)
  await page.mouse.drag([x + w * 0.8, y + h * 0.3], [x + w * 0.6, y + h * 0.6])
  const [one, other] = ['[aria-label="Ride app screenshot, original"]', '[aria-label="Ride app screenshot, fixed"]']
  await page.show(one, 120)
  const [from, to] = [await page.at(one), await page.at(other)]
  await page.mouse.drag([from.cx, from.cy], [to.cx, to.cy])
  assert.deepEqual(await page.js(`[window.taken ?? 'nothing', String(getSelection())]`), ['nothing', ''])
})

test('the row of photos and the sky stand still out of sight, and go on evenly spaced', async (t) => {
  const page = await open(t)
  const [row, sky] = ['tgh-o', 'band-drift'].map((name) => `document.getAnimations().filter((a) => a.animationName?.startsWith('${name}'))`)
  const all = (what, state) => `(${what}.length > 0 && ${what}.every((a) => a.playState === '${state}' && !a.pending))`
  const where = `[...${row}, ...${sky}].map((a) => a.currentTime)`
  await page.until(`${all(row, 'paused')} && ${all(sky, 'running')}`)
  for (let i = 0; i < 3; i++) {
    await page.show('#why-title', 200)
    await page.until(all(row, 'running'))
    await page.js(`scrollTo({ top: document.body.scrollHeight, behavior: 'instant' })`)
    await page.until(`${all(row, 'paused')} && ${all(sky, 'paused')}`)
    const there = await page.js(where)
    await wait(200)
    assert.deepEqual(await page.js(where), there)
  }
  await page.show('body')
  await page.until(all(sky, 'running'))
  const photos = await page.js(`${row}.map((a) => a.currentTime)`)
  assert.ok(photos.length > 2 && Math.max(...photos) - Math.min(...photos) < 1, photos.join(', '))
})

test("on the smallest phone no name on the hero's photo covers another", async (t) => {
  const page = await open(t, '#/', { phone: true, width: 320, height: 568 })
  await page.show('[data-hero-photo]', 90)
  await page.until(`(window.names = [...document.querySelectorAll('[data-hero-photo] [data-whole]')].filter((e) => e.textContent !== 'Swapped').map((e) => ({ name: e.textContent, ...e.getBoundingClientRect().toJSON() }))).length === 4`, 9000)
  const names = await page.js('names')
  for (const a of names) for (const b of names) assert.ok(a === b || a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top, `${a.name} lies on ${b.name}`)
})

test('a phone that is turned and turned back shows both screenshots whole', async (t) => {
  const page = await open(t, '#/', { phone: true })
  const right = (what) => `Math.max(...[...document.querySelectorAll('#screenshots ${what}')].map((e) => e.getBoundingClientRect().right))`
  await page.show('#screenshots')
  await page.turn(844, 390)
  await page.until(`${right('[role=group]')} > 600`) // they have grown
  await page.turn(390, 844)
  await page.until(`${right(':is(h2, p, [role=group])')} <= 390`)
})
