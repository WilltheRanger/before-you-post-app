import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { components } from './render.mjs'

globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {}, removeEventListener() {} })

test('the photo of every step is decoded with its frame, so it never pops in after it', async (t) => {
  const { load, html } = await components(t)
  const { Stage } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  for (const step of ['consent', 'scan', 'found', 'fixing', 'result', 'miss', 'unknown']) {
    const photos = html(Stage, { ctx: staticCtx({ sample: getSample('porch'), step, progress: 1 }) }).match(/<img [^>]*>/g)
    assert.ok(photos?.every((photo) => /decoding="sync"/.test(photo)), step)
  }
})

test('under screen security the clues of an answer are the fixed ones alone, also while the original is held up', async (t) => {
  const { load, html } = await components(t)
  const { Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { GuardContext } = await load('components/product/guard.tsx')
  const { getSample } = await load('lib/samples.ts')
  for (const id of ['porch', 'pass', 'screenshot']) {
    const ctx = staticCtx({ sample: getSample(id), step: 'result' })
    const [hidden, held] = [false, true].map((shown) => html(GuardContext.Provider, { value: { on: true, shown, setShown() {} } }, createElement(Panel, { ctx })))
    assert.match(hidden, /, fixed"/)
    assert.doesNotMatch(hidden, /, original"/)
    assert.equal(held, hidden, id)
  }
})
