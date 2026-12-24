import test from 'node:test'
import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'

const read = (path) => readFile(new URL(path, import.meta.url), 'utf8')

test('the published site is built with every setting that the app reads', async () => {
  const wanted = new Set()
  for (const name of await readdir(new URL('../src', import.meta.url), { recursive: true })) {
    if (!/\.tsx?$/.test(name)) continue
    for (const [setting] of (await read(`../src/${name}`)).matchAll(/VITE_[A-Z_]+/g)) wanted.add(setting)
  }
  const workflow = await read('../../.github/workflows/deploy-site.yml')
  const given = [...workflow.matchAll(/^ +(VITE_[A-Z_]+):/gm)].map(([, setting]) => setting)
  assert.deepEqual([...wanted].filter((setting) => !given.includes(setting)), [])
})

test('a server that wants the bot check gets no photo from a site without its key, and the site says so', async () => {
  const { closed } = await import('../src/lib/server.ts')
  const on = { fake: false, turnstile: true, fixes: true, anywhere: true }
  assert.match(closed(on, ''), /bot check isn’t set up/)
  assert.equal(closed(on, 'a key'), undefined)
  // without the check nobody needs a key
  assert.equal(closed({ ...on, turnstile: false }, ''), undefined)
  assert.match(closed({ ...on, fixes: false }, 'a key'), /switched off/)
  // nor does one go to a server that couldn't check it anyway
  assert.match(closed({ ...on, over: true }, 'a key'), /out of checks for now/)
})
