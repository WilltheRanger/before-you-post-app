import assert from 'node:assert/strict'
import test from 'node:test'
import { components } from './render.mjs'

test('a message waits for the code that shows it, and one that was taken back meanwhile never shows', async (t) => {
  globalThis.requestAnimationFrame ??= (then) => setTimeout(then)
  const { load } = await components(t)
  const { listen, ready, toast } = await load('lib/toast.ts')
  const news = []
  listen((n) => news.push(n))
  toast.loading('Opening your photo', { id: 'opening' })
  toast.dismiss('opening')
  toast('Logged out')
  toast('Look for fixed-photo.jpg.', { duration: 8000 })
  const shown = await ready()
  assert.deepEqual(news, [{ Toaster: shown.Toaster }])
  assert.deepEqual(
    shown.toast.getToasts().map((m) => [m.title, m.duration]),
    [
      ['Logged out', undefined],
      ['Look for fixed-photo.jpg.', 8000],
    ],
  )
})

test('a message is still said when that code can’t be had', async (t) => {
  const { load } = await components(t, 'ui/toaster.tsx')
  const { listen, ready, toast } = await load('lib/toast.ts')
  const news = []
  listen((n) => news.push(n))
  toast('We couldn’t reach the checker.')
  await assert.rejects(ready())
  assert.deepEqual(news, [{ words: 'We couldn’t reach the checker.' }])
})
