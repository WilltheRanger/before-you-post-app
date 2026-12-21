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

test('a nearby colour break cannot force a sharp cutoff across continuous paint', () => {
  const green = [40, 140, 72]
  for (const [edge, step] of [
    [160, -1],
    [239, 1],
  ]) {
    const { pixels, hit, w, h, read } = object('bin', green)
    // A strip just beyond the mask trips the coarse edge samples. The
    // original paint continues for two pixels past the actual mask edge.
    for (let y = 80; y < 160; y++)
      for (let d = 3; d <= 6; d++) pixels.set([181, 121, 94], 4 * (y * w + edge + step * d))
    town.recolour(pixels, w, h, hit)
    const at = (d) => read((edge + step * d) / 8, 30)
    assert.deepEqual(at(1), green)
    assert.ok(distance(at(-30), green) >= 18)
    for (let d = 0; d >= -30; d--) {
      assert.ok(distance(at(d + 1), at(d)) <= 4)
      assert.ok(Math.abs(light(at(d)) - light(green)) < 0.51)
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

test('a small colour badge or weak colour cast cannot add a blue patch to an otherwise grey image', () => {
  for (const colour of [
    [149, 149, 149],
    [151, 147, 144],
  ]) {
    const { pixels, hit, w, h } = object('bin', colour, 256, 256)
    for (let y = 6; y < 22; y++) for (let x = 6; x < 22; x++) pixels.set([225, 33, 132], 4 * (y * w + x))
    const copy = pixels.slice()
    const edits = town.applyTown({ data: pixels, width: w, height: h }, copy, [hit], false, 0.25)
    assert.equal(edits.recoloured.length, 0)
    assert.deepEqual(edits.skipped, [hit])
    assert.equal(edits.edited.some(Boolean), false)
    assert.deepEqual(copy, pixels)
  }
})

test('a coloured bin against grey surroundings can still be recoloured', () => {
  const { pixels, hit, w, h, read } = object('bin', [144, 144, 144], 256, 256)
  const paint = [20, 112, 48]
  for (let y = 80; y < 160; y++) for (let x = 80; x < 120; x++) pixels.set(paint, 4 * (y * w + x))
  assert.ok(town.recolour(pixels, w, h, hit) > 0)
  assert.ok(distance(read(25, 30), paint) >= 20)
  assert.deepEqual(read(19, 30), [144, 144, 144])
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

test('a subtle colour gradient stays smooth across the red and lamp protections', () => {
  for (const kind of ['sign', 'bin', 'signal']) {
    const { pixels, hit, w, h, index } = object(kind, [124, 100, 100])
    const start = index(23, 29)
    for (let i = 0; i < 35; i++) pixels[4 * (start + i)] = 108 + i
    const original = pixels.slice()
    town.recolour(pixels, w, h, hit)
    for (let i = 1; i < 35; i++) {
      const j = 4 * (start + i)
      const colour = pixels.slice(j, j + 3)
      if (kind === 'signal' && original[j] > 126) assert.deepEqual(colour, original.slice(j, j + 3))
      assert.ok(distance(colour, pixels.slice(j - 4, j - 1)) <= 3, kind)
    }
  }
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

test('town edits respect earlier text repairs, remaining budget and actual pixels changed', () => {
  const { pixels, hit, w, h } = object('bin', [73, 158, 96])
  const input = { data: pixels, width: w, height: h }
  const output = pixels.slice()
  const text = { kind: 'business_name', box: hit.box }
  const overlap = town.applyTown(input, output, [hit], false, 0.25, [text])
  assert.equal(overlap.recoloured.length + overlap.skipped.length + overlap.filled.length, 0)
  assert.deepEqual(town.applyTown(input, output, [hit], false, 0.01).skipped, [hit])
  const max = town.applyTown(input, output, [hit], true, 0.25)
  assert.deepEqual(max.filled, [hit])
  assert.deepEqual(output, pixels)
  const normal = town.applyTown(input, output, [hit, hit], false, 0.25)
  assert.deepEqual(normal.recoloured, [hit])
  assert.deepEqual(normal.skipped, [hit])
  assert.ok(normal.edited.some(Boolean))
  for (let j = 0; j < w * h; j++) {
    const offset = 4 * j
    const changed = [0, 1, 2].some((k) => output[offset + k] !== pixels[offset + k])
    assert.equal(normal.edited[j], Number(changed))
  }
})

test('a zoom reading of a lamp stack remains reviewable but cannot trigger a fill', () => {
  const { pixels, hit, w, h } = object('signal', [34, 33, 35], 256, 256)
  for (let y = 80; y < 160; y++)
    for (let x = 80; x < 120; x++)
      if ((x - 100) ** 2 + (y - 96) ** 2 < 12 ** 2) pixels.set([227, 38, 28], 4 * (y * w + x))
  const source = { data: pixels, width: w, height: h }
  const reading = {
    kind: 'business_name',
    box: hit.box,
    quad: [
      [0.32, 0.32],
      [0.46, 0.32],
      [0.46, 0.61],
      [0.32, 0.61],
    ],
    text: 'OOO',
  }
  for (const known of [hit, { kind: 'signal', box: hit.box, action: 'recoloured' }]) {
    const [guarded] = town.protectLamps(source, [reading], [known])
    assert.deepEqual(guarded, { ...reading, reviewOnly: true })
    const result = town.applyTown(source, pixels.slice(), [hit], false, 0.25, [guarded])
    assert.deepEqual(result.recoloured, [hit])
    assert.equal(reading.reviewOnly, undefined)
  }
  const real = [
    { ...reading, box: [0.06, 0.45, 0.42, 0.48] },
    { ...reading, text: 'COFFEE' },
    { ...reading, kind: 'house_number', text: '123' },
    { ...reading, kind: 'street_sign' },
    { ...reading, kind: 'map_or_address_text' },
    { ...reading, quad: undefined },
  ]
  assert.deepEqual(town.protectLamps(source, real, [hit]), real)
  assert.deepEqual(town.protectLamps(source, [reading], [{ ...hit, kind: 'sign' }]), [reading])
  pixels.fill(100)
  assert.deepEqual(town.protectLamps(source, [reading], [hit]), [reading])
})

function lamps(horizontal = false) {
  const w = 256,
    h = 256,
    pixels = new Uint8ClampedArray(w * h * 4)
  const box = (l, t, r, b) => (horizontal ? [t, l, b, r] : [l, t, r, b]).map((x) => x / 256)
  const offset = (x, y) => (horizontal ? 4 * (x * w + y) : 4 * (y * w + x))
  const lamps = [
    [74, 74, 74],
    [50, 51, 51],
    [33, 39, 45],
  ]
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const i = Math.floor((y - 48) / 48)
      const lens = lamps[i] && (x - 128) ** 2 + (y - 72 - i * 48) ** 2 <= 17 ** 2
      const dark = x >= 98 && x < 158 && y >= 40 && y < 200
      pixels.set([...(lens ? lamps[i] : dark ? [24, 24, 24] : [140, 174, 200]), 255], offset(x, y))
    }
  const bounds = box(98, 40, 158, 200)
  const mask = new Uint8Array(64 * 64)
  for (let y = 10; y < 50; y++) for (let x = 24; x < 40; x++) mask[horizontal ? 64 * x + y : 64 * y + x] = 1
  const signal = { kind: 'signal', box: bounds, mask, canErase: false }
  const read = (kind, text, b) => {
    const [l, t, r, v] = b
    return {
      kind,
      text,
      box: b,
      quad: [
        [l, t],
        [r, t],
        [r, v],
        [l, v],
      ],
    }
  }
  return { source: { width: w, height: h, data: pixels }, signal, read, box, offset }
}

test('unlit lenses survive a zoom reading and keep the original warning, including a possible digit', () => {
  for (const horizontal of [false, true]) {
    const { source, signal, read, box } = lamps(horizontal)
    const possible = [
      read('business_name', 'OOO', box(100, 48, 156, 182)),
      read('business_name', 'oo', box(101, 131, 155, 198)),
      read('house_number', '0', box(110, 150, 145, 186)),
    ]
    const protectedHits = town.protectLamps(source, possible, [signal])
    assert.deepEqual(
      protectedHits,
      possible.map((r) => ({ ...r, reviewOnly: true })),
    )
    const words = [
      read('street_sign', 'ST', box(101, 131, 155, 198)),
      read('house_number', '800', box(110, 150, 145, 186)),
      read('business_name', 'STORE', box(100, 48, 156, 182)),
      read('business_name', 'CAFE', box(105, 80, 151, 98)),
      read('house_number', '9', box(111, 80, 137, 102)),
      read('house_number', '0', box(104, 80, 108, 85)),
    ]
    assert.deepEqual(town.protectLamps(source, words, [signal]), words)
    source.data.fill(26)
    assert.deepEqual(town.protectLamps(source, possible, [signal]), possible)
  }
})

test('unlit and low-chroma lens colours stay unchanged when painting a housing', () => {
  const { source, signal, offset } = lamps()
  const p = source.data.slice()
  assert.ok(town.recolour(p, source.width, source.height, signal) > 0)
  for (const y of [72, 120, 168])
    for (const x of [120, 128, 136]) {
      const i = offset(x, y)
      assert.deepEqual(p.slice(i, i + 4), source.data.slice(i, i + 4))
    }
})

test('near-black signal details cannot acquire a blue cast when their lenses are too faint to resolve', () => {
  const { source, signal, offset } = lamps()
  for (let y = 40; y < 200; y++) for (let x = 98; x < 158; x++) source.data.set([6, 6, 6], offset(x, y))
  for (let y = 106; y < 134; y++) for (let x = 115; x < 141; x++) source.data.set([12, 10, 6], offset(x, y))
  const p = source.data.slice()
  town.recolour(p, source.width, source.height, signal)
  for (let y = 45; y < 196; y++) {
    const start = offset(103, y),
      end = offset(153, y)
    assert.deepEqual(p.slice(start, end), source.data.slice(start, end))
  }
})

test('an overlapping OCR line cannot displace a skipped object before the final zoom', async () => {
  const { unique, hard } = await import('../src/worker/regions.ts')
  const { residual, review } = await import('../src/worker/recheck.ts')
  const { source, signal, read, box } = lamps()
  const text = read('business_name', 'OOO', box(97, 40, 159, 199))
  const number = read('house_number', '0', box(110, 150, 145, 186))
  for (const reading of [text, number]) {
    const final = unique([reading, signal])
    assert.equal(final.length, 2)
    assert.ok(final.some((h) => h.kind === 'signal' && h.mask === signal.mask))
    assert.ok(final.some((h) => h.kind === reading.kind && h.quad === reading.quad))
  }
  const remaining = town.protectLamps(source, [number], [signal])
  assert.equal(remaining[0].reviewOnly, true)
  const blocking = residual(remaining, [], true, false)
  assert.equal(blocking.length, 1)
  assert.equal(hard(blocking[0].kind), true)
  assert.deepEqual(review([], blocking), [{ kind: 'house_number', box: number.box, action: 'remaining' }])
})
