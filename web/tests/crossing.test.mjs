import test from 'node:test'
import assert from 'node:assert/strict'
import { crossing, sideReading, recheckSide } from '../src/worker/crossing.ts'
import { bounds, unique } from '../src/worker/regions.ts'
import { restore } from '../src/worker/surface.ts'
import { reflectedLight } from '../src/worker/sign-paint.ts'

const w = 390,
  h = 270

test('a vertical crop of a known word does not stretch the ink mask into the mounting bracket', () => {
  const read = (text, x, y, r, b) => {
    const quad = [
      [x, y],
      [r, y],
      [r, b],
      [x, b],
    ]
    return { kind: 'business_name', text, quad, box: bounds(quad) }
  }
  const word = read('EXAMPLE', 0.1, 0.2, 0.75, 0.62)
  const suffix = { ...read('ST', 0.79, 0.23, 0.92, 0.56), kind: 'street_sign' }
  const clipped = read('exam', 0.11, 0.42, 0.49, 0.65)
  const [first] = unique([word, clipped, suffix]).filter((r) => r.text === word.text)
  assert.equal(first.kind, 'street_sign')
  assert.deepEqual(first.quad, word.quad)
  // The last letter on a cropped view can meet the tile boundary.
  const [noisy] = unique([word, { ...clipped, text: 'EXAMF' }])
  assert.deepEqual(noisy.quad, word.quad)
  const [number] = unique([word, { ...clipped, text: 'EXAM2' }])
  assert.ok(number.box[3] > word.box[3])
  const [unrelated] = unique([word, { ...clipped, text: 'PLAZA' }])
  assert.ok(unrelated.box[3] > word.box[3])
  const [longer] = unique([word, read('AMPLE', 0.45, 0.42, 0.79, 0.65)])
  assert.ok(longer.box[2] > word.box[2])
})

test('a horizontal lighting gradient does not leave a vertical seam on a foreshortened sign', () => {
  const p = new Uint8ClampedArray(w * h * 4)
  const index = (u, v) => Math.floor(90 + 60 * v) * w + Math.floor(100 + 120 * u)
  const paint = [16, 70, 58]
  for (let x = 0; x < w; x++) {
    const lift = Math.round(26 * ((x - 100) / 120 - 0.5))
    for (let y = 90; y < 150; y++) p.set([...paint.map((c) => c + lift), 255], 4 * (w * y + x))
  }
  const light = reflectedLight(p, 120, 60, index, paint)
  assert.ok(light)
  for (const u of [0, 0.25, 0.75, 1]) {
    assert.ok(Math.abs(light(u, 0.5, 1) - (70 + 26 * (u - 0.5))) < 3)
  }
})

test('a short suffix clipped by the detector loses the last two rows of ink but keeps its rim', () => {
  const data = new Uint8ClampedArray(w * h * 4),
    mask = new Uint8Array(w * h)
  const quad = [
    [94 / w, 84 / h],
    [130 / w, 84 / h],
    [130 / w, 110 / h],
    [94 / w, 110 / h],
  ]
  const suffix = { kind: 'street_sign', text: 'ST', quad, box: bounds(quad) }
  for (let x = 0; x < w; x++)
    for (let y = 0; y < h; y++) {
      const letter = x >= 98 && x < 126 && (x % 12 < 4 || y > 108) && y >= 84 && y < 112
      data.set(letter || y === 114 || y === 81 ? [164, 198, 183, 255] : [8, 70, 59, 255], (y * w + x) * 4)
    }
  assert.ok(restore(data, w, h, suffix, mask))
  for (let x = 98; x < 126; x++) {
    for (const y of [81, 114]) assert.equal(mask[y * w + x], 0)
    for (let y = 84; y < 112; y++) assert.ok(data[4 * (y * w + x)] < 15)
  }
})

test('the reflection across an angled blade continues through the former letters', () => {
  const data = new Uint8ClampedArray(w * h * 4),
    mask = new Uint8Array(w * h)
  const quad = [
    [140 / w, 84 / h],
    [211 / w, 129 / h],
    [211 / w, 189 / h],
    [140 / w, 144 / h],
  ]
  const blade = { kind: 'street_sign', text: 'TEST ST', quad, box: bounds(quad), oblique: true }
  const level = (x, y) => {
    const v = y - 84 - (45 * (x - 140)) / 71
    return Math.round(31 * Math.exp(-(((v - 14) / 9) ** 2)))
  }
  for (let x = 0; x < w; x++)
    for (let y = 0; y < h; y++) {
      const v = y - 84 - (45 * (x - 140)) / 71
      const letter = x >= 145 && x <= 206 && x % 13 < 4 && v >= 5 && v <= 55
      const s = level(x, y)
      const shadow = !letter && x >= 145 && x <= 206 && x % 13 === 4 && v >= 12 && v <= 49
      const rim = x >= 190 && v < 5 && v >= -10
      data.set(
        rim
          ? [89, 114, 142, 255]
          : letter
            ? [132, 166, 150, 255]
            : shadow
              ? [0, 15, 9, 255]
              : [4 + s, 47 + s, 38 + s, 255],
        (y * w + x) * 4,
      )
    }
  assert.ok(restore(data, w, h, blade, mask, w * h * 0.25, new Uint8Array(w * h)))
  for (let x = 192; x < 210; x++) {
    const y = Math.round(86 + (45 * (x - 140)) / 71)
    assert.equal(mask[y * w + x], 0, 'preserve the rim at the far end')
  }
  let error = 0,
    count = 0
  for (let x = 145; x <= 206; x++)
    for (let v = 6; v <= 54; v++) {
      const y = Math.round(84 + v + (45 * (x - 140)) / 71)
      const diff = Math.abs(data[4 * (y * w + x) + 1] - (47 + level(x, y)))
      if (v > 16 && v < 46) assert.ok(diff < 10, 'remaining shadow at ' + x + ',' + y)
      error += diff
      count++
    }
  assert.ok(error / count < 3, 'error ' + (error / count).toFixed(1))
})
const anchor = {
  kind: 'street_sign',
  text: 'EXAMPLE ST',
  quad: [
    [47 / w, 45 / h],
    [319 / w, 45 / h],
    [319 / w, 105 / h],
    [47 / w, 105 / h],
  ],
}
anchor.box = bounds(anchor.quad)

function image(slope, paint = [20, 76, 54], offset = 0) {
  const data = new Uint8ClampedArray(w * h * 4)
  for (let x = 0; x < w; x++)
    for (let y = 0; y < h; y++) {
      const v = y - Math.round(119 + slope * (x - 190))
      const primary = x >= 32 && x < 338 && y >= 41 && y < 110
      const secondary = x >= 152 + offset && x < 228 + offset && v >= 0 && v < 65
      const letter = secondary && x > 167 && x < 214 && x % 11 < 3 && v >= 13 && v < 52
      const post = x >= 180 && x < 194 && y >= 110
      let rgb = [124, 173, 213]
      if (post) rgb = [86, 90, 91]
      if (primary || secondary) rgb = paint
      if (letter) rgb = [139, 166, 156]
      data.set([...rgb, 255], 4 * (y * w + x))
    }
  return { width: w, height: h, data }
}

for (const slope of [-0.7, 0.62]) {
  test('a foreshortened street blade gets its own reading angle at slope ' + slope, () => {
    const view = crossing(image(slope), [anchor])
    assert.ok(view)
    assert.ok(Math.abs(view[0][0] * w - 152) < 5)
    assert.ok(Math.abs(view[1][0] * w - 228) < 5)
    assert.ok(Math.abs((view[1][1] - view[0][1]) * h - 76 * slope) < 8)
    const word = { kind: 'business_name', text: 'TEST', box: [0.15, 0.12, 0.65, 0.94] }
    const suffix = { kind: 'street_sign', text: 'ST', box: [0.67, 0.19, 0.88, 0.63] }
    assert.equal(sideReading(view, []), undefined)
    assert.equal(sideReading(view, [word]), undefined)
    assert.equal(sideReading(view, [suffix]), undefined)
    const onlySuffix = { ...suffix, text: 'AVENUE', box: [0.12, 0.13, 0.94, 0.86] }
    assert.equal(sideReading(view, [onlySuffix]), undefined)
    assert.equal(sideReading(view, [{ ...onlySuffix, text: 'EXAMPLE ST' }]).kind, 'street_sign')
    assert.equal(sideReading(view, [word, { ...suffix, reviewOnly: true }]), undefined)
    assert.equal(
      sideReading(view, [
        { ...word, box: [0.1, 0.1, 0.64, 0.38] },
        { ...suffix, box: [0.65, 0.55, 0.9, 0.96] },
      ]),
      undefined,
    )
    const read = sideReading(view, [suffix, word])
    assert.equal(read.kind, 'street_sign')
    assert.deepEqual(recheckSide(view, []), [])
    const partial = recheckSide(view, [word, { ...suffix, kind: 'house_number', text: '12' }])
    assert.deepEqual(
      partial.map((x) => x.kind),
      ['street_sign', 'house_number'],
    )
    assert.ok(partial.every((x) => x.reviewOnly && x.box[0] > 0.35 && x.box[2] < 0.62))
    assert.ok(read.box[0] * w > 152 && read.box[2] * w < 228)
    assert.ok(read.box[1] * h < 133 && read.box[3] * h > 172)
    assert.equal(crossing(image(slope), [anchor, read]), undefined)
  })
}

test('an unrelated panel, a post, a grey surface or ordinary parallel text cannot seed another read', () => {
  assert.equal(crossing(image(0), [anchor]), undefined)
  assert.equal(crossing(image(0.7, [83, 83, 83]), [anchor]), undefined)
  assert.equal(crossing(image(0.7), [{ ...anchor, kind: 'business_name' }]), undefined)
  assert.equal(crossing(image(0.7, [20, 76, 54], 155), [anchor]), undefined)
  assert.equal(crossing(image(0.7, [20, 76, 54], 350), [anchor]), undefined)
})
