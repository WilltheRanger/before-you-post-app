import assert from 'node:assert/strict'
import test from 'node:test'

// Deliberately undecodable symbols. A visual detector should still recognise
// the repeated dark/light structure, even on a rotated boarding pass.
function stripes(angle, mode) {
  const width = 640,
    height = 420,
    data = new Uint8ClampedArray(width * height * 4)
  const co = Math.cos(angle),
    si = Math.sin(angle)
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++) {
      const u = (x - 270) * co + (y - 172) * si + 82,
        v = -(x - 270) * si + (y - 172) * co + 35
      const module = mode === 'coarse' ? 74 : mode === 'linear' ? 3 : 2
      const dark = (Math.floor(u / module) * 17 + Math.floor(v / (mode === 'linear' ? 100 : 6)) * 23) % 37 < 18
      const c = dark && u > 0 && v > 0 && u < 164 && v < 70 ? 30 : 229
      data.set([c, c, c, 255], 4 * (y * width + x))
    }
  return { width, height, data }
}
test('find damaged, rotated or vertical codes even without a readable payload', async () => {
  const { visualCodes } = await import('../src/worker/codes.ts')
  for (const [angle, mode] of [
    [0, 'linear'],
    [0.35, 'matrix'],
    [1.36, 'matrix'],
    [-0.25, 'linear'],
  ]) {
    const im = stripes(angle, mode)
    const codes = visualCodes(im)
    assert.equal(codes.length, 1, 'angle ' + angle)
    const [l, t, r, b] = codes[0].box
    assert.ok(l < 0.415 && r > 0.415 && t < 0.41 && b > 0.41)
    assert.ok((r - l) * (b - t) < 0.17)
    assert.equal(codes[0].quad.length, 4)
    assert.ok(!('text' in codes[0]))
  }
})

test('plain page, border, and sparse lettering do not trigger a code repair', async () => {
  const { visualCodes } = await import('../src/worker/codes.ts')
  const image = stripes(0.1, 'coarse')
  assert.deepEqual(visualCodes(image), [])
  image.data.fill(245)
  assert.deepEqual(visualCodes(image), [])
})

test('a confirmed code takes priority over an overlapping text fragment', async () => {
  const { unique } = await import('../src/worker/regions.ts')
  const code = { kind: 'qr_code', box: [0.1, 0.1, 0.28, 0.23] }
  const number = { kind: 'house_number', box: [0.13, 0.13, 0.18, 0.16] }
  const hits = unique([number, code])
  assert.ok(hits.some((hit) => hit.kind === 'qr_code'))
})

test('a textured dark tabletop beside a paper ticket is left untouched', async () => {
  const { visualCodes } = await import('../src/worker/codes.ts')
  const im = stripes(0.25, 'matrix')
  for (let j = 0; j < im.data.length; j += 4) {
    const x = (j / 4) % im.width
    const ink = im.data[j] < 120
    const c = x > 440 ? 235 : ink ? 19 : 125
    im.data.fill(c, j, j + 3)
  }
  assert.equal(visualCodes(im).length, 0)
})

test('include the quiet guard bars past a skewed dense payload', async () => {
  const { visualCodes } = await import('../src/worker/codes.ts')
  const im = stripes(0, 'matrix')
  for (let y = 137; y < 207; y++)
    for (let x = 354; x < 381; x++) {
      const i = 4 * (y * im.width + x)
      if ((x - 354) % 10 < 4) im.data.fill(22, i, i + 3)
    }
  const codes = visualCodes(im)
  assert.equal(codes.length, 1)
  assert.ok(codes[0].box[2] * im.width >= 377)
})
test('a foreshortened QR code keeps the same symbol family as its detector', async () => {
  const { symbolFormat } = await import('../src/worker/codes.ts')
  assert.equal(symbolFormat('qr_code', 147, 104), 'QRCode')
  assert.equal(symbolFormat('boarding_pass', 110, 86), 'PDF417')
  assert.equal(symbolFormat('qr_code', 235, 43), 'PDF417')
})
