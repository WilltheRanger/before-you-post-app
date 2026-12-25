import test from 'node:test'
import assert from 'node:assert/strict'
import { components } from './render.mjs'

test('the magnifier holds the place under the hand in its middle, and stops at the edge of the photo', async (t) => {
  const { load } = await components(t)
  const { start } = await load('components/ui/magnifier-lens.tsx')
  const [photo, zoom, size] = [500, 2, 150]
  const middle = (at) => (size / 2 - start(at, photo, zoom, size)) / zoom // of the lens, as a place in the photo
  for (const at of [40, 250, 460]) assert.equal(middle(at), at)
  for (let at = 0; at <= photo; at++) {
    const from = start(at, photo, zoom, size)
    assert.ok(from <= 0 && from + photo * zoom >= size, `bare at ${at}`)
  }
})

test('the row of photos moves by transforms alone, or the browser has to work out every frame of it', async (t) => {
  const { load, html } = await components(t)
  const { TiltedGridHero } = await load('components/ui/tilted-grid-hero.tsx')
  const [, frames] = /@keyframes tgh-o[^{]*{(.*?}})/.exec(html(TiltedGridHero, { images: [{ src: 'a.webp' }] }))
  const moved = frames.match(/[\w-]+(?=:)/g)
  assert.ok(moved.length > 1 && moved.every((property) => property === 'transform'), moved.join(', '))
})
