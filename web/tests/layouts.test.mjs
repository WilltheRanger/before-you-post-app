import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { Router } from 'wouter'
import './browser-storage.mjs'
import { components } from './render.mjs'

/** Where the page's headline sits: each element around it, and its place among its neighbours. */
function place(html) {
  const path = []
  const before = [0]
  for (const [, end, tag] of html.matchAll(/<(\/?)([a-z0-9]+)[^>]*>/gi)) {
    if (end) {
      path.pop()
      before.pop()
      continue
    }
    const at = `${tag} ${before[before.length - 1]++}`
    if (tag === 'h1') return [...path, at]
    if (/^(img|input|br|hr)$/.test(tag)) continue
    path.push(at)
    before.push(0)
  }
}

test('the panel is at the same place in both layouts, so a tablet that is turned keeps what it holds', async (t) => {
  const { load, html } = await components(t)
  const { default: Check } = await load('pages/Check.tsx')
  t.after(() => delete globalThis.window)
  const headline = (wide) => {
    globalThis.matchMedia = () => ({ matches: wide })
    globalThis.window = { matchMedia }
    return place(html(Router, { ssrPath: '/check', ssrSearch: 'sample=porch&step=result' }, createElement(Check)))
  }
  assert.deepEqual(headline(false), headline(true))
})
