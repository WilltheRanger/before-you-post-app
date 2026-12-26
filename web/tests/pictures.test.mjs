import test from 'node:test'
import assert from 'node:assert/strict'
import { components } from './render.mjs'

test('the row of photos moves by transforms alone, or the browser has to work out every frame of it', async (t) => {
  const { load, html } = await components(t)
  const { TiltedGridHero } = await load('components/ui/tilted-grid-hero.tsx')
  const [, frames] = /@keyframes tgh-o[^{]*{(.*?}})/.exec(html(TiltedGridHero, { images: [{ src: 'a.webp' }] }))
  const moved = frames.match(/[\w-]+(?=:)/g)
  assert.ok(moved.length > 1 && moved.every((property) => property === 'transform'), moved.join(', '))
})
