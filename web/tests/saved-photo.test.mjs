import assert from 'node:assert/strict'
import test from 'node:test'
import { components } from './render.mjs'

test('a saved photo offers a download only when there is a picture to save', async (t) => {
  const { load, html } = await components(t)
  const { ViewerBody } = await load('components/account/saved.tsx')
  const opened = (photo) => {
    const item = { id: 'a', savedAt: 0, aspect: '4 / 5', ...photo }
    return html(ViewerBody, { item, items: [item] })
  }
  // the ride screenshot is drawn by the page and has no file
  assert.doesNotMatch(opened({ kind: 'screenshot', sample: 'screenshot' }), /Download/)
  assert.match(opened({ kind: 'photo', sample: 'porch' }), /<a href="[^"]+" download="fixed-photo\.webp"/)
  // the person's own copy is read from the browser's storage first
  assert.match(opened({ kind: 'photo' }), /<button[^>]* disabled=""[^>]*>(?:(?!<\/button>).)*Download/)
})
