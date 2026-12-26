import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open } from './browser.mjs'

const ANSWER = '#/check?sample=porch&step=result'
const PHOTO = '[aria-label="Compare original and fixed photo"]' // what the divider is dragged by
// the line itself, as a screen reader hears it rounded: its middle in the window, and its place in percent
const LINE = `document.querySelector('${PHOTO}').parentElement.querySelector(':scope > span[aria-hidden]')`
const X = `(() => { const b = ${LINE}.getBoundingClientRect(); return b.x + b.width / 2 })()`
const AT = `parseFloat(${LINE}.style.left)`

test('the divider is under the hand in every frame, and the keys take it by whole percents', async (t) => {
  const page = await open(t, ANSWER, { still: true })
  const { cx, cy } = await page.at('[role=slider]')
  await page.mouse.glide([cx, cy])
  // how far the line is from the hand in what each frame is about to paint
  await page.js(`(() => {
    window.off = []
    addEventListener('pointermove', (e) => (window.hand = e.clientX), true)
    const look = () => {
      if (window.hand) queueMicrotask(() => off.push(Math.abs(${X} - hand)))
      requestAnimationFrame(look)
    }
    look()
  })()`)
  await page.mouse.press()
  await page.mouse.glide([cx - 60, cy, 1200], [cx - 300, cy, 300])
  await page.mouse.release()
  const off = await page.js('Math.max(...off)')
  assert.ok(off < 1, `up to ${off} px away`)
  await page.mouse.click(cx + 100, cy + 150)
  assert.ok(Math.abs((await page.js(X)) - cx - 100) < 1, 'a press elsewhere brings it there')
  const next = Math.ceil(await page.js(AT)) - 1
  const keyed = []
  for (const key of ['ArrowLeft', 'ArrowLeft', 'PageUp']) {
    await page.keys.press(key)
    keyed.push(await page.js(AT))
  }
  assert.deepEqual(keyed, [next, next - 1, next + 9])
})

test('two fingers zoom the photo, one then looks around in it, and the divider stays', async (t) => {
  const page = await open(t, ANSWER, { phone: true, still: true })
  const was = await page.js(AT)
  const { cx, cy } = await page.at(PHOTO)
  await page.finger.spread(cx - 30, cy - 90)
  assert.equal(await page.js(AT), was)
  await page.until('visualViewport.scale > 1.5')
  const [scale, left] = await page.js('[visualViewport.scale, visualViewport.offsetLeft]')
  const [from, by] = left > 195 - 195 / scale ? [115, 160] : [275, -160] // towards the side with more of the photo left
  await page.finger.pull([from / scale, 420 / scale], [by / scale, 0]) // Chrome counts these in the page's pixels
  assert.ok(Math.abs((await page.js('visualViewport.offsetLeft')) - left) > 80 / scale, 'the view moved')
  assert.equal(await page.js(AT), was)
})

test('a finger that scrolls past, or stops the gliding page, leaves the divider, and a tap brings it', async (t) => {
  const page = await open(t, ANSWER, { phone: true, still: true })
  await page.js(`void (document.querySelector('main').style.paddingBottom = '2000px')`) // longer, so that a flick glides for a while
  let was = await page.js(AT)
  assert.ok((await page.finger.pull([330, 480], [0, -150])) > 60)
  assert.equal(await page.js(AT), was, 'it scrolled past')

  // px per ms, as the page went when a finger last came down on the photo
  await page.js(`(() => {
    let [y, at, speed] = [0, 0, 0]
    addEventListener('scroll', () => ([y, at, speed] = [scrollY, performance.now(), Math.abs(scrollY - y) / (performance.now() - at)]))
    addEventListener('pointerdown', (e) => (window.stopped = e.target.closest('${PHOTO}') && performance.now() - at < 60 ? speed : 0), true)
  })()`)
  const foot = `document.querySelector('${PHOTO}').getBoundingClientRect().bottom`
  // again if the page had come to rest by then
  for (let i = 0; i < 8 && !((await page.js('window.stopped')) > 0.2); i++) {
    await page.show(PHOTO, -1100)
    was = await page.js(AT)
    await page.finger.pull([330, 200], [0, 320], { ms: 110 })
    for (let j = 0; j < 100 && (await page.js(foot)) < 260; j++);
    await page.finger.tap(330, 160)
  }
  if ((await page.js('stopped')) > 0.2) assert.equal(await page.js(AT), was, 'it stopped the page')
  else t.diagnostic('This computer was too slow to put a finger on the photo of a gliding page')

  await page.show(PHOTO, 64)
  await page.finger.pull([350, 480], [-310, 0], { ms: 100 })
  await page.finger.tap(200, 480) // Chrome makes no click for it so soon after
  assert.ok(Math.abs((await page.js(X)) - 200) < 2, 'it tapped')
})

const HERO = '[data-hero-photo]'
const SHARE = `parseFloat(document.querySelector('${HERO} > [style*="left:"]').style.left)` // of the photo, before the line

test('the first screen shows the photo before and after by itself, and rests between the clues', async (t) => {
  const page = await open(t)
  const places = await page.frames(SHARE, () => page.until(`${SHARE} === 54`, 20000))
  assert.equal(places[0], 100) // before
  assert.ok(places.includes(0), 'the whole photo after')
  const across = places.slice(0, places.indexOf(0) + 1)
  assert.ok(across.every((x, i) => !i || x <= across[i - 1]), 'it never turns back on its way across')
})

for (const [on, how] of [['a mouse', {}], ['a finger', { phone: true }]])
  test(`${on} on the first screen's photo takes the line along at once, and it stays there`, async (t) => {
    const page = await open(t, '#/', how)
    await page.until(`!!document.querySelector('${HERO} [role=slider]')`)
    const { x, y, w, h } = await page.at(HERO)
    const [from, to] = [[x + w * 0.8, y + h * 0.4], [x + w * 0.3, y + h * 0.4]]
    if (how.phone) await page.finger.pull(from, [to[0] - from[0], 0], { ms: 300 })
    else await page.mouse.drag(from, to)
    const there = await page.js(SHARE)
    assert.ok(Math.abs(there - 30) < 3, `it is at ${there} %`)
    await new Promise((done) => setTimeout(done, 3500)) // longer than the clues stand by themselves
    assert.equal(await page.js(SHARE), there)
  })

test('with less motion the line on the first screen stands between the clues from the start', async (t) => {
  const page = await open(t, '#/', { still: true })
  const places = await page.frames(SHARE, () => new Promise((done) => setTimeout(done, 3500)))
  assert.deepEqual([...new Set(places)], [54])
  await page.until(`!!document.querySelector('${HERO} [role=slider]')`)
  await page.js(`document.querySelector('${HERO} [role=slider]').focus()`)
  await page.keys.press('ArrowRight')
  assert.equal(await page.js(SHARE), 55)
})

test('nothing beside the line on the first screen is ever cut in half', async (t) => {
  const page = await open(t, '#/', { phone: true, still: true })
  await page.until(`!!document.querySelector('${HERO} [role=slider]')`)
  await page.js(`document.querySelector('${HERO} [role=slider]').focus()`)
  // what can be read at each place, and what of it reaches over the photo's edge or the line
  const look = `(() => {
    const photo = document.querySelector('${HERO}').getBoundingClientRect()
    const line = photo.x + (photo.width * ${SHARE}) / 100
    const seen = [...document.querySelectorAll('${HERO} [data-tag], ${HERO} [data-whole]')].filter((e) => getComputedStyle(e).opacity !== '0')
    return seen.map((e) => {
      const { left, right } = e.getBoundingClientRect()
      return { says: e.textContent, cut: left < photo.left || right > photo.right || (left < line && right > line) }
    })
  })()`
  await page.keys.press('Home')
  const said = new Set()
  for (let place = 0; place <= 100; place += 10) {
    await new Promise((done) => setTimeout(done, 250)) // they go in 160 ms
    const names = await page.js(look)
    assert.deepEqual(names.filter((n) => n.cut), [], `at ${place} %`)
    names.forEach((n) => said.add(n.says))
    await page.keys.press('PageUp')
  }
  assert.deepEqual([...said].sort(), ['After', 'Before', 'House number', 'Made-up name', 'Made-up number', 'Skyline', 'Street sign', 'Trees'])
})
