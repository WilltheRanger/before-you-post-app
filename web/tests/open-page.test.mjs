import assert from 'node:assert/strict'
import test from 'node:test'

// the browser, as far as opening a page uses it
const kept = new Map()
let keeps = true
let reloads = 0
const set = (name, value) => Object.defineProperty(globalThis, name, { configurable: true, value })
const only = (run) => (...args) => {
  if (!keeps) throw new Error('blocked')
  return run(...args)
}
set('sessionStorage', {
  getItem: only((key) => kept.get(key) ?? null),
  setItem: only((key, value) => void kept.set(key, value)),
  removeItem: only((key) => void kept.delete(key)),
})
set('location', { reload: () => void reloads++ })
const online = (onLine) => set('navigator', { onLine })

const { openPage } = await import('../src/lib/open-page.ts')
const gone = () => Promise.reject(new Error('gone'))
// what became of it by the next turn: a tab that is loading itself again neither gets a page nor an error
const became = (promise) =>
  Promise.race([promise.then(() => 'opened', () => 'failed'), new Promise((r) => setTimeout(r, 5, 'waiting'))])

test('a tab whose files are gone loads itself again once, then says so', async () => {
  online(true)
  assert.equal(await became(openPage(gone)), 'waiting')
  assert.equal(reloads, 1)
  assert.equal(await became(openPage(gone)), 'failed')
  assert.equal(reloads, 1)
  // it opened, so the next new version gets its own turn
  assert.equal(await became(openPage(async () => 'page')), 'opened')
  assert.equal(await became(openPage(gone)), 'waiting')
  assert.equal(reloads, 2)
})

test('without a connection, or in a browser that keeps nothing, it stays where it is', async () => {
  kept.clear()
  reloads = 0
  online(false)
  assert.equal(await became(openPage(gone)), 'failed')
  online(true)
  keeps = false
  assert.equal(await became(openPage(gone)), 'failed')
  assert.equal(await became(openPage(async () => 'page')), 'opened')
  assert.equal(reloads, 0)
})
