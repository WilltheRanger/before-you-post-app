import assert from 'node:assert/strict'
import { afterEach, beforeEach, test } from 'node:test'
import { keepTaps } from '../src/lib/tap.ts'

let locked, page, heard
beforeEach(() => {
  locked = true
  globalThis.document = { body: { hasAttribute: (name) => name === 'data-scroll-locked' && locked } }
  page = new EventTarget()
  keepTaps(page)
  heard = (type, ...touches) => {
    const e = Object.assign(new Event(type, { cancelable: true, bubbles: true }), { touches: touches.map(([clientX, clientY]) => ({ clientX, clientY })) })
    page.dispatchEvent(e)
    return !e.cancelBubble
  }
})
afterEach(() => delete globalThis.document)

test('the lock behind a sheet hears nothing of the roll of a tap', () => {
  assert.ok(heard('touchstart', [100, 200]))
  for (const [x, y] of [[100, 200], [100.4, 200], [101, 203], [106, 208]]) assert.equal(heard('touchmove', [x, y]), false, `${x}, ${y}`)
})

test('it hears of a finger that goes further, also once that comes back, and of two', () => {
  heard('touchstart', [100, 200])
  assert.ok(heard('touchmove', [100, 211]))
  assert.ok(heard('touchmove', [100, 201]))
  heard('touchstart', [100, 200])
  assert.equal(heard('touchmove', [100, 201]), false)
  heard('touchstart', [100, 200], [180, 200])
  assert.ok(heard('touchmove', [100, 201], [180, 200]))
})

test('on a page that is not locked every movement goes on', () => {
  locked = false
  heard('touchstart', [100, 200])
  assert.ok(heard('touchmove', [100, 200.5]))
})
