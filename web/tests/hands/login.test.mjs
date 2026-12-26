import { test } from 'node:test'
import assert from 'node:assert/strict'
import { open } from './browser.mjs'

const EMAIL = 'input[type=email]'
const CODE = 'input[autocomplete="one-time-code"]'
const SEND = 'form button[type=submit]'
const value = (field) => `document.querySelector('${field}').value`
const says = (words) => `document.querySelector('form')?.innerText.includes('${words}')`
const press = async (page, what) => {
  const { cx, cy } = await page.at(what)
  await page.mouse.click(cx, cy)
}
/** As far as the six boxes, which have the keyboard then. */
const toCode = async (page) => {
  await press(page, EMAIL)
  await page.keys.type('ana@example.com')
  await page.keys.press('Enter')
  await page.until(`document.activeElement.matches('${CODE}')`)
}

test('after a wrong code the right one is typed over it, and goes in', async (t) => {
  const page = await open(t, '#/login', { server: { fails: { '/v1/login': 1 } } }) // no answer at all: a status that can't be
  await toCode(page)
  await page.keys.type('000000')
  await page.until(says('Check your connection'))
  await page.js('server.fails = {}')
  await page.keys.type('000000')
  await page.until(says('That code didn’t work'))
  await page.keys.press('Tab')
  await page.keys.press('Tab', { shift: true }) // the field gets the keyboard anew, as after a look into the mail
  await page.keys.type('123456')
  await page.until(`location.hash === '#/photos'`)
})

test('a press on a box of the code goes to that box, to take its digit out or to type over it', async (t) => {
  const page = await open(t, '#/login', { phone: true })
  const box = (n) => page.js(`(() => { const b = document.querySelectorAll('[data-input-otp-container] .tabular')[${n - 1}].getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2] })()`)
  await toCode(page)
  await page.keys.type('1934')
  await page.finger.tap(...(await box(2)))
  await page.keys.press('Backspace')
  await page.keys.type('234')
  assert.equal(await page.js(value(CODE)), '1234')
  await page.finger.tap(...(await box(6))) // nothing in it yet, nor in the one before it
  await page.keys.type('00')
  await page.until(says('That code didn’t work'))
  await page.mouse.click(...(await box(5)))
  await page.keys.type('56')
  await page.until(`location.hash === '#/photos'`)
})

test('the keyboard stays on a button at work, and goes on in the field it was for', async (t) => {
  const page = await open(t, '#/login')
  await toCode(page)
  await page.keys.press('Tab')
  await page.keys.press('Tab')
  const on = await page.frames(`document.activeElement.matches('${CODE}') ? 'the boxes' : document.activeElement.innerText`, async () => {
    await page.keys.press('Enter')
    await page.until(`document.querySelector('form [role=status]')?.innerText === 'New code sent' && __seen.at(-1) === 'the boxes'`)
  })
  assert.deepEqual([...new Set(on)], ['Send a new code', 'the boxes'])
  assert.equal(await page.js(`document.activeElement.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', repeat: true, bubbles: true, cancelable: true }))`), false) // held down it counts once
  assert.equal(await page.js(`!!document.querySelector('[data-sonner-toast]')`), false) // it would lie on the boxes
  await page.keys.type('1')
  await press(page, SEND) // it's off
  await page.keys.type('2')
  assert.equal(await page.js(value(CODE)), '12')
  await press(page, 'Use another email')
  await page.keys.type('bea@example.com')
  assert.equal(await page.js(value(EMAIL)), 'bea@example.com')
})

test('what is said under the field leaves the button under the hand', async (t) => {
  const page = await open(t, '#/login')
  const { cx, cy } = await page.at(SEND)
  await press(page, EMAIL)
  await page.keys.type('ana@exa')
  await page.mouse.click(cx, cy)
  await page.until(says('Enter an email like'))
  await page.keys.type('mple.com')
  await page.js(`server.fails['/v1/login/code'] = 1`) // no answer at all: a status that can't be
  for (const times of [1, 2]) {
    await page.mouse.click(cx, cy)
    await page.until(`server.asked.filter((path) => path === '/v1/login/code').length === ${times}`)
    await page.until(says('Check your connection'))
  }
})

test('a new code that is asked for too soon is a minute away, and after that minute an hour', async (t) => {
  const page = await open(t, '#/login')
  await toCode(page)
  await page.js(`server.fails['/v1/login/code'] = 429`)
  await press(page, 'Send a new code')
  await page.until(says('Wait a minute'))
  await page.js('Date.now = ((now) => () => now() + 60_000)(Date.now)')
  await press(page, 'Send a new code')
  await page.until(says('Wait an hour'))
})

test('a page that is loaded again while the mail is read opens at the code', async (t) => {
  const page = await open(t, '#/login', { phone: true })
  const again = async () => {
    await page.js('window.old = true; void setTimeout(() => location.reload())')
    await page.until(`!window.old && performance.now() > 600 && !!document.querySelector('form')`) // the new page, not the one that is about to go
  }
  await toCode(page)
  await again()
  await page.until(`document.querySelector('main').innerText.includes('ana@example.com')`)
  await page.until(`document.activeElement.matches('${CODE}')`)
  // and it still knows that a new code is only a minute away
  await page.js(`server.fails['/v1/login/code'] = 429`)
  await page.at('Send a new code').then(({ cx, cy }) => page.finger.tap(cx, cy))
  await page.until(says('Wait a minute'))
  await page.js(`delete server.fails['/v1/login/code']`)
  // another email instead: that is remembered too
  await page.at('Use another email').then(({ cx, cy }) => page.finger.tap(cx, cy))
  await page.until(`!!document.querySelector('${EMAIL}')`)
  await again()
  await page.until(`!!document.querySelector('${EMAIL}')`)
  await toCode(page)
  await again()
  await page.until(`document.activeElement.matches('${CODE}')`)
  await page.keys.type('123456')
  await page.until(`location.hash === '#/photos'`)
  assert.equal(await page.js(`sessionStorage.getItem('byp-asked')`), null)
})

test('Back leaves the page from every step, also after a look at the other form', async (t) => {
  const page = await open(t)
  await press(page, 'Log in')
  await page.until(says('Email me a code'))
  await press(page, 'Create an account')
  await page.until(says('I’m 18 or older'))
  await press(page, 'Log in')
  await page.until(`!${says('I’m 18 or older')}`)
  await toCode(page)
  await page.js('history.back()')
  await page.until(`!!document.querySelector('#game')`)
})

test('a click on the words of the 18+ box ticks it, also when the hand slips', async (t) => {
  const page = await open(t, '#/signup')
  const { x, cy } = await page.at('I’m 18 or older')
  for (const ticked of ['true', 'false', 'true', 'false']) {
    await page.mouse.click(x + 60, cy, 8)
    assert.equal(await page.js(`document.querySelector('[role=checkbox]').ariaChecked`), ticked)
  }
})
