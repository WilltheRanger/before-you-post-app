import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

const ROW = 'ul[aria-label="Your saved photos"]'
const small = (n) => `${ROW} li:nth-child(${n}) button`
const HASH = 'location.hash'

/** Where something is, once it is there: a page's code can come late. */
async function found(page, what) {
  await page.until(`!!__at(${JSON.stringify(what)})`)
  return page.at(what)
}

/** The saved photos with the first one open, once it and the small ones are there. */
async function opened(t, options) {
  const page = await open(t, '#/photos', options)
  const { cx, cy } = await found(page, 'main li button')
  await (options.phone ? page.finger.tap : page.mouse.click)(cx, cy)
  await page.until(`document.querySelectorAll('[role=dialog] img').length === ${options.saved + 1}`)
  return page
}

/** Some people tap everything twice. */
const tapTwice = (page, x, y) => Promise.all([page.finger.tap(x, y), wait(200).then(() => page.finger.tap(x, y))])

for (const phone of [false, true])
  test(`from saved photo to saved photo the row and the buttons stay, and the next one is there at once${phone ? ', on a small phone too' : ''}`, async (t) => {
    // one of every shape, and one that needs a second line
    const page = await opened(t, { saved: 6, server: { still: 2 }, ...(phone ? { phone, width: 375, height: 553 } : { width: 1280 }) })
    // everything the page shows on the way, also what is gone before it is painted
    await page.js(`(() => {
      const dialog = document.querySelector('[role=dialog]')
      const place = (e) => { const b = e?.getBoundingClientRect(); return b ? [b.x, b.y].map(Math.round) : 'gone' }
      const button = (words) => [...dialog.querySelectorAll('a, button:enabled')].find((e) => e.innerText.startsWith(words))
      const look = () => seen.add(JSON.stringify({ photo: !!dialog.querySelector('[role=img] img'), download: place(button('Download')), delete: place(button('Delete')), row: place(dialog.querySelector('ul')) }))
      window.seen = new Set()
      look()
      new MutationObserver(look).observe(dialog, { subtree: true, childList: true, attributes: true })
    })()`)
    for (let n = 2; n <= 6; n++) {
      const { cx, cy } = await page.at(small(n))
      await (phone ? page.finger.tap : page.mouse.click)(cx, cy)
      await page.until(`${HASH}.endsWith('p${n - 1}')`)
    }
    const [first, ...others] = await page.js('[...seen]')
    assert.match(first, /"photo":true,"download":\[/)
    assert.deepEqual(others, [], `at first it was ${first}`)
  })

test('a saved photo has one address wherever it is shown, and none once it is deleted or the page left', async (t) => {
  const page = await opened(t, { saved: 4 })
  const addresses = await page.js(`[...new Set([...document.images].map((i) => i.src).filter((src) => src.startsWith('blob:')))]`)
  assert.equal(addresses.length, 4)
  const alive = () => page.js(`Promise.all(${JSON.stringify(addresses)}.map((src) => new Promise((done) => Object.assign(new Image(), { onload: () => done(true), onerror: () => done(false), src }))))`)
  assert.deepEqual(await alive(), [true, true, true, true])
  for (const words of ['Delete from your account', 'Delete photo']) {
    await page.until(`!!__at('${words}') && !document.getAnimations().some((a) => a.playState === 'running')`)
    const { cx, cy } = await page.at(words)
    await page.mouse.click(cx, cy)
  }
  await page.until(`${HASH} === '#/photos' && document.querySelectorAll('main li').length === 3`)
  assert.deepEqual(await alive(), [false, true, true, true])
  const files = await page.js(`new Promise((done) => (indexedDB.open('byp-saved-photos').onsuccess = (e) => (e.target.result.transaction('photos').objectStore('photos').getAllKeys().onsuccess = (e) => done(e.target.result))))`)
  assert.deepEqual(files, ['p1', 'p2', 'p3'])
  await page.js(`location.hash = '#/'`)
  await page.until(`!!document.getElementById('game')`)
  assert.deepEqual(await alive(), [false, false, false, false])
})

test('on a phone each tap along the small photos counts, the row keeps its place, and a photo tapped twice stays open', async (t) => {
  const page = await opened(t, { phone: true, saved: 14 })
  const row = await page.at(ROW)
  // quick taps on the next one, which is always whole in sight
  for (let n = 2; n <= 9; n++) {
    const { cx, cy } = await page.at(small(n))
    await page.finger.tap(cx, cy)
    await page.until(`${HASH}.endsWith('p${n - 1}')`)
    assert.equal((await page.at(ROW)).y, row.y, `with photo ${n}`)
  }
  for (let i = 0; i < 2; i++) await page.keys.press('ArrowLeft')
  // with 7 in the middle the end of the row cuts 10 off: once that is open, 13 lies under the finger
  const { x, cy } = await page.at(small(10))
  await tapTwice(page, x + 15, cy)
  assert.equal(await page.js(HASH), '#/photos?photo=p9')
  assert.equal(Math.round((await page.at(small(13))).x), Math.round(x))
  await page.finger.tap(x + 15, cy) // whoever goes on means it
  await page.until(`${HASH}.endsWith('p12')`)
})

test('the wheel moves the row of small photos, and the arrow keys keep the open one in its middle', async (t) => {
  const page = await opened(t, { saved: 18 })
  const row = await page.at(ROW)
  const left = `document.querySelector('${ROW}').scrollLeft`
  await page.mouse.glide([row.cx, row.cy])
  await page.mouse.wheel(240)
  await page.until(`${left} > 235`)
  assert.equal(await page.js(HASH), '#/photos?photo=p0')
  const { cx, cy } = await page.at(small(8))
  await page.mouse.click(cx, cy)
  await page.until(`${HASH}.endsWith('p7')`)
  // a quick turn of the wheel, and a click on what it has brought under the still hand
  const turned = page.mouse.wheel(120)
  await page.until(`${left} > 355`)
  await page.mouse.click(cx, cy)
  await turned
  await page.until(`${HASH}.endsWith('p9')`)
  // now the keyboard is in the row
  for (const [key, n] of [['ArrowRight', 11], ['ArrowRight', 12], ['ArrowLeft', 11], ['ArrowLeft', 10]]) {
    await page.keys.press(key)
    await page.until(`${HASH}.endsWith('p${n - 1}')`)
    await wait(300)
    const off = (await page.at(small(n))).cx - row.cx
    assert.ok(Math.abs(off) < 2, `photo ${n} is ${off} px off the middle`)
  }
})

test('a tap beside the account menu only closes it, also a double one, and a scroll that starts on the circle opens nothing', async (t) => {
  const page = await open(t, '#/photos', { phone: true, saved: 8 })
  const MENU = `!!document.querySelector('[role=menu]')`
  const circle = await found(page, '[aria-label^="Account"]')
  await page.finger.tap(circle.cx, circle.cy)
  await page.until(MENU)
  await tapTwice(page, 60, 420)
  await page.until(`!${MENU}`)
  assert.equal(await page.js(HASH), '#/photos')
  await wait(800)
  await page.finger.tap(60, 420) // and the next one counts
  await page.until(`${HASH}.includes('photo=')`)
  await page.keys.press('Escape')
  await page.until(`!document.querySelector('[role=dialog]')`)
  await page.js(`scrollTo({ top: 400, behavior: 'instant' })`)
  const scrolled = await page.finger.pull([circle.cx, circle.cy], [0, 180])
  assert.ok(scrolled < -100, `it scrolled ${scrolled} px`)
  assert.equal(await page.js(MENU), false)
})

test('in the settings a focused row shows its whole ring, and a click that slips counts', async (t) => {
  const page = await open(t, '#/settings', { saved: 3 })
  const rings = {}
  for (let i = 0; i < 40 && !('Delete account' in rings); i++) {
    await page.keys.press('Tab')
    // how far the ring of a row goes over the edge of its card, which cuts it off
    const [name, over] = await page.js(`(() => {
      const e = document.activeElement, card = e.closest('main .overflow-hidden')?.getBoundingClientRect(), row = e.getBoundingClientRect(), s = getComputedStyle(e)
      const out = parseFloat(s.outlineOffset) + parseFloat(s.outlineWidth)
      return [e.innerText.split('\\n')[0], card ? Math.max(card.left - row.left, row.right - card.right, card.top - row.top, row.bottom - card.bottom) + out : null]
    })()`)
    if (/^(Saved photos|Log out|Delete)/.test(name) && over !== null) rings[name] = over
  }
  assert.deepEqual(Object.keys(rings), ['Saved photos', 'Log out', 'Delete all saved photos', 'Delete account'])
  for (const [name, over] of Object.entries(rings)) assert.ok(over <= 0, `${name}: ${over} px of its ring are cut off`)
  // on the words beside the switch, sliding 8 px while the button is down
  const on = `document.querySelector('[role=switch]').ariaChecked`
  const was = await page.js(on)
  const { cx, cy } = await page.at('label[for$="-guard"] span + span')
  await page.mouse.click(cx, cy, 8)
  await page.until(`${on} !== '${was}'`)
})
