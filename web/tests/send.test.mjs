import assert from 'node:assert/strict'
import test from 'node:test'
import { server } from './browser-storage.mjs'

server.address = 'https://checker.example'
globalThis.location = { origin: 'https://app.example' }
const { fixPhoto } = await import('../src/lib/api.ts')

test('a photo that gets no answer ends too, but not before the server would have given up on it', async (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] })
  const asked = t.mock.method(globalThis, 'fetch', () => new Promise(() => {}))
  let ended
  fixPhoto(new Blob(['a photo']), null, new AbortController().signal, null, 'normal').catch((e) => (ended = e))
  const pass = async (seconds) => {
    for (let s = 0; s < seconds; s += 5) t.mock.timers.tick(5000)
    await new Promise((done) => setTimeout(done, 5))
  }
  await pass(150) // the server gives a photo 90 seconds to arrive, and may have to wake up before that
  assert.equal(asked.mock.callCount(), 1)
  assert.equal(ended, undefined)
  await pass(40)
  assert.equal(ended?.status, 0)
  assert.match(ended.message, /couldn’t reach the checker/)
})
