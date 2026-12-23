import test from 'node:test'
import assert from 'node:assert/strict'

// where the built page looks for its files
const base = async (site) => {
  process.env.VITE_SITE_URL = site
  const { default: config } = await import('../vite.config.ts')
  return config({ mode: 'production', command: 'build' }).base
}

test('the site finds its files from any address somebody types, like /check/', async () => {
  assert.equal(await base('https://site.example'), '/')
  assert.equal(await base('https://site.example/demo/'), '/demo/')
})

test('a build without an address works from wherever it is put', async () => {
  assert.equal(await base(''), './')
})
