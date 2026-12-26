import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

/** Counts what happens to a button instead of letting it happen: presses, how often the mouse comes to it, what eases. */
const count = (page, words) =>
  page.js(`(() => {
    const button = [...document.querySelectorAll('button, a')].find((e) => e.innerText.trim() === ${JSON.stringify(words)})
    window.met = { presses: 0, visits: 0, eased: [] }
    button.addEventListener('pointerenter', () => met.visits++)
    button.addEventListener('transitionend', (e) => met.eased.push(e.propertyName))
    button.addEventListener('click', (e) => { met.presses++; e.preventDefault(); e.stopPropagation() })
  })()`)

test('a press counts while a new theme opens, and the next one opens from there', async (t) => {
  const page = await open(t, '#/settings')
  // a circle that takes its time, so that a slow computer still presses while it opens
  await page.js(`document.head.append(Object.assign(document.createElement('style'), { textContent: '::view-transition-new(root) { animation-duration: 20s !important }' }))`)
  const press = async (words) => {
    const { cx, cy } = await page.at(words)
    await page.mouse.click(cx, cy)
    return cx
  }
  const shows = (theme) => page.until(`(document.documentElement.dataset.theme ?? 'light') === '${theme}'`)
  await press('Dark')
  await shows('dark')
  await press('Keep originals off screen')
  await page.until(`document.querySelector('[role=switch]').ariaChecked === 'true'`)
  await press('Light')
  await shows('light')
  const x = await press('Dark')
  await shows('dark')
  assert.ok(Math.abs((await page.js(`parseFloat(document.documentElement.style.getPropertyValue('--swap-x'))`)) - x) < 1)
})

test('whoever goes on tapping where the menu button was closes the menu', async (t) => {
  const page = await open(t, '#/', { phone: true })
  const menu = `!!document.querySelector('[role=dialog]')`
  const { cx, cy } = await page.at('Open menu')
  await page.finger.tap(cx, cy)
  await page.until(menu)
  for (let i = 0; i < 8 && (await page.js(menu)); i++) await page.finger.tap(cx, cy)
  assert.equal(await page.js(menu), false)
})

test('whoever goes on tapping agrees to nothing and deletes nothing', async (t) => {
  const page = await open(t, '#/settings', { phone: true, saved: 1 })
  await page.js(`window.taps = []; addEventListener('touchstart', (e) => taps.push(e.timeStamp))`)
  const asked = () => page.js(`server.asked.filter((path) => path !== '/healthz')`)
  // `down`: how far down the button lies on the one that comes
  const goOn = async (button, down, comes) => {
    await wait(800)
    const { cx, y, h } = await page.at(button)
    await page.js('taps.length = server.asked.length = 0')
    for (let i = 0; i < 5 && !(await asked()).length; i++) await page.finger.tap(cx, y + h * down)
    const pause = await page.js('Math.max(...taps.map((ms, i) => ms - (taps[i - 1] ?? ms)))')
    if (pause > 650) return t.skip(`a tap ${Math.round(pause)} ms after the last one counts, as it should`)
    assert.deepEqual([await asked(), await page.under(cx, y + h * down)], [[], comes])
  }
  await page.js('scrollTo(0, 1e6)')
  await goOn('Delete account', 0.8, 'Delete account') // the red one of the question
  assert.ok(await page.js(`!!document.querySelector('[role=alertdialog]')`))
  await page.keys.press('Escape')

  await page.js(`navigator.mediaDevices.getUserMedia = async () => {
    const canvas = document.createElement('canvas')
    const c = canvas.getContext('2d')
    setInterval(() => c.fillRect(0, 0, 300, 150), 50)
    return canvas.captureStream()
  }`)
  await page.js(`location.hash = '#/check'`)
  await page.until(`!!__at('Take a photo')`)
  await wait(800)
  const { cx, cy } = await page.at('Take a photo')
  await page.finger.tap(cx, cy)
  await page.until(`[...document.querySelectorAll('button')].some((e) => e.innerText === 'Take photo' && !e.disabled)`)
  await goOn('Take photo', 0.3, 'Agree and fix')
})

test('a second tap deletes nothing before its question can be read, wherever it lands', async (t) => {
  const page = await open(t, '#/settings', { phone: true, saved: 1 })
  await page.js('scrollTo(0, 1e6)')
  await page.hold('button') // the wait before it hears a press, so that a slow computer taps in time
  const { x, cy } = await page.at('Delete account')
  await page.finger.tap(x + 20, cy)
  await page.until(`!!document.querySelector('[role=alertdialog]')`)
  const red = await page.at('[role=alertdialog] button:last-child')
  const at = [red.x + red.w - 20, red.cy]
  assert.ok(at[0] - x > 100, 'too near to the first tap')
  const deleted = async () => {
    await wait(300)
    return page.js(`server.asked.includes('/v1/account/delete')`)
  }
  const tap = async () => {
    await page.finger.tap(...at)
    return deleted()
  }
  assert.equal(await tap(), false)
  // a slow one comes down before the button hears, and lifts when it does
  await page.finger.play([0, 'touchStart', at])
  await page.js(`document.getElementById('hold').textContent = 'button { animation: none !important }'`)
  await page.finger.play([0, 'touchEnd'])
  assert.equal(await deleted(), false)
  await wait(700)
  await page.hold()
  await page.until(`!document.getAnimations().some((a) => a.playState === 'running')`)
  assert.equal(await tap(), true)
})

test('a button eases, keeps still under a mouse on its edge, and can be pressed there', async (t) => {
  const page = await open(t, '#/login')
  const { x, y, w, h, cx, cy } = await page.at('Email me a code')
  await page.mouse.glide([cx, y + h + 40])
  await count(page, 'Email me a code')
  await page.mouse.glide([cx, y + h - 0.5])
  await wait(500)
  assert.equal(await page.js('met.visits'), 1)
  const press = async (x, y) => {
    await page.mouse.glide([x, y, 60])
    await wait(200)
    await page.mouse.press()
    await wait(200)
    await page.mouse.release()
    return page.js('met.presses')
  }
  assert.deepEqual([await press(cx, y + h - 0.5), await press(x + 0.5, cy), await press(x + w - 0.5, cy)], [1, 2, 3])
  assert.equal(await press(x + w + 2, cy), 3, 'beside it')
  await page.until(`met.eased.includes('scale') && met.eased.includes('translate')`)
})

test('a link that looks like a button is still pressed when the hand slips, and only where it is', async (t) => {
  const page = await open(t, '#/login')
  await count(page, 'Close')
  const { cx, cy } = await page.at('Close')
  await page.mouse.click(cx - 6, cy, 12)
  assert.equal(await page.js('met.presses'), 1)
  assert.equal(await page.under(cx, cy), 'Close')
  assert.notEqual(await page.under(cx, cy + 300), 'Close')
})

test('whoever goes on tapping where “Show me one” was stays in the game', async (t) => {
  const page = await open(t, '#/', { phone: true, still: true })
  const tap = async (what) => {
    await page.js(`[...document.querySelectorAll('#game :is(a, button)')].find((e) => e.innerText === '${what}').scrollIntoView({ block: 'center', behavior: 'instant' })`)
    await wait(100)
    const { cx, cy } = await page.at(what === 'Fix a photo' ? '#game a' : what)
    await page.finger.tap(cx, cy)
  }
  for (let n = 1; n <= 4; n++) {
    await tap('Show me one')
    await page.until(`document.querySelector('#game').innerText.includes('Clues found: ${n} of 4')`)
  }
  await page.hold('#game a, #game button') // the wait before they hear a press, so that a slow computer taps in time
  await page.until(`!!__at('Next photo')`, 12000)
  const heading = `document.querySelector('main h1').innerText`
  const landing = await page.js(heading)
  await tap('Fix a photo')
  await tap('Next photo')
  assert.deepEqual(await page.js(`[${heading}, !!__at('Next photo')]`), [landing, true])
  await page.hold()
  await wait(800)
  await tap('Fix a photo')
  await page.until(`${heading}.startsWith('Fix a photo')`)
})

for (const [on, how] of [['a laptop', {}], ['a phone', { phone: true }], ['a phone with less motion', { phone: true, still: true }]])
  test(`nothing lies over a button or a link of the landing page, on ${on}`, async (t) => {
    const page = await open(t, '#/', how)
    // each one in the middle of the window, and what a press would reach in its middle and near its edges
    const covered = await page.js(`(async () => {
      const covered = []
      const all = () => [...document.querySelectorAll('header :is(a, button), main :is(a, button, summary), footer :is(a, button)')]
        .filter((e) => e.getClientRects().length && !e.closest('.find-photo')) // the game's photo takes the taps itself
      for (let i = 0; i < all().length; i++) {
        const e = all()[i]
        if (!e.closest('header')) e.scrollIntoView({ block: 'center', behavior: 'instant' })
        await new Promise((done) => setTimeout(done, 60))
        const b = e.getBoundingClientRect()
        for (const [x, y] of [[0.5, 0.5], [0.1, 0.5], [0.9, 0.5], [0.5, 0.15], [0.5, 0.85]]) {
          const over = document.elementFromPoint(b.x + b.width * x, b.y + b.height * y)
          if (!e.contains(over)) covered.push((e.innerText || e.ariaLabel) + ' lies under ' + (over?.className || over?.tagName))
        }
      }
      return [all().length > 15, ...new Set(covered)]
    })()`)
    assert.deepEqual(covered, [true])
  })

test('every button shows the hand, and the level that can be pulled its own', async (t) => {
  const page = await open(t, '#/settings', { saved: 1 })
  const buttons = await page.js(`[...document.querySelectorAll('button')].map((e) => [e.innerText || e.ariaLabel || e.role, getComputedStyle(e).cursor])`)
  assert.ok(buttons.length > 9)
  for (const [name, cursor] of buttons) assert.equal(cursor, name === 'Normal' ? 'grab' : 'pointer', name)
})

test('the words of the level stay readable while its knob travels', async (t) => {
  const page = await open(t, '#/settings', { dark: true })
  await page.js(`(window.pale = (color) => {
    const c = new OffscreenCanvas(1, 1).getContext('2d')
    c.fillStyle = color
    c.fillRect(0, 0, 1, 1)
    return c.getImageData(0, 0, 1, 1).data[1]
  }, 1)`)
  const { cx, cy } = await page.at('Max')
  const words = `Math.min(...[...document.querySelectorAll('[role=radiogroup] [role=radio]')].map((b) => pale(getComputedStyle(b).color)))`
  const least = Math.min(...(await page.frames(words, async () => {
    await page.mouse.click(cx, cy)
    await wait(600)
  })))
  assert.ok(await page.js(`[...document.querySelectorAll('[role=radiogroup] [aria-checked=true]')].some((e) => e.innerText === 'Max')`))
  assert.ok(least > 150, `a word was as dark as ${least} on the dark page`)
})

test('the keyboard is never under a bar that stays put, on the way down and back', async (t) => {
  const page = await open(t, '#/photos', { width: 640, height: 400, saved: 5 })
  await page.js(`document.querySelector('main ul button').focus()`)
  await page.keys.press('Enter')
  await page.until(`!!__at('Download')`)
  for (const shift of [false, true])
    for (let i = 0; i < 9; i++) {
      await page.keys.press('Tab', { shift })
      const [name, seen] = await page.js(`(() => {
        const e = document.activeElement
        const b = e.getBoundingClientRect()
        return [e.innerText || e.ariaLabel, e.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2))]
      })()`)
      assert.ok(seen, `${shift ? 'back' : 'down'} to "${name}"`)
    }
})
