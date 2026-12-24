import assert from 'node:assert/strict'
import test from 'node:test'
import { hasty, ignoreHaste } from '../src/lib/haste.ts'

test('a hasty second press counts on what was there for the first, and never on what has just come', () => {
  const [fix, close, thumb] = [{}, {}, {}]
  let page = [fix, thumb]
  const isHasty = hasty(() => page)
  const press = (target, timeStamp, clientX = 100, clientY = 20) => isHasty({ target, timeStamp, clientX, clientY })
  assert.equal(press(fix, 1000), false)
  page = [close, thumb] // the first press has opened another page, with something else in the same place
  assert.equal(press(close, 1150), true)
  assert.equal(press(close, 1750), true) // and a third one, from somebody who isn't quick
  assert.equal(press(thumb, 1900), false) // was there all along: a slider's handle, taken after a press beside it
  assert.equal(press(close, 2700), false) // time enough to have seen what is there now

  assert.equal(press(fix, 5000), false)
  assert.equal(press(close, 5150, 400), false) // somewhere else on the page
})

test('whoever goes on pressing gets through to the X of a menu, but not to a button of the page or of a question', () => {
  const goOn = (role) => {
    const [opens, comes] = [{}, { closest: (selector) => (selector === `[role=${role}]` ? {} : null) }]
    let page = [opens]
    const isHasty = hasty(() => page)
    const press = (target, timeStamp) => isHasty({ target, timeStamp, clientX: 340, clientY: 40 })
    assert.equal(press(opens, 1000), false)
    page = [comes]
    return [1400, 1800, 2200, 2600].map((ms) => press(comes, ms))
  }
  assert.deepEqual(goOn('dialog'), [true, true, false, false])
  assert.deepEqual(goOn('main'), [true, true, true, true]) // "Agree and fix"
  assert.deepEqual(goOn('alertdialog'), [true, true, true, true]) // "Delete photo"
})

/** The page's own listeners. `send` tells whether an event gets past them. */
function listen(t, page) {
  const hear = {}
  // `late` is on what doesn't hear presses yet
  const late = (e) => ({ animationName: 'hear-late', effect: { target: e }, set currentTime(ms) { e.late.push(ms) } })
  globalThis.document = { querySelectorAll: page, getAnimations: () => [{ animationName: 'caret-blink' }, ...page().filter((e) => e.late).map(late)] }
  globalThis.addEventListener = (type, listener) => (hear[type] = listener)
  t.after(() => {
    delete globalThis.document
    delete globalThis.addEventListener
  })
  ignoreHaste()
  return (type, more) => {
    let counts = true
    hear[type]({ type, clientX: 340, clientY: 40, detail: 1, preventDefault: () => (counts = false), stopImmediatePropagation() {}, ...more })
    return counts
  }
}

test('what a dialog covers isn’t there either, so closing it twice presses nothing underneath', (t) => {
  let covered = true
  const openMenu = { closest: (selector) => (selector === '[data-aria-hidden]' && covered ? {} : null) }
  const closeMenu = { closest: () => null }
  let page = [openMenu, closeMenu]
  const send = listen(t, () => page)
  const press = (target, timeStamp) => send('pointerdown', { target, timeStamp })
  assert.equal(press(closeMenu, 1000), true)
  covered = false
  page = [openMenu]
  assert.equal(press(openMenu, 1150), false)
  assert.equal(press(openMenu, 2000), true)
  assert.equal(press(openMenu, 2150), true) // was there for the first one
})

test('a finger that came down before something came doesn’t press it when it lifts', (t) => {
  const [shutter, agree] = [{ closest: () => null }, { closest: () => null }]
  let page = [shutter]
  const send = listen(t, () => page)
  assert.equal(send('pointerdown', { target: shutter, timeStamp: 1000 }), true)
  page = [agree]
  assert.deepEqual(['mousedown', 'mouseup', 'click'].map((type) => send(type, { target: agree, timeStamp: 1080 })), [false, false, false])
  assert.equal(send('click', { target: agree, timeStamp: 1200, detail: 0 }), true) // a key
})

test('a finger that came down before a button heard it makes that wait anew, and doesn’t press it when it lifts', (t) => {
  const step = { closest: () => null }
  const agree = { closest: () => null, contains: (e) => e === agree, late: [] }
  const send = listen(t, () => [step, agree])
  const lift = (timeStamp) => ['mousedown', 'mouseup', 'click'].map((type) => send(type, { target: agree, timeStamp }))
  assert.equal(send('pointerdown', { target: step, timeStamp: 1000 }), true)
  assert.deepEqual(agree.late, [0])
  delete agree.late
  assert.deepEqual(lift(2100), [false, false, false])
  assert.equal(send('pointerdown', { target: agree, timeStamp: 2900 }), true)
  assert.deepEqual(lift(2980), [true, true, true])
})

test('a field that has just come takes a quick tap', (t) => {
  const [save, email] = [{ closest: () => null }, { closest: (selector) => (selector === ':read-write' ? {} : null) }]
  let page = [save]
  const send = listen(t, () => page)
  assert.equal(send('pointerdown', { target: save, timeStamp: 1000 }), true)
  page = [email]
  assert.deepEqual(['pointerdown', 'mousedown', 'click'].map((type) => send(type, { target: email, timeStamp: 1600 })), [true, true, true])
})

test('a tap beside a sheet counts, though that ground is marked like what the sheet covers', (t) => {
  const beside = { closest: () => ({}) }
  const send = listen(t, () => [beside])
  assert.deepEqual(['pointerdown', 'mousedown', 'click'].map((type) => send(type, { target: beside, timeStamp: 1000 })), [true, true, true])
})

test('Enter held down is one press', (t) => {
  const send = listen(t, () => [])
  assert.deepEqual([false, true, true].map((repeat) => send('keydown', { key: 'Enter', repeat })), [true, false, false])
  assert.equal(send('keydown', { key: 'ArrowRight', repeat: true }), true)
})
