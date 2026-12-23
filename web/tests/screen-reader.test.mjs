import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { components, heard } from './render.mjs'

globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {}, removeEventListener() {} })

test('the answers on a photo are read out, each after the copy it is for', async (t) => {
  const { load, html } = await components(t)
  const { Stage } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { GuardContext } = await load('components/product/guard.tsx')
  const { getSample } = await load('lib/samples.ts')
  for (const id of ['porch', 'screenshot']) {
    const sample = { ...getSample(id), before: 'town', after: 'far' }
    const ctx = staticCtx({ sample, step: 'result' })
    assert.match(heard(html(Stage, { ctx })), /^\[Original\. [^\]]+\] Your town .*\[Fixed\. [^\]]+\] Far off/, id)
    const hidden = html(GuardContext.Provider, { value: { on: true, shown: false, setShown() {} } }, createElement(Stage, { ctx }))
    assert.match(heard(hidden), /\[Fixed\. [^\]]+\] Far off/, `${id}, with the original off screen`)
  }
})

test('the work is said as it starts and moves on, and it ends on both answers', async (t) => {
  const { load } = await components(t)
  const { spoken } = await load('lib/spoken.ts')
  const { getSample } = await load('lib/samples.ts')
  const porch = getSample('porch')
  const say = (step, more) => spoken({ step, progress: 0, sample: porch, ...more })
  const own = { scored: true, clues: [], shares: false }

  assert.equal(say('start'), '')
  const steps = [0, 1, 2, 3].map((progress) => say('scan', { progress, own }))
  assert.equal(new Set(steps).size, 3)
  assert.equal(steps[2], steps[3]) // the last part is over, and nothing new has started
  assert.notEqual(say('scan', { progress: 2, own: { ...own, again: true } }), steps[2])

  const scored = { sample: { ...porch, before: 'block', after: 'far' }, own }
  assert.equal(say('result', scored), 'Done. The AI’s answer: your block for the original, far off for the fixed photo.')
  assert.match(say('miss', { ...scored, sample: { ...porch, before: 'block', after: 'town' } }), /your block for the original, your town for the fixed photo/)
  assert.match(say('unscored', { sample: { ...porch, before: undefined, after: undefined }, own }), /no score/)
  // a check that broke says why, and never sounds like a pass
  assert.equal(say('unknown', { own: { ...own, why: 'We couldn’t reach the checker.' } }), 'We couldn’t reach the checker. This photo hasn’t passed.')
  assert.match(say('unknown'), /hasn’t passed/)
})
