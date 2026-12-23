import assert from 'node:assert/strict'
import test from 'node:test'

// the browser's storage and its storage event, as far as the store uses them
const kept = new Map()
const heard = new Set()
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => void kept.set(key, String(value)) },
})
globalThis.addEventListener = (type, listener) => type === 'storage' && heard.add(listener)
globalThis.removeEventListener = (type, listener) => type === 'storage' && heard.delete(listener)
const otherTab = (key, value) => {
  kept.set(key, JSON.stringify(value))
  for (const listener of [...heard]) listener({ key })
}

const { createStore } = await import('../src/lib/store.ts')
const list = (raw) => (Array.isArray(raw) ? raw : [])

test('a value is kept, and a broken one reads as the fallback', () => {
  const photos = createStore('kept', [], list)
  assert.deepEqual(photos.read(), [])
  photos.write(['a'])
  assert.equal(kept.get('kept'), '["a"]')
  assert.equal(photos.read(), photos.read())
  kept.set('broken', '{"half":')
  assert.deepEqual(createStore('broken', [], list).read(), [])
})

test('what another tab changed is read again, also while nothing on the page follows the value', () => {
  const photos = createStore('shared', [], list)
  photos.write(['a'])
  otherTab('shared', ['b'])
  const now = photos.read()
  assert.deepEqual(now, ['b'])
  // a change to something else leaves it as it was: the same object, so nothing draws again
  otherTab('other', ['c'])
  assert.equal(photos.read(), now)
})
