import test from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { contentPolicy } from '../content-policy.ts'

const read = (policy) => Object.fromEntries(policy.split('; ').map((d) => [d.split(' ')[0], d.split(' ').slice(1)]))
const allowed = (api) => read(contentPolicy(api))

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

test('of the scripts in a page only the one in index.html runs, and only word for word', async () => {
  process.env.VITE_API_BASE_URL = 'https://check.example'
  const { default: config } = await import('../vite.config.ts')
  const plugins = config({ mode: 'production', command: 'build' }).plugins.flat()
  const page = await readFile(new URL('../index.html', import.meta.url), 'utf8')
  const [{ attrs }] = plugins.find((p) => p.name === 'lock-page').transformIndexHtml.handler(page)
  const [, script] = page.replaceAll('\r\n', '\n').split(/<\/?script>/)
  const hash = createHash('sha256').update(script).digest('base64')
  assert.deepEqual(read(attrs.content)['script-src'], ["'self'", 'https://challenges.cloudflare.com', `'sha256-${hash}'`])
})
