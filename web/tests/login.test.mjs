import assert from 'node:assert/strict'
import test from 'node:test'
import { components } from './render.mjs'

const later = Math.floor(Date.now() / 1000) + 3600

test('only a session that has not ended counts as logged in', async () => {
  const { isProof } = await import('../src/lib/login.ts')
  assert.equal(isProof({ session: 'a.b', ends: later }), true)
  for (const bad of [{}, { email: 'ana@example.com' }, { session: '', ends: later }, { session: 'a.b' }, { session: 'a.b', ends: 1000 }, { session: 'a.b', ends: '9999999999' }])
    assert.equal(isProof(bad), false)
})

test('the code field keeps the keyboard while a code is checked', async (t) => {
  const { load, html } = await components(t)
  const { CodeInput } = await load('components/ui/code-input.tsx')
  const field = /<input[^>]*>/.exec(html(CodeInput, { value: '123456', onChange() {}, readOnly: true }))[0]
  assert.match(field, / readonly=""/i)
  assert.doesNotMatch(field, / disabled/)
})

test('a build without a server asks nobody for a code', async (t) => {
  const { askForCode, LoginError } = await import('../src/lib/login.ts')
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response('{}'))
  globalThis.location ??= { origin: 'https://app.example' }
  await assert.rejects(askForCode('ana@example.com'), LoginError)
  assert.equal(fetch.mock.callCount(), 0)
})
