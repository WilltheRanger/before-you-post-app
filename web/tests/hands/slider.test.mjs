import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

const ANSWER = '#/check?sample=porch&step=result'
const PHOTO = '[aria-label="Compare original and fixed photo"]' // what the divider is dragged by
const PASS = '[aria-labelledby="again-title"] .overflow-hidden' // the boarding pass of "Checked again after the fix"
const THERE = `!!document.querySelector('${PHOTO}')` // on the landing page it comes once the pass is close
// the line itself, as a screen reader hears it rounded: its middle in the window, and its place in percent
const LINE = `document.querySelector('${PHOTO}').parentElement.querySelector(':scope > span[aria-hidden]')`
const X = `(() => { const b = ${LINE}.getBoundingClientRect(); return b.x + b.width / 2 })()`
const AT = `parseFloat(${LINE}.style.left)`
// the pass's seven strokes, and how many are drawn
const STROKES = `[...document.querySelectorAll('[aria-labelledby="again-title"] mask line')]`
const DRAWN = `${STROKES}.filter((l) => l.style.strokeDashoffset === '0').length`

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
  const page = await open(t, '#/', { phone: true, still: true })
  await page.show(PASS, 100)
  await page.until(THERE)
  let was = await page.js(AT)
  assert.ok((await page.finger.pull([330, 480], [0, -150])) > 60)
  assert.equal(await page.js(AT), was, 'it scrolled past')

  // px per ms, as the page went when a finger last came down on the photo
  await page.js(`(() => {
    let [y, at, speed] = [0, 0, 0]
    addEventListener('scroll', () => ([y, at, speed] = [scrollY, performance.now(), Math.abs(scrollY - y) / (performance.now() - at)]))
    addEventListener('pointerdown', (e) => (window.stopped = e.target.closest('${PHOTO}') && performance.now() - at < 60 ? speed : 0), true)
  })()`)
  const top = `document.querySelector('${PASS}').getBoundingClientRect().top`
  // again if the page had come to rest by then
  for (let i = 0; i < 8 && !((await page.js('window.stopped')) > 0.2); i++) {
    await page.show(PASS, 1100)
    was = await page.js(AT)
    await page.finger.pull([330, 640], [0, -320], { ms: 110 })
    for (let j = 0; j < 100 && (await page.js(top)) > 300; j++);
    await page.finger.tap(330, 480)
  }
  if ((await page.js('stopped')) > 0.2) assert.equal(await page.js(AT), was, 'it stopped the page')
  else t.diagnostic('This computer was too slow to put a finger on the photo of a gliding page')

  await page.show(PASS, 100)
  await page.finger.pull([350, 480], [-310, 0], { ms: 100 })
  await page.finger.tap(200, 480) // Chrome makes no click for it so soon after
  assert.ok(Math.abs((await page.js(X)) - 200) < 2, 'it tapped')
})

test('a thumb on the boarding pass that scrolls it into view sees its clues marked one by one', async (t) => {
  const page = await open(t, '#/', { phone: true })
  await page.show(PASS, 640)
  await page.until(THERE)
  await page.js(`(() => {
    window.marked = []
    const look = new MutationObserver(() => marked.push([${DRAWN}, ${AT}]))
    for (const l of ${STROKES}) look.observe(l, { attributes: true })
  })()`)
  await page.finger.pull([280, 760], [0, -400])
  await page.until(`${DRAWN} === 7`)
  // the route has two lines, and the divider waits at the right edge
  assert.deepEqual(await page.js('marked'), [[1, 100], [3, 100], [5, 100], [6, 100], [7, 100]])
})

test('the fixed pass is fetched before the divider uncovers it', async (t) => {
  const page = await open(t)
  await page.show(PASS, 60)
  await page.until(`${DRAWN} > 2`)
  assert.ok(await page.js(`performance.getEntriesByType('resource').some((e) => e.name.includes('pass-fixed'))`))
})

test('the first key ends the marking and shows the line it moves', async (t) => {
  const page = await open(t)
  await page.show(PASS, 60)
  await page.until(`${DRAWN} > 0 && ${THERE}`)
  await page.js(`document.querySelector('${PHOTO} [role=slider]').focus()`)
  await page.keys.press('ArrowLeft')
  assert.deepEqual(await page.js(`[${DRAWN}, ${AT}]`), [7, 99])
  await page.until(`getComputedStyle(${LINE}).opacity === '1'`)
})

for (const still of [false, true])
  test(`when the phone is turned, a divider nobody has moved keeps its place in the picture${still ? ', with less motion too' : ''}`, async (t) => {
    const page = await open(t, '#/', { phone: true, still })
    await page.show(PASS, 100)
    await page.until(`${THERE} && ${AT} === 42`, 12000)
    await wait(200) // the last of the glide
    const crop = `document.querySelector('[aria-labelledby="again-title"] svg:has(mask)').getAttribute('viewBox')`
    const place = `(([x, , w]) => x + (w * ${AT}) / 100)(${crop}.split(' ').map(Number))` // in the photo's own pixels
    const turn = async (shape) => {
      const was = await page.js(crop)
      await page.js(`(document.querySelector('${PASS}').style.aspectRatio = '${shape}', 0)`)
      await page.until(`${crop} !== '${was}'`)
    }
    const was = await page.js(place)
    for (const shape of ['844 / 366', '4 / 5']) {
      await turn(shape)
      assert.ok(Math.abs((await page.js(place)) - was) < 10, `${shape}: ${await page.js(place)}, and it was ${was}`)
    }
    await page.finger.tap(300, 400)
    const moved = await page.js(AT)
    await turn('844 / 366')
    assert.equal(await page.js(AT), moved, 'one that was moved stays')
  })
