import test from 'node:test'
import assert from 'node:assert/strict'
import * as town from '../src/worker/town.ts'

function object(kind, colour, w = 512, h = 256) {
  const mask = new Uint8Array(64 * 64)
  for (let y = 20; y < 40; y++) mask.fill(1, y * 64 + 20, y * 64 + 30)
  const pixels = new Uint8ClampedArray(w * h * 4)
  const index = (x, y) => Math.floor((y * h) / 64) * w + Math.floor((x * w) / 64)
  const read = (x, y) => [...pixels.slice(index(x, y) * 4, index(x, y) * 4 + 3)]
  const paint = (x, y, rgb) => pixels.set(rgb, index(x, y) * 4)
  for (let i = 0; i < w * h; i++) pixels.set([...colour, 255], 4 * i)
  const hit = { kind, mask, box: [20 / 64, 20 / 64, 30 / 64, 40 / 64], canErase: true }
  return { pixels, hit, w, h, index, read, paint }
}

const light = ([r, g, b]) => 0.2126 * r + 0.7152 * g + 0.0722 * b
const distance = (a, b) => Math.max(...a.map((v, i) => Math.abs(v - b[i])))

test('a paint change preserves brightness and texture with a bounded shift and a soft inner edge', () => {
  const green = [20, 212, 34]
  const { pixels, hit, w, h, read, paint } = object('bin', green)
  const shadows = [8, 88, 21]
  paint(25, 28, shadows)
  const mask = new Uint8Array(w * h)
  town.recolour(pixels, w, h, hit, mask)
  const centre = read(25, 29)
  assert.ok(distance(centre, green) >= 24)
  assert.ok(distance(centre, green) <= 64)
  assert.ok(Math.abs(light(centre) - light(green)) < 1)
  assert.ok(Math.abs(light(read(25, 28)) - light(shadows)) < 1)
  assert.ok(distance(read(20, 29), green) < distance(centre, green) / 4)
  assert.deepEqual(read(19, 29), green)
  assert.ok(mask.some(Boolean))
  assert.equal(
    pixels.some((v, i) => i % 4 === 3 && v !== 255),
    false,
  )
})

test('a contrasting sliver of background inside a coarse boundary cell stays untouched', () => {
  const wall = [183, 130, 74]
  const green = [28, 141, 68]
  const { pixels, hit, w, h, read, index } = object('bin', wall)
  // The true edge ends five pixels before the right edge of the coarse cell.
  for (let y = 80; y < 160; y++) for (let x = 160; x < 235; x++) pixels.set(green, 4 * (y * w + x))
  const changed = new Uint8Array(w * h)
  town.recolour(pixels, w, h, hit, changed)
  assert.deepEqual(read(29.5, 31), wall)
  assert.equal(changed[index(29.5, 31)], 0)
  assert.notDeepEqual(read(27, 31), green)
})

test('a mask ending across continuous paint fades over several cells without a hard step', () => {
  for (const [kind, base, limit] of [
    ['bin', [31, 96, 219], 38],
    ['bin', [219, 21, 48], 38],
    ['sign', [231, 201, 46], 22],
  ]) {
    const { pixels, hit, w, h, read } = object(kind, base)
    town.recolour(pixels, w, h, hit)
    const values = Array.from({ length: 52 }, (_, i) => read(19 + i / 8, 30))
    assert.ok(distance(values.at(-1), base) >= 12)
    assert.ok(distance(values.at(-1), base) <= limit)
    assert.ok(distance(values[15], base) < distance(values.at(-1), base) * 0.3)
    for (let i = 1; i < values.length; i++) {
      assert.ok(distance(values[i - 1], values[i]) <= 4)
      assert.ok(Math.abs(light(values[i]) - light(base)) < 0.51)
    }
  }
})

test('traffic lights keep the lit colours, white glare and black shadows', () => {
  const { pixels, hit, w, h, read, paint, index } = object('signal', [105, 114, 130])
  const colours = [
    [232, 20, 14],
    [251, 174, 22],
    [7, 193, 86],
    [255, 255, 255],
    [0, 0, 0],
  ]
  colours.forEach((colour, i) => paint(25, 25 + i, colour))
  const changed = new Uint8Array(w * h)
  town.recolour(pixels, w, h, hit, changed)
  colours.forEach((colour, i) => {
    assert.deepEqual(read(25, 25 + i), colour)
    assert.equal(changed[index(25, 25 + i)], 0)
  })
  assert.equal(changed[index(25, 32)], 1)
})

test('a region containing only protected pixels cannot be credited as fixed', () => {
  const { pixels, hit, w, h } = object('signal', [228, 54, 21])
  const copy = pixels.slice()
  assert.equal(town.recolour(pixels, w, h, hit), 0)
  assert.deepEqual(pixels, copy)
})

test('a monochrome photo gains no isolated colour patch', () => {
  const { pixels, hit, w, h, paint } = object('sign', [148, 148, 148])
  for (let y = 20; y < 40; y += 0.25) paint(24, y, [18, 18, 18])
  const original = pixels.slice()
  const mask = new Uint8Array(w * h)
  assert.equal(town.recolour(pixels, w, h, hit, mask), 0)
  assert.deepEqual(pixels, original)
  assert.equal(mask.some(Boolean), false)
})

test('a lone editable speck in a protected light is left for review, with no stray pixels', () => {
  const { pixels, hit, w, h, paint } = object('signal', [212, 44, 15])
  paint(24, 30, [88, 91, 94])
  const original = pixels.slice()
  const mask = new Uint8Array(w * h)
  mask[1] = 1
  assert.equal(town.recolour(pixels, w, h, hit, mask), 0)
  assert.deepEqual(pixels, original)
  assert.equal(
    mask.reduce((a, b) => a + b),
    1,
  )
})

test('a painted edge follows the original colour break without an inset strip', () => {
  const green = [40, 108, 75]
  const { pixels, hit, w, h, read } = object('bin', [165, 139, 110])
  for (let y = 80; y < 160; y++) for (let x = 160; x < 240; x++) pixels.set(green, 4 * (y * w + x))
  town.recolour(pixels, w, h, hit)
  const middle = read(25, 30)
  // Follow green paint towards a muted teal, avoiding a brown patch.
  assert.ok(middle[1] > middle[0] && middle[2] > middle[0])
  assert.ok(distance(middle, green) >= 16)
  assert.ok(distance(middle, read(20, 30)) < 6)
  assert.deepEqual(read(19, 30), [165, 139, 110])
})

test('dim lamps and their glow keep their original hue', () => {
  const red = [82, 8, 12]
  const { pixels, hit, w, h, read } = object('signal', red)
  town.recolour(pixels, w, h, hit)
  assert.deepEqual(read(25, 30), red)
})

test('Max falls back to paint beside strong edges or an incomplete view', () => {
  const { pixels, hit, w, h } = object('bin', [130, 121, 99])
  // A compact object on a flat surface is removable.
  hit.box[3] = 31 / 64
  hit.mask.fill(0, 31 * 64)
  assert.equal(town.quietBackground(pixels, w, h, hit), true)
  for (let y = 0; y < h; y++) for (let x = 0; x < w * 0.4; x++) pixels.set([12, 49, 81], 4 * (y * w + x))
  assert.equal(town.quietBackground(pixels, w, h, hit), false)
  assert.equal(town.quietBackground(pixels, w, h, { ...hit, box: [0, 0, 0.1, 0.2] }), false)
})

test('Max keeps a sign with a thin pole or rail that would be left hanging', () => {
  for (const orientation of ['post', 'rail']) {
    const { pixels, hit, w, h } = object('sign', [185, 186, 184], 512, 512)
    assert.equal(town.quietBackground(pixels, w, h, hit), true)
    // Only two pixels wide and halfway between two mask-cell sample points.
    for (let v = 0; v < 44; v++) {
      for (const u of [0, 1]) {
        const x = orientation === 'post' ? 200 + u : 240 + v
        const y = orientation === 'post' ? 320 + v : 240 + u
        pixels.set([78, 83, 84], 4 * (y * w + x))
      }
    }
    assert.equal(town.quietBackground(pixels, w, h, hit), false)
  }
})

test('Max keeps fine texture that a fill would turn into a flat patch', () => {
  for (const size of [256, 512, 1024]) {
    const { pixels, hit, w, h } = object('sign', [185, 186, 184], size, size)
    for (const textured of [false, true]) {
      for (let y = 0; y < h; y++)
        for (let x = 0; x < w; x++) {
          // A gentle gradient tolerates grain. The thin stripes have the
          // same average tone and no single high-contrast rail.
          const stripe = (Math.floor((x * 256) / w) % 3 === 0 ? 1 : -1) * (textured ? 9 : 2)
          const value = 35 + (30 * y) / h + stripe
          pixels.set([value, value + 1, value + 2], 4 * (y * w + x))
        }
      assert.equal(town.quietBackground(pixels, w, h, hit), !textured)
    }
  }
})
