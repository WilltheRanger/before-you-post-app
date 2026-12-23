import test from 'node:test'
import assert from 'node:assert/strict'

const { crop } = await import('../src/lib/crop.ts')
const PHOTO = [928, 1152]

test('a close-up keeps the shape of its frame and stays inside the photo, however large the clue', () => {
  const house = { x: 34.5, y: 8.9, w: 65.5, h: 71.5 } // the porch's own answer: a third of the photo and more
  const sign = { x: 2.2, y: 20.3, w: 35.9, h: 7.3 }
  const pole = { x: 90, y: 0, w: 4, h: 100 }
  for (const rect of [house, sign, pole])
    for (const aspect of [7 / 4, 3.5625]) {
      const v = crop(rect, PHOTO, aspect)
      assert.ok(Math.abs(v.w / v.h - aspect) < 1e-9, `${v.w} by ${v.h}`)
      assert.ok(v.x >= 0 && v.y >= 0 && v.x + v.w <= PHOTO[0] + 1e-9 && v.y + v.h <= PHOTO[1] + 1e-9)
    }
})

test('a small clue is shown whole, with room round it', () => {
  const rect = { x: 71.1, y: 48.3, w: 7.6, h: 2.6 }
  const v = crop(rect, PHOTO, 7 / 4)
  const [x, y, w, h] = [(rect.x / 100) * 928, (rect.y / 100) * 1152, (rect.w / 100) * 928, (rect.h / 100) * 1152]
  assert.ok(v.x < x && v.y < y && v.x + v.w > x + w && v.y + v.h > y + h)
  assert.ok(v.w < w * 1.36)
})
