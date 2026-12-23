import assert from 'node:assert/strict'
import test from 'node:test'
import { toHeading } from '../src/lib/heading.ts'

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
