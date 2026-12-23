import assert from 'node:assert/strict'
import test from 'node:test'
import { files, kept, server, trouble } from './browser-storage.mjs'

server.address = 'https://check.example'
globalThis.location ??= { origin: 'https://app.example' }
const { deleteAccount, savePhoto, verifyCode } = await import('../src/lib/account.ts')
const { LoginError } = await import('../src/lib/login.ts')

const own = () => ({ kind: 'photo', aspect: '4 / 5', file: new Blob(['a photo']) })
const answers = (t, ...list) =>
  t.mock.method(globalThis, 'fetch', async () => {
    const [status, body] = list.shift()
    return new Response(JSON.stringify(body), { status })
  })
const logIn = async (t) => {
  answers(t, [200, { status: 'ok', session: 'a.b', ends: Date.now() / 1000 + 3600 }])
  assert.equal(await verifyCode('ana@example.com', '123456'), 'ok')
}

test('an account is only gone once its photos are, and trying again finishes it', async (t) => {
  t.after(() => (trouble.stuck = false))
  await logIn(t)
  await savePhoto(own())
  answers(t, [200, { deleted: true }], [200, { deleted: true }])
  trouble.stuck = true
  await assert.rejects(deleteAccount(), (e) => e instanceof LoginError && /photos/.test(e.message))
  assert.match(kept.get('byp-session'), /ana@example\.com/)
  trouble.stuck = false
  await deleteAccount()
  assert.equal(files.size, 0)
  for (const [key, value] of kept) assert.doesNotMatch(value, /ana@example\.com/, key)
})
