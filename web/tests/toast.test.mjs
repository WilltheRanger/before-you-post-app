import assert from 'node:assert/strict'
import test from 'node:test'
import { components } from './render.mjs'

/* The page while a message is asked for: a window 900 px tall, and where the label in the photo's corner begins. */
const placed = []
function during(ask, { wide = true, label } = {}) {
  const style = { setProperty: (...set) => placed.push(set), removeProperty: (name) => placed.push([name]) }
  const querySelector = () => label && { getBoundingClientRect: () => ({ top: label }) }
  Object.assign(globalThis, { document: { documentElement: { style }, querySelector }, matchMedia: () => ({ matches: wide }), innerHeight: 900 })
  ask()
  delete globalThis.document // what shows the messages puts its styles into a page it finds
}

test('a message waits for the code that shows it, and one that was taken back meanwhile never shows', async (t) => {
  globalThis.requestAnimationFrame ??= (then) => setTimeout(then)
  const { load } = await components(t)
  const { listen, ready, toast } = await load('lib/toast.ts')
  const news = []
  listen((n) => news.push(n))
  during(() => toast.loading('Opening your photo', { id: 'opening' }))
  toast.dismiss('opening')
  during(() => toast('Logged out'), { wide: false, label: 700 })
  during(() => toast('Look for fixed-photo.jpg.', { duration: 8000 }), { label: 760 })
  const shown = await ready()
  assert.deepEqual(news, [{ Toaster: shown.Toaster }])
  assert.deepEqual(
    shown.toast.getToasts().map((m) => [m.title, m.duration]),
    [
      ['Logged out', undefined],
      ['Look for fixed-photo.jpg.', 8000],
    ],
  )
  assert.deepEqual(placed, [['--above-label'], ['--above-label'], ['--above-label', '152px']]) // wherever the photo ends
})

test('messages stand above a phone’s button bar, however many rows its buttons take', async (t) => {
  const { load } = await components(t)
  const { barRef } = await load('lib/toast.ts')
  const root = new Map()
  let measure
  globalThis.document = {
    documentElement: { style: { setProperty: (name, value) => root.set(name, value), removeProperty: (name) => root.delete(name) } },
  }
  globalThis.ResizeObserver = class {
    constructor(changed) {
      measure = changed
    }
    observe() {
      measure()
    }
    disconnect() {
      measure = undefined
    }
  }
  t.after(() => {
    delete globalThis.document
    delete globalThis.ResizeObserver
  })
  const bar = { offsetHeight: 88 }
  const gone = barRef(bar)
  assert.deepEqual([...root], [['--toast-bottom', '104px']])
  bar.offsetHeight = 144 // on a narrower window one button goes under the other
  measure()
  assert.deepEqual([...root], [['--toast-bottom', '160px']])
  // "Another photo", right above it, has a message ask to press it again
  const small = barRef({ offsetHeight: 44 })
  assert.deepEqual([...root], [['--toast-bottom', '204px']])
  small()
  assert.deepEqual([...root], [['--toast-bottom', '160px']])
  gone()
  assert.deepEqual([[...root], measure], [[], undefined])
})

test('a message is still said when that code can’t be had', async (t) => {
  const { load } = await components(t, 'ui/toaster.tsx')
  const { listen, ready, toast } = await load('lib/toast.ts')
  const news = []
  listen((n) => news.push(n))
  during(() => toast('We couldn’t reach the checker.'))
  await assert.rejects(ready())
  assert.deepEqual(news, [{ words: 'We couldn’t reach the checker.' }])
})
