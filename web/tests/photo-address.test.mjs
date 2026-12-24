import assert from 'node:assert/strict'
import test from 'node:test'
import { closePhoto, openPhoto } from '../src/lib/photo-address.ts'

/* A tab with these addresses behind it, the last one showing. Going back from a script takes a moment, as it does in a browser. */
let entries, at, going
const tab = (...hashes) => {
  entries = hashes.map((hash) => ({ hash, state: null }))
  at = entries.length - 1
  going = 0
}
const entry = (state, _title, url = location.href) => ({ hash: new URL(url).hash, state })
Object.assign(globalThis, {
  location: { get href() { return `https://site.example/${entries[at].hash}` }, get hash() { return entries[at].hash } },
  history: {
    get state() { return entries[at].state },
    pushState: (...to) => void entries.splice(++at, Infinity, entry(...to)),
    replaceState: (...to) => void (entries[at] = { ...entry(...to), puts: entries[at].puts }),
    set scrollRestoration(puts) { entries[at].puts = puts },
    back: () => void going++,
  },
  HashChangeEvent: Event,
  dispatchEvent() {},
  scrollY: 0,
})
const settled = () => {
  at = Math.max(0, at - going)
  going = 0
  return entries.slice(0, at + 1).map((e) => e.hash)
}
const back = () => (history.back(), settled())

test('going back from an open photo leads to the wall, whichever photo it is by then', () => {
  tab('#/settings', '#/photos')
  openPhoto('a')
  openPhoto('b', true) // the next one, by an arrow key
  assert.deepEqual(settled(), ['#/settings', '#/photos', '#/photos?photo=b'])
  assert.deepEqual(back(), ['#/settings', '#/photos'])
})

test('closed in any other way it leaves nothing behind in the history', () => {
  tab('#/settings', '#/photos')
  openPhoto('a')
  openPhoto('b', true)
  closePhoto()
  assert.equal(entries[at].hash, '#/photos') // at once
  closePhoto() // deleted: the photo is gone from the list and the question closes it
  assert.deepEqual(settled(), ['#/settings', '#/photos'])
})

test('the browser leaves the wall where it is, and an open photo to itself', () => {
  tab('#/settings', '#/photos')
  openPhoto('a')
  openPhoto('b', true)
  assert.deepEqual(entries.map((e) => e.puts), [undefined, 'manual', 'auto'])
})

test('a photo that was opened by its address closes where it is', () => {
  tab('#/check', '#/photos?photo=a')
  closePhoto()
  assert.deepEqual(settled(), ['#/check', '#/photos'])
})
