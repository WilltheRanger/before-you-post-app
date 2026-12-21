import test from 'node:test'
import assert from 'node:assert/strict'

const w = 440,
  h = 300,
  n = w * h,
  tone = [146, 156, 173, 255]
const box = (l, t, r, b) => [l / w, t / h, r / w, b / h]
function ticket(seed) {
  const source = new Uint8ClampedArray(4 * n),
    fixed = new Uint8ClampedArray(4 * n),
    mask = new Uint8Array(n)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const j = y * w + x
      const page = x > 130 && x < 399 && y > 24 && y < 260
      const cover = (x - 133) ** 2 + (y - 170) ** 2 < 37 ** 2
      const seal = (x - 337) ** 2 + (y - 99) ** 2
      const stamp = Math.abs(seal - 625) < 78 || (x > 319 && x < 355 && y > 91 && y < 106 && x % 5 < 2)
      const code = x >= 206 && x < 281 && y >= 100 && y < 175
      const covered = (x >= 136 && x < 178 && y >= 127 && y < 154) || (x >= 153 && x < 190 && y >= 177 && y < 211)
      const paper = cover ? [171, 111, 102, 255] : page ? tone : [45, 47, 90, 255]
      const ink = code
        ? (x * y + seed) % 3 === 0
          ? [200, 54, 69, 255]
          : [4, 5, 6, 255]
        : stamp
          ? [157, 84, 113, 255]
          : paper
      source.set(ink, 4 * j)
      mask[j] = +(covered || code)
      fixed.set(mask[j] ? tone : ink, 4 * j)
    }
  const hits = [
    { kind: 'qr_code', box: box(206, 100, 281, 175) },
    { kind: 'map_or_address_text', box: box(136, 127, 178, 154) },
    { kind: 'business_name', box: box(153, 177, 190, 211) },
    { kind: 'house_number', box: box(182, 55, 222, 69) },
    { kind: 'business_name', box: box(206, 216, 292, 228) },
    { kind: 'business_name', box: box(152, 78, 228, 94) },
  ]
  return { source, fixed, mask, hits }
}

test('faded ink and narrow strokes beside a ticket code get filled without cutting through an occlusion', async () => {
  const { finishPage } = await import('../src/worker/document.ts')
  const run = (seed) => {
    const { source, fixed, mask, hits } = ticket(seed)
    const starts = fixed.slice()
    const patch = finishPage(source, fixed, w, h, hits, mask)
    for (let j = 0; j < n; j++) if (!mask[j]) assert.equal(starts[4 * j + 1], fixed[4 * j + 1])
    assert.ok(patch && patch[0] <= 312 / w && patch[2] >= 361 / w)
    for (let y = 72; y < 127; y++)
      for (let x = 310; x < 364; x++)
        assert.ok(Math.abs(fixed[(y * w + x) * 4 + 1] - tone[1]) < 6, 'ink at ' + x + ',' + y)
    for (let y = 141; y < 152; y++)
      for (let x = 137; x < 149; x++)
        assert.ok(fixed[(y * w + x) * 4 + 1] < 120, 'occluding object stays continuous')
    return fixed
  }
  assert.deepEqual(run(1), run(2), 'the original code cannot affect the final pixels')
})

test('leave sparse scenes, unrelated objects and pages without a credible paper surface alone', async () => {
  const { finishPage } = await import('../src/worker/document.ts')
  for (const mode of ['sparse', 'no-code', 'dark']) {
    const { source, fixed, hits, mask } = ticket(3)
    if (mode === 'dark') fixed.fill(45)
    const original = fixed.slice(),
      before = mask.slice()
    assert.equal(
      finishPage(
        source,
        fixed,
        w,
        h,
        mode === 'sparse' ? hits.slice(0, 1) : mode === 'no-code' ? hits.slice(1) : hits,
        mask,
      ),
      null,
    )
    assert.deepEqual(fixed, original)
    assert.deepEqual(mask, before)
  }
})

test('overprinted letters and stamps down to the bottom of the page cannot be restored by edge protection', async () => {
  const { finishPage } = await import('../src/worker/document.ts')
  const { source, fixed, mask, hits } = ticket(0)
  for (let y = 0; y < h; y++)
    for (let x = 185; x < 370; x++) {
      const i = y * w + x
      if (y >= 250) {
        const ink = x > 210 && x < 355 && y > 285 && x % 7 < 2
        source.set(ink ? [156, 101, 121, 255] : tone, 4 * i)
        fixed.set(source.subarray(4 * i, 4 * i + 4), 4 * i)
      }
      if (y > 52 && y < 85 && x < 350 && x % 5 < 3) {
        source.set([164, 71, 82, 255], 4 * i)
        if (y < 62) fixed.set([164, 71, 82, 255], 4 * i)
        else mask[i] = 1
      }
    }
  finishPage(source, fixed, w, h, hits, mask)
  for (let y = 53; y < 82; y++)
    for (let x = 185; x < 350; x++)
      assert.ok(fixed[4 * (y * w + x) + 1] > 145, 'no restored narrow ink at ' + x + ',' + y)
  for (let y = 286; y < h - 2; y++)
    for (let x = 210; x < 356; x++) assert.ok(fixed[4 * (y * w + x) + 1] > 145, 'clean stamp at ' + x + ',' + y)
})
test('optional paper cleanup is atomic when it would exceed the scene limit', async () => {
  const { finishPage } = await import('../src/worker/document.ts')
  const { source, fixed, hits, mask } = ticket(0)
  mask.fill(1, 0, Math.floor(n * 0.31))
  const before = mask.slice(),
    original = fixed.slice()
  assert.equal(finishPage(source, fixed, w, h, hits, mask), null)
  assert.deepEqual(before, mask)
  assert.deepEqual(original, fixed)
})
