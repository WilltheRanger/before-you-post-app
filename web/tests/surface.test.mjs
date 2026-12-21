import test from 'node:test'
import assert from 'node:assert/strict'

function board(light, wide = false) {
  const width = 240,
    height = 120,
    data = new Uint8ClampedArray(width * height * 4)
  const foreground = light ? 26 : 118,
    background = light ? 200 : 53
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      const i = y * width + x
      const base = y >= 31 && y < 89 && x >= 28 && x < 211
      const glyph = base && y >= 38 && y < 84 && x > 41 && x < 199 && x % 18 < 5
      const c = glyph ? foreground : base ? background + (x % 3) : light ? 31 : 200
      data.set([c, c + (base && !glyph ? 12 : 0), c, 255], i * 4)
    }
  const box = [(wide ? 25 : 37) / width, (wide ? 29 : 34) / height, 204 / width, 89 / height]
  return { width, height, data, hit: { kind: 'street_sign', box, text: 'SAMPLE RD' } }
}

for (const light of [true, false])
  test('recover the original sign surface on ' + (light ? 'paper' : 'dark paint'), async () => {
    const { restore } = await import('../src/worker/surface.ts')
    const image = board(light, true)
    const { width: w, height: h, data, hit } = image,
      original = data.slice(),
      mask = new Uint8Array(w * h)
    assert.ok(restore(data, w, h, hit, mask) > 0)
    for (let y = 40; y < 82; y++)
      for (let x = 42; x < 199; x++) {
        const i = y * w + x
        assert.ok(Math.abs(data[4 * i] - (light ? 200 : 53)) < 6)
        if (x % 18 < 5) assert.equal(mask[i], 1)
      }
    assert.ok(mask.reduce((a, b) => a + b, 0) / (w * h) < 0.16)
    for (let j = 0; j < mask.length; j++)
      if (j < 27 * w || j > 90 * w || !mask[j]) assert.equal(data[j * 4], original[j * 4])
  })

test('a plain surface or a barcode must not be reported as restored ink', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const image = board(false)
  const { width: w, height: h, data, hit } = image,
    mask = new Uint8Array(w * h)
  assert.equal(restore(data, w, h, { ...hit, kind: 'qr_code' }, mask), false)
  assert.equal(restore(data.fill(105), w, h, hit, mask), false)
  assert.ok(mask.every((v) => !v))
})

test('keep the plate category and never replace a plate with a shop sign', async () => {
  const { classify, standIn } = await import('../src/worker/regions.ts')
  assert.equal(classify('QQZ 74 X'), 'license_plate')
  assert.equal(standIn('license_plate', 'QQZ 74 X'), 'SAMPLE')
  assert.equal(classify('TICKET 01672'), 'business_name')
  assert.equal(classify('SAMPLE RD'), 'street_sign')
})

test('a single street name split from its suffix is still a single kind of clue', async () => {
  const { unique } = await import('../src/worker/regions.ts')
  const name = { kind: 'business_name', text: 'SAMPLE', box: [0.08, 0.2, 0.75, 0.68] }
  const suffix = { kind: 'street_sign', text: 'Ln', box: [0.8, 0.23, 0.88, 0.56] }
  const store = { kind: 'business_name', text: 'MART', box: [0.42, 0.78, 0.9, 0.89] }
  const items = unique([store, name, suffix])
  assert.equal(items.filter((h) => h.kind === 'street_sign').length, 2)
  assert.equal(items.find((h) => h.text === 'MART').kind, 'business_name')
})

test('paper reconstruction follows the page lighting and ignores the original code and neighbouring ink', async () => {
  const { paper } = await import('../src/worker/surface.ts')
  const w = 170,
    h = 100,
    box = [0.25, 0.32, 0.75, 0.68],
    mask = new Uint8Array(w * h)
  const make = (value) => {
    const p = new Uint8ClampedArray(4 * w * h)
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        const j = y * w + x
        mask[j] = +(x >= 40 && x <= 130 && y >= 30 && y <= 70)
        const c = mask[j] ? value : (y === 29 && x % 7 < 3) || x === 131 ? 16 : 178 + x * 0.25 + y * 0.12
        p.set([c, c + 5, c + 9, 255], 4 * j)
      }
    return p
  }
  const a = make(16),
    b = make(234),
    before = a.slice()
  assert.ok(paper(a, w, h, box, mask))
  assert.ok(paper(b, w, h, box, mask))
  assert.deepEqual(a, b)
  for (let j = 0; j < mask.length; j++) {
    if (!mask[j]) assert.equal(a[4 * j], before[4 * j])
    else assert.ok(Math.abs(a[4 * j] - (178 + (j % w) * 0.25 + Math.floor(j / w) * 0.12)) < 4)
  }
  assert.ok(!paper(a.fill(36), w, h, box, mask))
})

test('an ink edit that would exceed the remaining coverage budget is skipped intact', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const { width: w, height: h, data, hit } = board(false)
  const mask = new Uint8Array(w * h),
    before = data.slice()
  assert.equal(restore(data, w, h, hit, mask, 12), false)
  assert.deepEqual(data, before)
  assert.equal(mask.some(Boolean), false)
})

test('overlapping envelopes of separate lines on an angled ticket stay separate', async () => {
  const { unique, bounds } = await import('../src/worker/regions.ts')
  const line = (y, text) => {
    const quad = [
      [0.2, y],
      [0.73, y + 0.22],
      [0.72, y + 0.25],
      [0.19, y + 0.03],
    ]
    return { text, kind: 'business_name', box: bounds(quad), quad }
  }
  const rows = unique([line(0.24, 'TEST ONE'), line(0.29, 'TEST TWO')])
  assert.equal(rows.length, 2)
  assert.ok(rows.every((h) => h.quad))
})

test('a clipped tile and its original line keep the angled mask through deduplication', async () => {
  const { unique, bounds } = await import('../src/worker/regions.ts')
  const slice = (x, y) => {
    const quad = [
      [x, y],
      [x + 0.5, y + 0.12],
      [x + 0.48, y + 0.19],
      [x - 0.02, y + 0.07],
    ]
    return { text: 'TEST RD', kind: 'street_sign', box: bounds(quad), quad }
  }
  const [a, b] = [slice(0.2, 0.1), slice(0.23, 0.1072)]
  const items = unique([a, b])
  assert.equal(items.length, 1)
  assert.ok(items[0].quad)
  assert.ok(items[0].box[0] <= a.box[0] + 1e-6 && items[0].box[2] >= b.box[2] - 1e-6)
})

test('recover second ink colour and its faint shadow on a large painted sign', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const w = 380,
    h = 200,
    mask = new Uint8Array(w * h),
    p = new Uint8ClampedArray(4 * w * h)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const inside = x >= 68 && x < 322 && y >= 60 && y < 144
      const part = x % 36
      const tone = inside && part < 9 ? 176 : inside && part < 16 ? -6 : 0
      p.set([28 + tone, 65 + tone, 49 + tone, 255], (y * w + x) * 4)
    }
  const hit = { kind: 'street_sign', box: [0.14, 0.25, 0.87, 0.76], text: 'TEST RD' }
  assert.ok(restore(p, w, h, hit, mask))
  for (let y = 62; y < 142; y++)
    for (let x = 70; x < 320; x++) {
      assert.ok(Math.abs(p[4 * (y * w + x) + 1] - 65) <= 2)
    }
})

test('large display lettering spends the edit budget on ink before its surroundings', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const w = 560,
    h = 196,
    mask = new Uint8Array(w * h),
    data = new Uint8ClampedArray(w * h * 4)
  const hit = { kind: 'street_sign', box: [0.08, 0.17, 0.9, 0.83], text: 'EXAMPLE ST' }
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const letter = y >= 50 && y < 146 && x > 65 && x < 480 && x % 36 < 14
      const tone = letter ? 100 : 0
      data.set([14 + tone, 70 + tone, 61 + tone, 255], (y * w + x) * 4)
    }
  const limit = w * h * 0.2
  const count = restore(data, w, h, hit, mask, limit)
  assert.ok(count > 0 && count <= limit)
  for (let y = 50; y < 146; y++)
    for (let x = 66; x < 480; x++) {
      assert.ok(data[4 * (y * w + x) + 1] < 80)
    }
})
test('keep a narrow margin on a long angled ticket line', async () => {
  const { margin } = await import('../src/worker/surface.ts')
  const line = {
    box: [0.1, 0.1, 0.9, 0.9],
    quad: [
      [0.1, 0.13],
      [0.87, 0.1 + 0.77],
      [0.9, 0.9 - 0.06],
      [0.13, 0.1],
    ],
  }
  // A long diagonal 30 px thick has an axis-aligned envelope almost 800 px high.
  assert.ok(margin(line, 1000, 1000, true) <= 18)
  assert.ok(margin(line, 1000, 1000, true) > margin(line, 1000, 1000, false))
})

test('match cool paper near a tilted ticket edge, without streaking in the brighter sky', async () => {
  const { paper } = await import('../src/worker/surface.ts')
  const w = 280,
    h = 186,
    p = new Uint8ClampedArray(4 * w * h),
    mask = new Uint8Array(w * h)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const j = y * w + x,
        v = y + 0.5 * x - 142
      const onTicket = v >= 0 && v < 49 && x > 15 && x < 260
      const paper = 148 + x / 40
      mask[j] = +(v >= 6 && v < 41 && x > 29 && x < 246)
      p.set(
        mask[j] ? [5, 8, 12, 255] : onTicket ? [paper - 6, paper, paper + 15, 255] : [204, 200, 194, 255],
        4 * j,
      )
    }
  const before = p.slice()
  assert.ok(paper(p, w, h, [0.1, 0.12, 0.88, 0.92], mask))
  for (let j = 0; j < mask.length; j++) {
    if (mask[j]) assert.ok(Math.abs(p[4 * j + 1] - 148 - (j % w) / 40) < 5)
    else assert.equal(p[4 * j], before[4 * j])
  }
})
test('a reflective plate with thick dark lettering keeps its light background', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const w = 300,
    h = 140,
    p = new Uint8ClampedArray(4 * w * h),
    mask = new Uint8Array(w * h)
  const box = [0.1, 0.25, 0.9, 0.75],
    hit = { box, kind: 'license_plate', text: 'QQZ 76 X' }
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const value = x % 10 <= 5 && x >= 30 && x < 270 && y >= 35 && y < 105 ? 21 : 188 + (x % 5)
      p.set([value, value, value, 255], 4 * (w * y + x))
    }
  assert.ok(restore(p, w, h, hit, mask))
  for (let x = 32; x < 269; x++) assert.ok(p[4 * (70 * w + x)] >= 180)
})

test('multilingual street text and stacked name plates never become generic shop names', async () => {
  const { classify, unique, hard } = await import('../src/worker/regions.ts')
  for (const word of [
    'TESTSTRAAT',
    'Teststraße',
    'Rue de Test',
    'Calle Test',
    '123 示例路',
    'Testlaan',
    '测试街',
  ]) {
    assert.ok(hard(classify(word)), word)
  }
  const title = { kind: 'business_name', box: [0.19, 0.26, 0.58, 0.41], text: 'EXAMPLE' }
  const line = { kind: 'street_sign', box: [0.22, 0.42, 0.55, 0.54], text: 'STRAAT' }
  const neighbour = { kind: 'business_name', box: [0.59, 0.2, 0.75, 0.29], text: 'MART' }
  const hits = unique([title, line, neighbour])
  assert.equal(hits.find((h) => h.text === 'EXAMPLE').kind, 'street_sign')
  assert.equal(hits.find((h) => h.text === 'MART').kind, 'business_name')
})

test('separate lines use different stand-ins and tiny labels are just filled', async () => {
  const { standIn } = await import('../src/worker/regions.ts')
  const first = standIn('business_name', 'SAMPLE')
  const next = standIn('business_name', 'A SHOP', new Set([first]))
  assert.ok(first && next && next !== first)
  assert.equal(standIn('business_name', 'AB'), null)
})
test('a slightly darker reflective rim cannot replace the main plate colour estimate', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const w = 400,
    h = 120,
    p = new Uint8ClampedArray(4 * w * h),
    mask = new Uint8Array(w * h)
  const box = [0.1, 0.28, 0.9, 0.72],
    hit = { box, kind: 'license_plate', text: 'TEST 18' }
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const tone =
        x < 40 || x >= 360 || y < 34 || y >= 86
          ? 166
          : x % 20 < 4
            ? 166
            : x % 20 < 11
              ? 198
              : Math.round(32 + (x % 8) * 11)
      p.set([tone, tone, tone, 255], 4 * (w * y + x))
    }
  assert.ok(restore(p, w, h, hit, mask))
  for (let y = 35; y < 85; y++) for (let x = 42; x < 356; x++) assert.ok(p[4 * (w * y + x)] > 180)
})

test('flat signs have no letter-shaped change in texture when viewed at high contrast', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const { topUp } = await import('../src/worker/pixels.ts')
  const w = 504,
    h = 174
  const patch = [48 / w, 28 / h, 458 / w, 146 / h]
  const hit = { kind: 'street_sign', box: patch, text: 'SAMPLE ST' }
  const render = (offset) => {
    const data = new Uint8ClampedArray(w * h * 4)
    const ink = new Uint8Array(w * h),
      grain = new Uint8Array(w * h)
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const u = (x + offset) % 48
        const printed = x > 62 && x < 445 && y >= 40 && y < 135
        const paint = (((x * 6287) ^ (y * 3131)) % 7) - 3 + (y - 87) / 8
        const dv = printed && u < 14 ? 120 : printed && u < 20 ? paint - 6 : paint
        const colour = y < 32 || y >= 142 ? [188, 211, 225] : [20 + dv, 65 + dv, 52 + dv]
        data.set([...colour, 255], 4 * (w * y + x))
      }
    }
    assert.ok(restore(data, w, h, hit, ink, w * h * 0.25, grain))
    // The low-amplitude correction still participates in the scene check.
    assert.ok(ink.reduce((a, b) => a + b) <= w * h * 0.25)
    for (let j = 0; j < ink.length; j++) grain[j] |= ink[j]
    let seed = 291
    topUp(data, w, h, grain, () => (seed = (seed * 16807) % 2147483647) / 2147483647)
    assert.equal(data[(30 * w + 201) * 4], 188, 'the frame stays outside the repair')
    assert.ok(data[(120 * w + 210) * 4 + 1] - data[(51 * w + 210) * 4 + 1] > 5, 'retain the paint gradient')
    return { data, grain }
  }
  const a = render(0),
    b = render(24)
  let diff = 0,
    area = 0
  for (let y = 37; y < 138; y++)
    for (let x = 64; x < 440; x++) {
      const j = y * w + x
      diff += Math.abs(a.data[4 * j + 1] - b.data[4 * j + 1])
      area++
    }
  // Changing the printed word should not change the recovered texture.
  assert.ok(diff / area < 0.55, 'mean residual level ' + (diff / area).toFixed(2))
  for (let y = 37; y < 138; y++) for (let x = 64; x < 440; x++) assert.equal(a.grain[y * w + x], 1)
})

for (const polarity of [1, -1]) {
  test('a crossing plate and its bevel survive a sign fill, ink polarity ' + polarity, async () => {
    const { restore } = await import('../src/worker/surface.ts')
    const w = 420,
      h = 188
    const mask = new Uint8Array(w * h),
      grain = new Uint8Array(w * h)
    const pixels = new Uint8ClampedArray(w * h * 4)
    const hit = { kind: 'street_sign', text: 'EXAMPLE ST', box: [45 / w, 32 / h, 365 / w, 156 / h] }
    // A second plate runs in front of the lettering and joins a mounting
    // bracket. Reverse both the contrast and the direction of the overlap.
    const index = (x, y) => (polarity === 1 ? y : h - 1 - y) * w + x
    const edge = (x) => 113 + Math.round((x - 133) * 0.65)
    const paint = [22, 76, 58]
    const shade = (c) => (polarity === 1 ? c : 255 - c)
    for (let y = 0; y < h; y++)
      for (let x = 0; x < w; x++) {
        const letter = x >= 59 && x <= 350 && x % 34 < 10 && y >= 44 && y < 146
        const mount = y >= 151 && x >= 190 && x < 262
        const face = x >= 133 && y >= edge(x)
        // One antialiased stroke meets the bevel. A glint in the plate
        // matches the background briefly, but the bevel continues.
        const thinStroke = x === 146 && y >= 76
        const glint = x >= 158 && x <= 160 && y === edge(x) + 7
        let colour = paint
        if (face) {
          if (!glint) colour = y - edge(x) < 6 ? [76, 105, 99] : [9, 45, 35]
        } else if (mount) colour = [70, 90, 96]
        else if (thinStroke) colour = [90, 118, 112]
        else if (letter) colour = [154, 178, 170]
        pixels.set([...colour.map(shade), 255], index(x, y) * 4)
      }
    const before = pixels.slice()
    assert.ok(restore(pixels, w, h, hit, mask, w * h * 0.25, grain))
    for (let y = 44; y < 156; y++)
      for (let x = 59; x <= 350; x++) {
        const j = index(x, y)
        if ((x >= 133 && y >= edge(x)) || (y >= 151 && x >= 190 && x < 262)) {
          assert.equal(mask[j] | grain[j], 0, 'clipped hardware at ' + x + ',' + y)
          for (let k = 0; k < 3; k++) assert.equal(pixels[j * 4 + k], before[j * 4 + k])
        } else if ((x % 34 < 10 && y < 146) || (x === 146 && y >= 76))
          assert.ok(Math.abs(pixels[j * 4] - shade(paint[0])) <= 2, 'remaining ink at ' + x + ',' + y)
      }
  })
}

test('wires crossing the ends of a painted street sign stay in the sky after filling', async () => {
  const { restore } = await import('../src/worker/surface.ts')
  const w = 360,
    h = 150,
    mask = new Uint8Array(w * h),
    grain = new Uint8Array(w * h),
    pixels = new Uint8ClampedArray(w * h * 4)
  const hit = { kind: 'street_sign', text: 'SAMPLE RD', box: [60 / w, 39 / h, 302 / w, 106 / h] }
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const sign = x >= 74 && x < 287 && y >= 41 && y < 104
      const wire = Math.abs(y - 56 - 0.094 * x) < 3
      const glyph = y >= 48 && y <= 96 && x >= 78 && x < 284 && (x - 78) % 17 < 6
      const tone = sign ? (glyph ? [96, 111, 114] : [9, 50, 49]) : wire ? [61, 64, 62] : [188, 204, 207]
      pixels.set([...tone, 255], 4 * (y * w + x))
    }
  const before = pixels.slice()
  assert.ok(restore(pixels, w, h, hit, mask, w * h * 0.25, grain))
  for (let y = 48; y <= 96; y++)
    for (let x = 60; x <= 300; x++) {
      const i = 4 * (y * w + x)
      if (x < 74 || x >= 287) assert.equal(pixels[i + 1], before[i + 1], 'exterior at ' + x + ',' + y)
      else assert.ok(pixels[i + 1] < 54, 'text at ' + x + ',' + y)
    }
})
