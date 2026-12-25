import assert from 'node:assert/strict'
import test from 'node:test'
import { components } from './render.mjs'

test('the divider is heard in whole percents, wherever a hand has left it', async (t) => {
  const { load, html } = await components(t)
  const { CompareHandle } = await load('components/product/compare-handle.tsx')
  const heard = (pos) => /aria-valuenow="([^"]*)"/.exec(html(CompareHandle, { pos, wait: false, take() {} }))[1]
  assert.deepEqual([0, 42, 60.4, 60.6].map(heard), ['0', '42', '60', '61'])
})
