import assert from 'node:assert/strict'
import test from 'node:test'
import { navigate } from '../src/lib/hash-location.ts'
import { goTo, keepPlaceOverLoads, toPlace } from '../src/lib/place.ts'

/* A tab, as far as its history and its scrolling go. A glide has arrived at once, unless it is stopped `short`. */
let entries, at, short, frame
const heard = {}
const root = { scrollHeight: 9900, clientHeight: 900, clientWidth: 390, style: {} }
const open = (hash) => {
  entries = [{ hash, state: null }]
  at = 0
  short = false
  toPlace()
}
const entry = (state, _title, url = location.href) => ({ hash: new URL(url).hash, state })
Object.assign(globalThis, {
  location: { get href() { return `https://site.example/${entries[at].hash}` }, get hash() { return entries[at].hash } },
  history: {
    get state() { return entries[at].state },
    pushState(...to) {
      const next = entry(...to)
      entries.splice(++at, Infinity, next)
    },
    replaceState: (...to) => void (entries[at] = entry(...to)),
  },
  HashChangeEvent: Event,
  dispatchEvent() {},
  addEventListener: (type, hear) => void (heard[type] = hear),
  requestAnimationFrame: (draw) => void (frame = draw),
  cancelAnimationFrame() {},
  matchMedia: () => ({ matches: false }),
  document: { documentElement: root, getElementById: (id) => (id === 'how' ? { scrollIntoView: () => (globalThis.scrollY = 3000) } : null) },
  innerWidth: 390,
  getComputedStyle: () => ({ scrollMarginTop: '96px' }),
  scrollTo: ({ top, behavior }) => void (globalThis.scrollY = short && behavior === 'smooth' ? (scrollY + top) / 2 : top),
})
const partAt = (y) => ({ getBoundingClientRect: () => ({ top: y + 96 - scrollY }) })
const back = () => {
  at--
  toPlace()
  return scrollY
}

test('Back finds each page where it was left, and a page that is newly opened starts at its top', () => {
  open('#/')
  history.replaceState({ second: true }, '') // what is kept there already stays
  scrollY = 8763
  navigate('/photos')
  toPlace()
  assert.equal(scrollY, 0)
  scrollY = 240
  navigate('/settings')
  assert.equal(back(), 240)
  assert.equal(back(), 8763)
  assert.deepEqual(history.state, { second: true, y: 8763 })
})

test('a page that comes back as its first step, whichever it was left on, is at its top', () => {
  open('#/check?sample=porch')
  scrollY = 240
  navigate('/login')
  toPlace()
  scrollY = 240
  navigate('/settings')
  assert.equal(back(), 0)
  scrollY = 240 // where the browser still is
  assert.equal(back(), 0)
})

test('the address of a section opens the page there, and Back where it was read to', () => {
  open('#how')
  assert.equal(scrollY, 3000)
  scrollY = 3400
  navigate('/settings')
  toPlace()
  assert.equal(scrollY, 0)
  assert.equal(back(), 3400)
})

test('a page that was left before it had come opens at its top', () => {
  open('#/')
  scrollY = 5000
  navigate('/check') // its code is still on the way
  goTo(partAt(1200))
  assert.equal(entries.length, 2)
  navigate('/settings')
  toPlace()
  assert.equal(back(), 0)
  assert.equal(back(), 5000)
})

test('a link to the page that is open leaves no step behind that does nothing', () => {
  open('')
  navigate('/')
  navigate('/check?sample=porch')
  navigate('/check?sample=porch')
  assert.deepEqual(entries.map((e) => e.hash), ['', '#/check?sample=porch'])
})

test('Back after a jump returns to where the link was pressed, one press for one jump', () => {
  open('#/')
  scrollY = 5000
  short = true
  goTo(partAt(1200))
  goTo(partAt(1200)) // pressed again on the way
  assert.equal(entries.length, 2)
  short = false
  goTo(partAt(9500)) // as far down as the page goes
  goTo(partAt(9500)) // it is there already
  assert.deepEqual([scrollY, entries.length], [9000, 3])
  assert.equal(back(), 2150)
  assert.equal(back(), 5000)
})

test('a page is found where it was read to, however it was left', (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  keepPlaceOverLoads()
  const read = (y) => {
    globalThis.scrollY = y
    heard.scroll()
    t.mock.timers.tick(250)
    t.mock.timers.tick(50)
  }
  const load = () => {
    globalThis.scrollY = 0
    toPlace()
    return scrollY
  }
  open('#/')
  read(4600)
  assert.equal(load(), 4600)
  navigate('/photos')
  toPlace()
  read(700)
  assert.equal(back(), 4600)
  read(6100)
  at++ // the browser's Forward
  assert.equal(load(), 700)
  navigate('/settings') // its code is still on the way
  read(900)
  assert.equal(load(), 0)
  assert.equal(back(), 700)
  assert.equal(back(), 6100)
})

test('a flick that is still going takes no other page along', (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  keepPlaceOverLoads()
  open('#/')
  scrollY = 5000
  navigate('/photos')
  heard.scroll()
  t.mock.timers.tick(400) // a slow phone was busy, and hears of nothing meanwhile
  back()
  for (const now of [1000, 1400, 1450, 1500]) { // and draws the page slowly
    if (root.style.overflow !== 'hidden') scrollY += 80
    frame(now)
  }
  assert.deepEqual([scrollY, root.style.overflow], [5000, ''])
})
