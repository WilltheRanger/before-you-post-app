import assert from 'node:assert/strict'
import test from 'node:test'
import { backTo, toHeading } from '../src/lib/heading.ts'

test('a new step gives the keyboard its heading, unless it is on something that is still there', (t) => {
  const body = {}
  const heading = { style: {}, focused: 0, focus: () => heading.focused++ }
  t.after(() => delete globalThis.document)
  globalThis.document = { body, activeElement: body, querySelector: (what) => (what === 'main h1' ? heading : null) }
  toHeading()
  assert.equal(heading.focused, 1)
  assert.equal(heading.tabIndex, -1) // or it can't take the focus at all
  document.activeElement = {} // a field, or a menu that is open
  toHeading()
  assert.equal(heading.focused, 1)
})

test('a dialog that closes gives the keyboard back to what opened it, or to the heading when that is gone', (t) => {
  const body = {}
  const heading = { style: {}, focus: () => (document.activeElement = heading) }
  t.after(() => delete globalThis.document)
  globalThis.document = { body, activeElement: body, querySelector: () => heading }
  const row = { focus: () => (document.activeElement = row) }
  backTo(row)
  assert.equal(document.activeElement, row)
  // the row went with what was deleted, or is switched off now: it can't take the focus
  for (const gone of [{ focus() {} }, null]) {
    document.activeElement = body
    backTo(gone)
    assert.equal(document.activeElement, heading)
  }
})
