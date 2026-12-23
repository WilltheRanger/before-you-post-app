import assert from 'node:assert/strict'
import test from 'node:test'
import { components } from './render.mjs'

globalThis.matchMedia ??= () => ({ matches: false, addEventListener() {}, removeEventListener() {} })

/** What the buttons on a page say. */
const buttons = (page) => [...page.matchAll(/<button[^>]*>(.*?)<\/button>/g)].map(([, inside]) => inside.replace(/<[^>]+>/g, ''))

test('a photo that broke can be tried again, unless no photo gets a check before tomorrow', async (t) => {
  const { load, html } = await components(t)
  const { Panel } = await load('components/product/flow.tsx')
  const { staticCtx } = await load('components/product/phone-screen.tsx')
  const { getSample } = await load('lib/samples.ts')
  const { refused } = await load('lib/api.ts')
  const after = (status) => {
    const { message } = refused(new Response('', { status }))
    const own = { scored: true, clues: [], shares: false, why: message }
    const page = html(Panel, { ctx: staticCtx({ sample: getSample('porch'), step: 'unknown', own }) })
    assert.ok(page.includes(message))
    return buttons(page)
  }
  assert.deepEqual(after(500), ['Try again', 'Choose another photo'])
  // the day's limits are for everybody together, so another photo would end here too
  assert.deepEqual(after(503), ['Back to the start'])
})
