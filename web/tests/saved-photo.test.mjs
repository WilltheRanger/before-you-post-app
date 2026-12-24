import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { Router } from 'wouter'
import { components, heard } from './render.mjs'

test('a copy that is in the account isn’t offered for saving again', async (t) => {
  const { load, html } = await components(t)
  const { SaveToAccount } = await load('components/account/save-to-account.tsx')
  const row = (already) => heard(html(Router, { ssrPath: '/check' }, createElement(SaveToAccount, { input() {}, already })))
  assert.match(row(false), /Save to your account/)
  assert.match(row(true), /Saved\s+to your account.*View/)
})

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

test('a saved photo that still gave the place away says so, with or without a score', async (t) => {
  const { load, html } = await components(t)
  const { ViewerBody } = await load('components/account/saved.tsx')
  const opened = (photo) => {
    const item = { id: 'a', savedAt: 0, kind: 'photo', aspect: '4 / 5', ...photo }
    return heard(html(ViewerBody, { item, items: [item] }))
  }
  for (const scored of [{}, { after: 'town' }]) {
    assert.match(opened({ ...scored, still: true }), /Saved .+\. It still gives the place away\./)
    // nor is it called fixed: some copies had nothing changed in them
    assert.doesNotMatch(opened(scored), /still|fixed/i)
  }
})
