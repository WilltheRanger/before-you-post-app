import test from 'node:test'
import assert from 'node:assert/strict'
import { access, readFile } from 'node:fs/promises'

const file = (name) => new URL(`../public/${name}`, import.meta.url)

test('a built file is kept for good, and one that is gone is never answered with the home page', async () => {
  const [, rules] = (await readFile(file('_headers'), 'utf8')).split(/^\/assets\/\*\r?\n/m)
  assert.match(rules, /^ {2}Cache-Control: public, max-age=31536000, immutable\r?$/m)
  // without this page the static host sends the home page under the old file's name, and that would be kept too
  await access(file('assets/404.html'))
})
