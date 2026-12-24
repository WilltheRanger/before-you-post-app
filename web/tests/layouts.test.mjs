import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { Router } from 'wouter'
import './browser-storage.mjs'
import { components } from './render.mjs'

/** Where an element sits: each one around it, and its place among its neighbours. */
function place(html, sought) {
  const path = []
  const before = [0]
  for (const [whole, end, tag] of html.matchAll(/<(\/?)([a-z0-9]+)[^>]*>/gi)) {
    if (end) {
      path.pop()
      before.pop()
      continue
    }
    const at = `${tag} ${before[before.length - 1]++}`
    if (sought.test(whole)) return [...path, at]
    if (/^(img|input|br|hr)$/.test(tag)) continue
    path.push(at)
    before.push(0)
  }
}

test('the panel and the photo are at the same place in both layouts, so a tablet that is turned keeps what they hold', async (t) => {
  const { load, html } = await components(t)
  const { default: Check } = await load('pages/Check.tsx')
  t.after(() => delete globalThis.window)
  const places = (wide) => {
    globalThis.matchMedia = () => ({ matches: wide })
    globalThis.window = { matchMedia }
    const page = html(Router, { ssrPath: '/check', ssrSearch: 'sample=porch&step=result' }, createElement(Check))
    return [/^<h1/, /role="slider"/].map((sought) => place(page, sought) ?? assert.fail(`no ${sought}`))
  }
  assert.deepEqual(places(false), places(true))
})
