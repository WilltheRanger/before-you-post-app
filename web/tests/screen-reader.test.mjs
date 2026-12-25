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

test('a photo nothing was changed in keeps its own name', async (t) => {
  const { load, html } = await components(t)
  const { Stage } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { GuardContext } = await load('components/product/guard.tsx')
  const { getSample } = await load('lib/samples.ts')
  const { PART_OF_VIEW } = await load('lib/api.ts')
  const porch = getSample('porch')
  const [sign] = porch.clues
  const file = { n: 9, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' }
  const off = { on: false, shown: true }
  const name = (step, clues, guard = off) => {
    const ctx = staticCtx({ sample: { ...porch, slot: 'Your photo', clues }, step, own: { scored: true, clues: [], shares: false } })
    return heard(html(GuardContext.Provider, { value: { ...guard, setShown() {} } }, createElement(Stage, { ctx }))).match(/\[(.*?)\]/)[1]
  }
  // with screen security on, the copy stands in for the original until that is held
  const [secure, holding] = [false, true].map((shown) => ({ on: true, shown }))
  for (const clues of [[], [{ ...sign, fix: PART_OF_VIEW }]]) {
    for (const step of ['result', 'unscored']) assert.equal(name(step, clues), 'Your photo')
    assert.equal(name('result', clues, secure), 'Your photo')
    assert.equal(name('result', clues, holding), 'Original. Your photo')
  }
  assert.equal(name('result', [file]), 'Fixed. Your photo')
  assert.equal(name('result', [sign], secure), 'Fixed. Your photo')
  // changed, if not enough
  assert.equal(name('miss', [{ ...sign, fix: 'Changed, but it still gives a clue', still: true }], secure), 'Fixed. Your photo')
})

test('the work is said as it starts and moves on, and it ends on both answers', async (t) => {
  const { load, html } = await components(t)
  const { spoken } = await load('lib/spoken.ts')
  const { PART_OF_VIEW } = await load('lib/api.ts')
  const { Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const porch = getSample('porch')
  const say = (step, more) => spoken({ step, progress: 0, sample: porch, ...more })
  const own = { scored: true, clues: [], shares: false }

  assert.equal(say('start'), '')
  // the warning about a level comes with it on the screen
  assert.deepEqual(['strong', 'max'].map((level) => say('consent', { level })), ['', 'Max changes more of the photo. It may look edited.'])
  assert.equal(say('consent', { level: 'max', own: { why: 'That’s the limit for now.' } }), '')
  const sign = { ...own, clues: [porch.clues[0]] }
  const steps = [0, 1, 2, 3].map((progress) => say('scan', { progress, own: sign }))
  assert.equal(new Set(steps).size, 3)
  assert.equal(steps[2], steps[3]) // the last part is over, and nothing new has started
  assert.notEqual(say('scan', { progress: 2, own: { ...sign, again: true } }), steps[2])
  // the bar on the screen has the same words, also for a photo with nothing to swap
  const named = (ctx) => /aria-valuetext="([^"]*)"/.exec(html(Panel, { ctx: staticCtx({ sample: porch, step: 'scan', ...ctx }) }))[1]
  const view = { ...own, clues: [{ ...porch.clues[0], fix: PART_OF_VIEW }] }
  for (const live of [sign, own, view, { ...own, again: true }])
    for (const progress of [0, 1, 2, 3]) assert.equal(say('scan', { progress, own: live }), named({ progress, own: live }))

  const scored = { sample: { ...porch, before: 'block', after: 'far' }, own }
  assert.equal(say('result', scored), 'Done. The AI’s answer: your block for the original, far off for the fixed photo.')
  assert.match(say('miss', { ...scored, sample: { ...porch, before: 'block', after: 'town' } }), /your block for the original, your town for the fixed photo/)
  // the two copies look the same, so there is one answer, as on the photo
  const file = { n: 1, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' }
  for (const clues of [[], [file]])
    assert.equal(say('result', { ...scored, sample: { ...scored.sample, clues } }), 'Done. The AI’s answer: far off.')
  assert.match(say('unscored', { sample: { ...porch, before: undefined, after: undefined }, own }), /no score/)
  // without a score, what the photo still gives away is said as the headline says it
  const headline = (ctx) => heard(html(Panel, { ctx: staticCtx(ctx) }))
  const signs = [{ ...porch.clues[0], fix: 'Changed, but it still gives a clue', still: true }]
  const house = [{ ...porch.clues[0], type: 'House style', fix: PART_OF_VIEW }]
  for (const [step, clues, words] of [
    ['miss', signs, 'still gives the place away'],
    ['unscored', house, 'The house can still give the place away'],
  ]) {
    const ctx = { step, sample: { ...porch, clues, before: undefined, after: undefined }, own }
    assert.ok(headline(ctx).includes(words), headline(ctx))
    assert.ok(say(step, ctx).includes(words), say(step, ctx))
  }
  // a check that broke says why, and never sounds like a pass
  assert.equal(say('unknown', { own: { ...own, why: 'We couldn’t reach the checker.' } }), 'We couldn’t reach the checker. This photo hasn’t passed.')
  assert.match(say('unknown'), /hasn’t passed/)
})
