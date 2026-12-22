import test from 'node:test'
import assert from 'node:assert/strict'
import { contentPolicy } from '../content-policy.ts'

const allowed = (api) => Object.fromEntries(contentPolicy(api).split('; ').map((d) => [d.split(' ')[0], d.split(' ').slice(1)]))

test('the page may talk to our server and to nobody else', () => {
  assert.deepEqual(allowed('/')['connect-src'], ["'self'", 'data:'])
  assert.deepEqual(allowed('https://check.example/base/')['connect-src'], ["'self'", 'https://check.example', 'data:'])
  assert.throws(() => contentPolicy('https://'))
})

test('nothing in the policy opens it to every address or to code made from text', () => {
  const policy = allowed('https://check.example')
  assert.deepEqual(policy['default-src'], ["'self'"])
  assert.deepEqual(policy['script-src'], ["'self'", 'https://challenges.cloudflare.com'])
  for (const from of Object.values(policy).flat())
    assert.ok(!['*', 'https:', 'http:', "'unsafe-eval'"].includes(from), from)
})
