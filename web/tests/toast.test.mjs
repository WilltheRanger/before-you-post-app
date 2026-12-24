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
const words = ({ title }) => title.props.children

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
    shown.toast.getToasts().map((m) => [words(m), m.duration]),
    [
      ['Logged out', undefined],
      ['Look for fixed-photo.jpg.', 8000],
    ],
  )
  assert.deepEqual(placed, [['--above-label'], ['--above-label'], ['--above-label', '152px']]) // wherever the photo ends
})

/* What a page has to be listened to; `heard` is who does. */
function listeners(heard) {
  return {
    addEventListener: (type, then) => heard.set(type, then),
    removeEventListener: (type, then) => heard.get(type) === then && heard.delete(type),
  }
}

test('messages stand above a phone’s button bar, however many rows its buttons take', async (t) => {
  const { load } = await components(t)
  const { barRef } = await load('lib/toast.ts')
  const root = new Map()
  const heard = new Map()
  let measure
  const names = {
    document: {
      documentElement: { style: { setProperty: (name, value) => root.set(name, value), removeProperty: (name) => root.delete(name) } },
      querySelector: () => null,
    },
    window: { visualViewport: listeners(heard) },
    innerWidth: 402,
    innerHeight: 681,
    ...listeners(heard),
    ResizeObserver: class {
      constructor(changed) {
        measure = changed
      }
      observe() {
        measure()
      }
      disconnect() {
        measure = undefined
      }
    },
  }
  Object.assign(globalThis, names)
  t.after(() => Object.keys(names).forEach((name) => delete globalThis[name]))
  const part = (top) => ({ top, getBoundingClientRect() { return this } })
  const bar = part(593)
  const gone = barRef(bar)
  assert.deepEqual([...root], [['--toast-bottom', '104px']])
  bar.top = 537 // on a narrower window one button goes under the other
  measure()
  assert.deepEqual([...root], [['--toast-bottom', '160px']])
  // "Another photo", right above it, has a message ask to press it again
  const print = part(493)
  const small = barRef(print)
  assert.deepEqual([...root], [['--toast-bottom', '204px']])
  print.top = 710 // on a page that goes on below the window
  measure()
  assert.deepEqual([...root], [['--toast-bottom', '160px']])
  small()
  assert.deepEqual([...root], [['--toast-bottom', '160px']])
  assert.deepEqual([...heard.keys()], ['scroll', 'resize'])
  gone()
  assert.deepEqual([[...root], [...heard], measure], [[], [], undefined])
})

/* A phone's page with a button bar, small print right above that, and a message of two lines. What it gives back tells how
   far up the message stands `after` something, or after so many milliseconds. `now` is what is different by then: where
   an ending's quiet buttons are (`top`, `left`) and the labels on its photo (`label`), how tall the message is
   (`message`), or the window (`height`). */
async function phone(t, { width = 402, height = 681 } = {}) {
  const { load } = await components(t)
  const { barRef, clearFoot } = await load('lib/toast.ts')
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const heard = new Map()
  const page = { left: 130, message: 80, height }
  const root = new Map()
  const names = {
    document: {
      documentElement: { style: { setProperty: (name, value) => root.set(name, value), removeProperty: (name) => root.delete(name) } },
      querySelector: (what) => {
        const { top, left, label, message } = page
        if (what === '[data-keep]') return top ? { getBoundingClientRect: () => ({ left, top, bottom: top + 44 }) } : null
        if (what.endsWith('[data-corner]')) return label ? { getBoundingClientRect: () => ({ top: label }) } : null
        return what.startsWith('[data-sonner-toast]') && message ? { offsetHeight: message } : null
      },
    },
    window: { visualViewport: listeners(heard) },
    innerWidth: width,
    ...listeners(heard),
    ResizeObserver: class { observe() {} },
  }
  const parts = [132, 88].map((up) => ({ getBoundingClientRect: () => ({ top: page.height - up }) }))
  const does = { opens: () => parts.forEach(barRef), drawn: clearFoot }
  const after = (what, now) => {
    Object.assign(page, now)
    Object.assign(globalThis, names, { innerHeight: page.height })
    if (typeof what === 'number') t.mock.timers.tick(what)
    else (does[what] ?? heard.get(what))()
    ;[...Object.keys(names), 'innerHeight'].forEach((name) => delete globalThis[name]) // as in `during`
    return root.get('--above-label') ?? root.get('--toast-bottom')
  }
  after('opens')
  return after
}
const USUAL = '148px' // 16 over the bar and the small print

test('a message on a phone never lies on an ending’s quiet buttons, wherever the page has them by then', async (t) => {
  const after = await phone(t)
  assert.equal(after('drawn'), USUAL)
  assert.equal(after('drawn', { top: 484 }), '213px') // a photo wider than tall: right on them, so it stands 16 above
  assert.equal(after('drawn', { top: 540 }), USUAL) // not up from under the bar yet
  assert.equal(after('drawn', { top: 390 }), USUAL) // it fits in under them
  assert.equal(after('drawn', { message: 104 }), '307px') // one of three lines doesn't
})

test('where it would lie on them, or on the answer over them, it goes on the photo, above its labels', async (t) => {
  const after = await phone(t)
  assert.equal(after('drawn', { top: 484, label: 380 }), '313px') // 12 above the labels
  assert.equal(after('drawn', { top: 620 }), '313px') // they are still under the bar
  assert.equal(after('drawn', { label: 560 }), USUAL) // and so are the labels: it lies on the photo as it is
  assert.equal(after('drawn', { top: 484, label: 140 }), '213px') // a flat photo has no room for it
  assert.equal(after('drawn', { top: 390, label: 286 }), USUAL) // all of it is clear above the message
})

test('it looks for that place as soon as it is drawn', async (t) => {
  const { load } = await components(t)
  const { clearFoot } = await load('lib/toast.ts')
  const { said } = await load('components/ui/toaster.tsx')
  assert.equal(said('Logged in').props.ref, clearFoot)
})

test('one that is there makes way too, once the page has come to rest', async (t) => {
  const after = await phone(t)
  // "Your fixed photo isn't saved": the button for that is still under the bar
  assert.equal(after('drawn', { top: 560 }), USUAL)
  assert.equal(after('scroll', { top: 520 }), USUAL)
  assert.equal(after(100), USUAL)
  assert.equal(after('scroll', { top: 470 }), USUAL)
  assert.equal(after(100), USUAL)
  assert.equal(after(50), '227px')
  after('scroll', { top: 300 }) // and on, past it
  assert.equal(after(150), USUAL)
})

test('and when the keyboard goes, whether that lay over the window or made it lower', async (t) => {
  const after = await phone(t)
  assert.equal(after('drawn', { message: 56, top: 560 }), USUAL) // "Logged in"
  assert.equal(after('resize', { top: 476 }), '221px') // an iPhone leaves the page further down
  assert.equal(after('resize', { height: 404 }), USUAL)
  assert.equal(after('resize', { height: 681 }), '221px')
})

test('in a very low window it stays in sight, and off “Close” in the header', async (t) => {
  const after = await phone(t, { width: 412, height: 400 })
  assert.equal(after('drawn', { top: 130 }), USUAL)
  assert.equal(after('drawn', { top: 170 }), '246px')
})

test('on a phone held sideways only the name in the header is above a message', async (t) => {
  const after = await phone(t, { width: 740, height: 300 })
  assert.equal(after('drawn', { message: 104, top: 130, left: 40 }), '186px')
  assert.equal(after('drawn', { top: 110 }), USUAL) // it would leave the window
})

test('on a tablet a message is narrow and at the left, so it only makes way for what is there', async (t) => {
  const after = await phone(t, { width: 820 })
  assert.equal(after('drawn', { top: 484, left: 560 }), USUAL)
  assert.equal(after('drawn', { left: 40 }), '213px')
})

test('what the page was saying can be taken down all at once, and nothing is loaded for that', async (t) => {
  const { load } = await components(t)
  const { listen, ready, toast } = await load('lib/toast.ts')
  const news = []
  listen((n) => news.push(n))
  toast.dismiss() // a sheet opens before anything was said
  await new Promise((then) => setTimeout(then, 50))
  assert.deepEqual(news, [])
  during(() => toast('Look for fixed-photo.jpg.'))
  during(() => toast('Couldn’t share. Download the copy instead.'))
  const { toast: shown } = await ready()
  const said = shown.getToasts().map(words)
  assert.deepEqual(said.slice(-2), ['Look for fixed-photo.jpg.', 'Couldn’t share. Download the copy instead.'])
  toast.dismiss()
  await ready()
  assert.deepEqual(shown.getToasts(), [])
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
