import assert from 'node:assert/strict'
import test from 'node:test'
import { navigate } from '../src/lib/hash-location.ts'
import { goTo, keepPlaceOverLoads, toPlace } from '../src/lib/place.ts'

/* A tab, as far as its history and its scrolling go. A glide has arrived at once, unless it is stopped `short`. */
let entries, at, short
const heard = {}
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
  matchMedia: () => ({ matches: false }),
  document: { documentElement: { scrollHeight: 9900, clientHeight: 900 } },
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
  history.replaceState({ level: 'max' }, '') // what the page itself keeps there stays
  scrollY = 8763
  navigate('/check')
  toPlace()
  assert.equal(scrollY, 0)
  scrollY = 240
  navigate('/settings')
  assert.equal(back(), 240)
  assert.equal(back(), 8763)
  assert.deepEqual(history.state, { level: 'max', y: 8763 })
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

test('loading the site again stays where it was, but not on a page that had only just been asked for', (t) => {
  const kept = new Map()
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    value: { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => void kept.set(key, value) },
  })
  let how
  t.mock.method(performance, 'getEntriesByType', () => [{ type: how }])
  const load = (type) => {
    heard.pagehide?.()
    how = type
    globalThis.scrollY = 0
    keepPlaceOverLoads()
    toPlace()
    return scrollY
  }
  open('#/')
  assert.equal(load('navigate'), 0)
  scrollY = 4600
  assert.equal(load('reload'), 4600)
  assert.equal(load('back_forward'), 4600) // from another site
  open('#/') // the address typed anew
  scrollY = 4600
  assert.equal(load('navigate'), 0)
  scrollY = 4600
  navigate('/check') // its code is still on the way
  assert.equal(load('reload'), 0)
  assert.equal(back(), 4600)
})
