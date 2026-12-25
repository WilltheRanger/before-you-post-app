import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open, wait } from './browser.mjs'

const SHEET = `document.querySelector('[role=dialog], [role=alertdialog]')`
const TITLE = `${SHEET}?.querySelector('h2').innerText`
const STILL = `${SHEET}?.getAnimations().every((a) => a.playState === 'finished')`
const FIELD = `${SHEET}?.querySelector('input')`

// whether the message can be seen, once it has come. Beside an open sheet nothing can be pressed, so its place is asked for as if it could be
const MESSAGE = `(() => {
  const message = document.querySelector('[data-sonner-toast]')
  if (!message) return null
  if (getComputedStyle(message).opacity !== '1') return undefined
  message.style.pointerEvents = 'auto'
  const { x, y, width, height } = message.getBoundingClientRect()
  return message.contains(document.elementFromPoint(x + width / 2, y + height / 2))
})()`

// with Enter, so it doesn't matter whether a step is still sliding in
const press = async (page, words) => {
  const button = `[...document.querySelectorAll('button')].find((b) => b.innerText.trim().startsWith('${words}'))`
  await page.until(`!!${button}`, 15000)
  await page.js(`${button}.focus()`)
  await page.keys.press('Enter')
}

/** The answer for a photo of one's own. `before` runs in the page first. */
const answer = async (t, { server, ...options }, before = '') => {
  const page = await open(t, '#/check', { server: { pace: 20, ...server }, ...options })
  await page.js(before)
  await page.pick()
  await press(page, 'Agree and fix')
  await page.until(`!!__at('What left this device')`, 15000)
  return page
}

/** The save sheet, on the code that was sent to an email. */
const askForCode = async (page) => {
  await press(page, 'Save to your account')
  await page.until(STILL)
  await page.js(`${FIELD}.focus()`)
  await page.keys.type('ana@example.com')
  await page.keys.press('Enter')
  await page.until(`${TITLE} === 'Check your email'`)
}

test('pressed beside, the save sheet slides out and keeps the code, and after a log in it starts afresh', async (t) => {
  const page = await answer(t, { phone: true })
  const beside = async () => {
    await page.finger.tap(195, 120)
    await page.until(`!${SHEET}`)
  }
  await askForCode(page)
  await page.keys.type('12')
  const seen = await page.frames(`${SHEET}?.getBoundingClientRect().y ?? 0`, beside)
  assert.ok(Math.max(...seen) > 800, `last seen at ${Math.max(...seen)} of 844`)
  await press(page, 'Save to your account')
  await page.until(STILL)
  assert.equal(await page.js(`${FIELD}.value`), '12')

  // closed while the server is looking at the code: they are logged in, and later out again
  await page.js('server.wait = 1500')
  await page.keys.type('3456')
  await beside()
  await page.until(`!!localStorage.getItem('byp-session')`)
  await page.js(`(localStorage.removeItem('byp-session'), dispatchEvent(new StorageEvent('storage', { key: null })))`)
  await press(page, 'Save to your account')
  await page.until(STILL)
  assert.deepEqual(await page.js(`[${TITLE}, ${FIELD}.value]`), ['Log in to save this photo', ''])

  // left open until the end, it saves the photo, and a screen reader hears that while the sheet slides out
  await beside()
  await page.js('server.wait = 0')
  await askForCode(page)
  await page.keys.type('123456')
  const SAVED = `[...document.querySelectorAll('[role=status]')].find((line) => line.innerText.startsWith('Saved'))`
  await page.until(`!!${SAVED}`)
  assert.ok(await page.js(`!${SAVED}.closest('[aria-hidden=true]')`), 'the sheet hides it from screen readers')
})

test('in a low window the arrows scroll an open sheet, which takes the message down, and Back closes it', async (t) => {
  const page = await answer(t, { width: 640, height: 300 })
  await page.js('history.back()')
  await page.until(`${MESSAGE} === true`)
  await press(page, 'What left this device')
  await page.until(`${STILL} && ${MESSAGE} === null`)
  for (let i = 0; i < 4; i++) await page.keys.press('ArrowDown')
  await page.until(`${SHEET}.querySelector('.overflow-y-auto').scrollTop > 20`)
  await page.js('history.back()')
  await page.until(`!${SHEET}`)
})

const SHARES = `Object.assign(navigator, { canShare: () => true, share: async () => {} })`

// a browser that can't share, and a server without accounts: there are no quiet buttons under the answer
const BARE = `Object.assign(navigator, { canShare: undefined })`

for (const [ends, button, accounts = true] of [['passed', 'Share fixed photo'], ['failed', 'Share anyway'], ['failed', 'Download anyway', false]])
  test(`a message on a phone lies on no word of an answer that ${ends}, and on no button${accounts ? '' : ', without the quiet ones too'}`, async (t) => {
    const page = await answer(t, { phone: true, height: 664, server: { answer: ends, accounts } }, accounts ? SHARES : BARE)
    await press(page, button)
    await page.until(`${MESSAGE} === true`)
    await wait(400) // it eases to its place
    const covered = await page.js(`(() => {
      const at = (e) => e.getBoundingClientRect()
      const message = at(document.querySelector('[data-sonner-toast]'))
      const under = (b) => b.top < message.bottom && b.bottom > message.top && b.left < message.right && b.right > message.left
      return [...document.querySelectorAll('main h1, main h1 + p, main [data-corner], main button')].filter((e) => under(at(e))).map((e) => e.innerText || e.ariaLabel)
    })()`)
    assert.deepEqual(covered, [])
  })

test('a tap doesn’t hold a message, a finger on it scrolls the page, and a wipe to the right removes it', async (t) => {
  const page = await answer(t, { phone: true, height: 664 }, SHARES)
  await press(page, 'Share fixed photo')
  await page.until(`${MESSAGE} === true`)
  const at = await page.at('[data-sonner-toast]')
  await page.finger.tap(at.cx, at.cy)
  assert.equal(await page.js(`document.querySelector('[data-sonner-toast]').dataset.expanded`), 'false')
  const scrolled = await page.finger.pull([at.cx, at.cy], [0, -200], { ms: 260 })
  assert.ok(scrolled > 150, `scrolled ${scrolled} px`)
  assert.equal(await page.js(MESSAGE), true)
  // it has made way for "Download", which came with the page
  await wait(400)
  const { cx, cy } = await page.at('[data-sonner-toast]')
  await page.finger.pull([cx, cy], [160, 0], { ms: 200 })
  await page.until(`${MESSAGE} === null`, 1500)
})

test('that a photo couldn’t be saved is said once, and no longer when it is', async (t) => {
  const page = await answer(t, { email: 'ana@example.com' }, `(window.open = indexedDB.open.bind(indexedDB), indexedDB.open = () => { throw new Error('full') })`)
  const said = `[...document.querySelectorAll('[data-sonner-toast][data-removed=false]')].filter((e) => e.innerText.startsWith('We couldn’t save')).length`
  for (let i = 0; i < 3; i++) {
    await press(page, 'Save to your account')
    await page.until(`${said} > 0`)
    await wait(300)
  }
  assert.equal(await page.js(said), 1)
  await page.js('indexedDB.open = window.open')
  await press(page, 'Save to your account')
  await page.until(`!!__at('View') && ${said} === 0`)
})

test('a login that ran out in an open tab is asked for again by the first press', async (t) => {
  const page = await answer(t, { email: 'ana@example.com' })
  await page.js('Date.now = ((now) => () => now() + 2 * 3600e3)(Date.now)')
  await press(page, 'Save to your account')
  await page.until(`${TITLE} === 'Log in to save this photo'`)
})

test('the save sheet stands on a phone’s keyboard, as tall as its step, and goes down with it', async (t) => {
  // a keyboard, played: while a field has the focus it covers 336 px, and the view is shifted by 100, as on an iPhone
  const page = await answer(t, { phone: true, server: { known: false } }, `(() => {
    const view = new EventTarget()
    let keyboard = 0
    Object.defineProperties(view, { width: { get: () => innerWidth }, height: { get: () => innerHeight - keyboard }, offsetTop: { get: () => keyboard && 100 }, scale: { value: 1 } })
    Object.defineProperty(window, 'visualViewport', { value: view })
    const move = () => setTimeout(() => {
      keyboard = document.activeElement.matches('input:not([type=checkbox])') ? 336 : 0
      view.dispatchEvent(new Event('resize'))
    }, 100)
    addEventListener('focusin', move)
    addEventListener('focusout', move)
  })()`)
  // how far the keyboard reaches up, how much of the sheet is hidden or empty, and the gap under it
  const FIT = `(() => {
    const view = visualViewport, sheet = ${SHEET}, { height, bottom } = sheet.getBoundingClientRect(), was = sheet.style.cssText
    sheet.style.cssText += '; height: auto; max-height: none'
    const needs = sheet.getBoundingClientRect().height
    sheet.style.cssText = was
    return [innerHeight - view.height, needs - height, view.offsetTop + view.height - bottom].map(Math.round).join()
  })()`
  await askForCode(page)
  await page.until(`${FIT} === '336,0,0'`, 3000)
  await page.keys.type('123456')
  await page.until(`${TITLE} === 'Create your account'`)
  await page.until(`${FIT} === '0,0,0'`, 3000)
})

test('in a window that gets narrower or wider, and in a sheet that is opened again, somebody types on where they were', async (t) => {
  const page = await answer(t, {}, `(() => {
    const ask = matchMedia.bind(window)
    const wide = Object.assign(new EventTarget(), { matches: true })
    window.matchMedia = (what) => (what === '(min-width: 768px)' ? wide : ask(what))
    window.widen = (matches) => Object.assign(wide, { matches }).dispatchEvent(new Event('change'))
  })()`)
  const widen = async (wide) => {
    await page.js(`widen(${wide})`)
    await page.until(`!!${SHEET}?.matches('[data-vaul-drawer]') === ${!wide}`)
    await wait(300) // Radix gives the focus back a moment later
  }
  await press(page, 'Save to your account')
  await page.until(STILL)
  await page.keys.type('ana@')
  await widen(false)
  await page.keys.type('exam')
  await widen(true)
  await page.keys.type('ple')
  await page.keys.press('Escape')
  await press(page, 'Save to your account')
  await page.until(STILL)
  await page.keys.type('.com')
  assert.equal(await page.js(`${FIELD}.value`), 'ana@example.com')
  await page.keys.press('Enter')
  await page.until(`${TITLE} === 'Check your email'`)
  await page.keys.type('1')
  await widen(false)
  await page.keys.type('2')
  await page.keys.press('Escape')
  await page.keys.type('3456') // on its way out the sheet takes no more keys
  await page.until(`!${SHEET}`)
  await widen(true)
  await press(page, 'Save to your account')
  await page.until(STILL)
  await page.keys.type('3')
  assert.equal(await page.js(`${FIELD}.value`), '123')
  await page.keys.press('Tab')
  assert.equal(await page.js('document.activeElement.innerText'), 'Use another email')
  await page.keys.press('Escape')
  await page.until(`!${SHEET}`)
  assert.equal(await page.js('document.activeElement.innerText.trim()'), 'Save to your account')
  // on the code too it takes down what the page was saying
  await page.js('history.back()')
  await page.until(`${MESSAGE} === true`)
  await press(page, 'Save to your account')
  await page.until(`${STILL} && ${MESSAGE} === null`, 1500)
})

test('the question before a deletion fits a low window, and says that it is deleting', async (t) => {
  const page = await open(t, '#/settings', { width: 320, height: 256, saved: 5, server: { wait: 1500 } })
  await press(page, 'Delete all')
  await page.until(STILL)
  const top = await page.js(`${SHEET}.getBoundingClientRect().y`)
  assert.ok(top >= 0, `it begins at ${top}`)
  await page.keys.press('Escape')
  await page.until(`!${SHEET}`)
  await press(page, 'Delete account')
  await page.until(STILL)
  await page.keys.press('Tab')
  await page.keys.press('Enter')
  await page.until(`document.activeElement.innerText === 'Deleting…'`, 1000)
  await page.keys.press('Enter')
  await page.until(`!${SHEET}`)
  assert.equal(await page.js(`server.asked.filter((path) => path === '/v1/account/delete').length`), 1)
})
