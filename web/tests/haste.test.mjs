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

test('whoever goes on pressing gets through to what has come', () => {
  const [open, close] = [{}, {}]
  let page = [open]
  const isHasty = hasty(() => page)
  const press = (target, timeStamp) => isHasty({ target, timeStamp, clientX: 340, clientY: 40 })
  assert.equal(press(open, 1000), false)
  page = [close]
  assert.deepEqual([1400, 1800, 2200].map((ms) => press(close, ms)), [true, true, false])
})

test('what a dialog covers isn’t there either, so closing it twice presses nothing underneath', (t) => {
  let covered = true
  const openMenu = { closest: (selector) => (selector === '[data-aria-hidden]' && covered ? {} : null) }
  const closeMenu = { closest: () => null }
  let page = [openMenu, closeMenu]
  const hear = {}
  globalThis.document = { querySelectorAll: () => page }
  globalThis.addEventListener = (type, listener) => (hear[type] = listener)
  t.after(() => {
    delete globalThis.document
    delete globalThis.addEventListener
  })
  ignoreHaste()
  const press = (target, timeStamp) => {
    let counts = true
    const event = { target, timeStamp, clientX: 340, clientY: 40, preventDefault() {}, stopImmediatePropagation: () => (counts = false) }
    hear.pointerdown({ ...event, type: 'pointerdown' })
    return counts
  }
  assert.equal(press(closeMenu, 1000), true)
  covered = false
  page = [openMenu]
  assert.equal(press(openMenu, 1150), false)
  assert.equal(press(openMenu, 2000), true)
  assert.equal(press(openMenu, 2150), true) // was there for the first one
})
