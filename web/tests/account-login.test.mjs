import assert from 'node:assert/strict'
import test from 'node:test'
import { files, kept, server, trouble } from './browser-storage.mjs'

server.address = 'https://check.example'
globalThis.location ??= { origin: 'https://app.example' }
const { currentSession, deleteAccount, deleteAllSaved, savePhoto, verifyCode } = await import('../src/lib/account.ts')
const { LoginError } = await import('../src/lib/login.ts')
const { capabilities } = await import('../src/lib/server.ts')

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
const runOut = (e) => e instanceof LoginError && /login has run out/.test(e.message)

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

test('a login that runs out in an open tab is no login any more', async (t) => {
  await logIn(t)
  await savePhoto(own())
  t.mock.timers.enable({ apis: ['Date'], now: Date.now() + 2 * 3600 * 1000 })
  // nothing is deleted, so nothing may say that it was
  await assert.rejects(deleteAllSaved(), runOut)
  await assert.rejects(deleteAccount(), runOut)
  assert.equal(files.size, 1)
  assert.equal(currentSession(), null)
})

test('a login the server no longer takes ends, so the person can log in again', async (t) => {
  await logIn(t)
  assert.equal(currentSession().email, 'ana@example.com')
  answers(t, [401, { detail: 'log in again' }])
  await assert.rejects(deleteAccount(), runOut)
  assert.equal(currentSession(), null)
  assert.equal(files.size, 1)
})

test('when the server fails, a deletion says that it is the deletion', async (t) => {
  await logIn(t)
  answers(t, [503, {}], [200, null])
  for (let i = 0; i < 2; i++) await assert.rejects(deleteAccount(), /delete your account/)
  assert.equal(currentSession().email, 'ana@example.com')
})

test('there are accounts only where the server says so', async (t) => {
  for (const [accounts, there] of [[true, true], [false, false], [undefined, false]]) {
    answers(t, [200, { ok: true, providers: 'live', server_fix: true, anywhere: true, turnstile: false, accounts }])
    assert.equal((await capabilities()).accounts, there)
  }
})

test('the server says when nobody gets a check for now, and one that says nothing has some', async (t) => {
  for (const [out_of_checks, over] of [[true, true], [false, false], [undefined, false]]) {
    answers(t, [200, { ok: true, providers: 'live', server_fix: true, anywhere: true, turnstile: false, out_of_checks }])
    assert.equal((await capabilities()).over, over)
  }
})
