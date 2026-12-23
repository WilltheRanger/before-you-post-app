import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// index.html once the build has put the site's address in
const built = async (site) => {
  process.env.VITE_SITE_URL = site
  const { default: config } = await import('../vite.config.ts')
  const { define } = config({ mode: 'production', command: 'build' })
  const page = await readFile(new URL('../index.html', import.meta.url), 'utf8')
  return page.replaceAll('%VITE_SITE_URL%', JSON.parse(define['import.meta.env.VITE_SITE_URL']))
}
const pictures = async (site) =>
  [...(await built(site)).matchAll(/(?:og|twitter):image" content="([^"]*)"/g)].map((m) => m[1])

test("the share preview's picture gets a full address, with or without the site's last slash", async () => {
  const full = ['https://site.example/og-image.jpg', 'https://site.example/og-image.jpg']
  assert.deepEqual(await pictures('https://site.example/'), full)
  assert.deepEqual(await pictures('https://site.example'), full)
})

test('the share preview names the site it is for', async () => {
  assert.match(await built('https://site.example'), /property="og:url" content="https:\/\/site\.example\/"/)
})

test('without a site address the picture is linked from beside the page', async () => {
  assert.deepEqual(await pictures(''), ['og-image.jpg', 'og-image.jpg'])
})
