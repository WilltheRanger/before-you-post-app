import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'
import { drawPhoto } from './server.mjs'

test('a clue pointed at in the list stands out on the photo and can still be read', async (t) => {
  const page = await open(t, '#/check?sample=screenshot&step=found')
  const MARK = `(() => {
    const box = [...document.querySelectorAll('.vt-stage [aria-hidden]')].find((e) => e.innerText === '2').firstElementChild
    const { backgroundColor: fill, boxShadow: lines } = getComputedStyle(box)
    return { fill, lines }
  })()`
  const before = await page.js(MARK)
  const { cx, cy } = await page.at('ol[aria-label=Clues] li:nth-child(2)')
  await page.mouse.glide([cx, cy])
  await page.until(`${MARK}.lines !== '${before.lines}'`)
  assert.equal((await page.js(MARK)).fill, before.fill)
})

test('a click on the words of the drop card opens the file window, also when the hand slips', async (t) => {
  const page = await open(t, '#/check')
  await page.js(`(() => {
    window.opened = 0
    document.querySelector('label input[type=file]').addEventListener('click', (e) => { opened++; e.preventDefault() })
  })()`)
  const { x, w, cy } = await page.at('label p')
  const clicks = [0, 5, 10, 15].flatMap((slip) => [0.2, 0.7].map((part) => [x + w * part, cy, slip]))
  for (const click of clicks) await page.mouse.click(...click)
  assert.equal(await page.js('opened'), clicks.length)
  assert.equal(await page.js('String(getSelection())'), '')
  await page.keys.press('Enter')
  assert.equal(await page.js('opened'), clicks.length + 1, 'the field has the focus, as after any click on it')
  // Firefox lets a click go by 3 px from where the press was, unless the press is prevented
  const press = `new MouseEvent('mousedown', { bubbles: true, cancelable: true })`
  assert.equal(await page.js(`document.querySelector('label p').dispatchEvent(${press})`), false)
})

test('of several files dropped at once the photo is taken', async (t) => {
  const page = await open(t, '#/check')
  await page.js(`(() => {
    const data = new DataTransfer()
    data.items.add(new File(['words'], 'note.txt', { type: 'text/plain' }))
    data.items.add(new File([Uint8Array.from(atob(${JSON.stringify(await page.js(drawPhoto(900, 1200)))}), (c) => c.charCodeAt())], 'photo.jpg', { type: 'image/jpeg' }))
    document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: data, bubbles: true, cancelable: true }))
  })()`)
  await page.until(`!!__at('Agree and fix')`)
})

test('a browser that hands out made-up pixels sends no photo and says why', async (t) => {
  const page = await open(t, '#/check')
  await page.js(`(() => {
    const { getImageData } = CanvasRenderingContext2D.prototype
    CanvasRenderingContext2D.prototype.getImageData = function (...where) {
      const read = getImageData.apply(this, where)
      read.data.forEach((_, i) => (read.data[i] = (i * 97) % 256))
      return read
    }
  })()`)
  await page.pick()
  await page.until(`!!__at('Agree and fix')`)
  await wait(800) // it is heard once it can be read
  const { cx, cy } = await page.at('Agree and fix')
  await page.mouse.click(cx, cy)
  await page.until(`document.querySelector('.vt-panel [role=alert]')?.innerText.includes('browser')`)
  assert.equal(await page.js(`server.asked.includes('/v1/fix')`), false)
})

test('the level’s knob is let go wherever the mouse is, and a pull may leave the pill on its way', async (t) => {
  const page = await open(t, '#/settings')
  const PILL = `document.querySelector('[role=radiogroup][aria-label="Privacy level"]')`
  // how wide the knob is, against the width of a level: a little less while it is pressed
  const KNOB = `(${PILL}.firstElementChild.getBoundingClientRect().width / ((${PILL}.getBoundingClientRect().width - 6) / 3))`
  await page.show('[role=radiogroup][aria-label="Privacy level"]', 300)
  const { x, w, cy } = await page.at('[role=radiogroup][aria-label="Privacy level"]')
  const at = (level) => x + (w * (level + 0.5)) / 3

  await page.mouse.glide([at(0), cy])
  await page.mouse.press()
  await page.until(`${KNOB} < 0.97`)
  await page.mouse.glide([at(0), cy + 80, 120])
  await page.mouse.release()
  await page.until(`${KNOB} > 0.999`, 3000)

  await page.mouse.glide([at(0), cy])
  await page.mouse.press()
  await page.mouse.glide([at(0) + 4, cy + 50, 80], [at(2), cy + 60, 250])
  assert.equal(await page.js(`getComputedStyle(${PILL}).cursor`), 'grabbing')
  await page.mouse.release()
  const picked = (level) => page.until(`${PILL}.querySelector('[aria-checked=true]').innerText === '${level}'`, 3000)
  await picked('Max')

  // with the whole page marked the browser would pull its words
  await page.js('getSelection().selectAllChildren(document.body)')
  await page.mouse.drag([at(2), cy], [at(0), cy])
  await picked('Normal')
})

test('a scroll that starts on “Hold to see original” shows nothing, and a hold moves nothing', async (t) => {
  const page = await open(t, '#/check?sample=porch&step=result', { phone: true, height: 664 })
  await page.js(`(() => {
    localStorage.setItem('byp-prefs', JSON.stringify({ screenSecurity: true, level: 'normal' }))
    dispatchEvent(new StorageEvent('storage', { key: 'byp-prefs' }))
    // the beat a finger waits, made longer: on a busy computer the scroll may take a while to begin
    window.soon = setTimeout
    window.setTimeout = (f, ms, ...more) => soon(f, ms === 120 ? 1500 : ms, ...more)
  })()`)
  const LABEL = `[...document.querySelectorAll('.vt-stage button')].find((b) => /original/.test(b.innerText))`
  await page.until(`!!${LABEL}`)
  const NOW = `[${LABEL}.ariaPressed, document.querySelector('ol[aria-label=Clues] li').lastElementChild.getBoundingClientRect().x]`
  const { cx, cy } = await page.at('Hold to see original')

  let scrolled
  const passing = await page.frames(NOW, async () => (scrolled = await page.finger.pull([cx, cy], [0, -80], { ms: 150 })))
  assert.ok(scrolled > 40, `scrolled ${scrolled} px`)
  assert.ok(passing.every(([shown]) => shown === 'false'))

  await page.js('scrollTo(0, 0); window.setTimeout = soon')
  await page.until(`__at('Hold to see original').cy === ${cy}`)
  // a thumb slides while it holds, the way the page could scroll
  const held = await page.frames(NOW, async () => (scrolled = await page.finger.pull([cx, cy], [0, -80], { rest: 250, ms: 800 })))
  const shown = held.flatMap(([on], i) => (on === 'true' ? [i] : []))
  assert.ok(shown.length > 10 && shown.at(-1) - shown[0] === shown.length - 1, 'the original comes once and stays while it is held')
  assert.equal(scrolled, 0)
  assert.equal(new Set(held.map(([, words]) => words)).size, 1, 'the words of the list stay where they are')
})

test('a phone’s Back closes the camera before it leaves the page', async (t) => {
  const page = await open(t, '#/check', { phone: true })
  await page.js(`navigator.mediaDevices.getUserMedia = async () => {
    const canvas = document.createElement('canvas')
    canvas.getContext('2d').fillRect(0, 0, 300, 150)
    return (window.film = canvas.captureStream())
  }`)
  const { cx, cy } = await page.at('Take a photo')
  await page.finger.tap(cx, cy)
  await page.until(`!!window.film && !!document.querySelector('video')`)
  await page.keys.press('Escape') // on a computer it asks what is open to close, as Back does on Android
  await page.until(`!document.querySelector('video') && !!__at('Take a photo')`, 3000)
  assert.equal(await page.js('film.getTracks()[0].readyState'), 'ended')
})

test('on a narrow phone the clues stay in place through the whole wait', async (t) => {
  const page = await open(t, '#/settings', { phone: true, width: 360, height: 640 })
  const BAR = `document.querySelector('.vt-panel [role=progressbar]')`
  const steps = await page.frames(
    `${BAR} && [${BAR}.getAttribute('aria-valuetext'), document.querySelector('ul[aria-label=Clues]').getBoundingClientRect().y + scrollY]`,
    async () => {
      await page.js(`location.hash = '#/check?sample=pass'`)
      await page.until(`!!${BAR}`)
      await page.until(`!${BAR}`, 15000)
    },
  )
  const waiting = steps.filter(Boolean)
  assert.ok(new Set(waiting.map(([step]) => step)).size === 4, 'all four steps were seen')
  assert.equal(new Set(waiting.map(([, top]) => top)).size, 1)
})
