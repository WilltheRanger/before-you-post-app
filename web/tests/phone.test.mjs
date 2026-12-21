import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, statSync } from 'node:fs'

test('phone runtime has same-origin OCR, WASM and fill shards within the Pages limit', () => {
  for (const file of [
    'det.tar',
    'rec.tar',
    'fill.0',
    'fill.1',
    'ort-wasm-simd-threaded.wasm',
    'zxing_full.wasm',
  ]) {
    const path = new URL('../public/models/' + file, import.meta.url)
    assert.ok(existsSync(path), file)
    assert.ok(statSync(path).size < 25 * 1024 * 1024)
  }
})

test('readable numbers and mixed addresses block even when the phone cannot place them', async () => {
  const { classify, hard } = await import('../src/worker/regions.ts')
  for (const text of ['7', '  02871B', '12 EXAMPLE ST', 'QZ Ave.', '209-555-0184', 'https://example.invalid']) {
    assert.ok(hard(classify(text)), text)
  }
  assert.equal(classify('SAMPLE MART'), 'business_name')
})

test('a stand-in does not repeat a number or invent a street or business address', async () => {
  const { standIn } = await import('../src/worker/regions.ts')
  for (let i = 0; i < 60; i++) {
    const out = standIn('house_number', '8876')
    assert.match(out, /^[1-9][0-9]{3}$/)
    assert.notEqual(out, '8876')
  }
  assert.equal(standIn('street_sign', 'Test St'), null)
  assert.equal(standIn('map_or_address_text', '101 TEST AVE'), null)
  assert.notEqual(standIn('business_name', 'OPEN'), 'OPEN')
})

test('repeated tile detections merge but adjacent clues stay separate', async () => {
  const { unique } = await import('../src/worker/regions.ts')
  const a = { kind: 'street_sign', box: [0.2, 0.2, 0.4, 0.3], text: 'Test St' }
  const b = { kind: 'business_name', box: [0.21, 0.21, 0.39, 0.3], text: 'Test' }
  const c = { kind: 'house_number', box: [0.43, 0.2, 0.45, 0.3], text: '1' }
  const regions = unique([b, c, a])
  assert.equal(regions.length, 2)
  assert.ok(regions.some((r) => r.kind === 'street_sign'))
  assert.ok(regions.some((r) => r.kind === 'house_number'))
})

test('crop removes every leaking box, keeps the largest view and refuses tiny cuts', async () => {
  const { suggestCrop } = await import('../src/worker/regions.ts')
  const result = suggestCrop([
    [0, 0.1, 0.12, 0.9],
    [0.5, 0.9, 1, 0.99],
  ])
  assert.ok(result[0] > 0.12 && result[3] < 0.9 && result[1] === 0 && result[2] === 1)
  assert.equal(suggestCrop([[0.05, 0.05, 0.95, 0.95]]), null)
  assert.equal(suggestCrop([]), null)
})

test('a masked fill cannot sample the original glyphs or modify outside pixels', async () => {
  const { fill, topUp } = await import('../src/worker/pixels.ts')
  const w = 80,
    h = 64,
    mask = new Uint8Array(w * h)
  function wall(value) {
    const p = new Uint8ClampedArray(w * h * 4)
    for (let i = 0; i < mask.length; i++) {
      const x = i % w,
        y = Math.floor(i / w)
      mask[i] = +(x >= 20 && x < 47 && y >= 17 && y < 40)
      p.set([...(mask[i] ? [value, value, value] : [102 + x, 133 + y, 165 + (i % 7)]), 255], i * 4)
    }
    return p
  }
  const a = wall(0),
    b = wall(255),
    orig = a.slice()
  fill(a, w, h, mask)
  fill(b, w, h, mask)
  assert.deepEqual(a, b)
  assert.ok(a[4 * (25 * w + 30)] >= 120 && a[4 * (25 * w + 30)] <= 146)
  topUp(a, w, h, mask, () => 0.73)
  for (let i = 0; i < mask.length; i++)
    if (!mask[i]) assert.deepEqual(a.slice(i * 4, i * 4 + 4), orig.slice(i * 4, i * 4 + 4))
})

test('scene check ignores edits inside the mask but rejects shifts, changed colours and oversize edits', async () => {
  const { consistent } = await import('../src/worker/pixels.ts')
  const w = 48,
    h = 48,
    original = new Uint8ClampedArray(w * h * 4).fill(156),
    copy = original.slice()
  const mask = new Uint8Array(w * h)
  mask.fill(1, 100, 170)
  copy.fill(60, 400, 680)
  assert.equal(consistent(original, copy, w, h, mask), true)
  copy.fill(220, 0, 4 * 100)
  assert.equal(consistent(original, copy, w, h, mask), false)
  assert.equal(consistent(original, original.slice(4), w, h, mask), false)
  assert.equal(consistent(original, original, w, h, mask.fill(1)), false)
})

test('town segmentation keeps the predicted silhouette, rather than recolouring its bounding box', async () => {
  const { components, recolour } = await import('../src/worker/town.ts')
  const maps = new Float32Array(6 * 64 * 64)
  maps.fill(1, 0, 4096)
  for (let y = 20; y < 31; y++)
    for (let x = 10; x < 20; x++) {
      if (x >= 16 && y < 25) continue
      maps[64 * y + x] = 0
      maps[4096 + 64 * y + x] = 0.97
    }
  const items = components(maps)
  assert.equal(items.length, 1)
  assert.equal(items[0].kind, 'bin')
  const p = new Uint8ClampedArray(4096 * 4)
  for (let i = 0; i < 4096; i++) p.set([42, 205, 73, 255], i * 4)
  const initial = p.slice()
  recolour(p, 64, 64, items[0])
  const read = (a, x, y) => a.slice((y * 64 + x) * 4, (y * 64 + x) * 4 + 3)
  assert.deepEqual(read(p, 18, 22), read(initial, 18, 22))
  assert.notDeepEqual(read(p, 13, 25), read(initial, 13, 25))
  assert.deepEqual(read(p, 6, 40), read(initial, 6, 40))
})

test('location matching rejects missing, stale, remote and inaccurate readings', async () => {
  const { permittedPosition } = await import('../src/worker/regions.ts')
  const gps = { latitude: 1.234567, longitude: 2.345678, accuracy: 5, timestamp: 100000 }
  assert.ok(permittedPosition(gps, gps, false, 100000))
  assert.notEqual(permittedPosition(gps, gps, false, 100000).latitude, gps.latitude)
  assert.equal(permittedPosition(gps, null, false, 100000), null)
  assert.equal(permittedPosition(gps, { ...gps, latitude: 3 }, false, 100000), null)
  assert.equal(permittedPosition(gps, null, true, 300000), null)
  assert.equal(permittedPosition({ ...gps, accuracy: 900 }, null, true, 100000), null)
  assert.ok(permittedPosition(gps, null, true, 100000))
})

test('flat signs stay on the analytic path and a patterned wall uses the neural fill', async () => {
  const { textured } = await import('../src/worker/pixels.ts')
  const w = 192,
    h = 120,
    rgb = new Uint8ClampedArray(4 * w * h),
    mask = new Uint8Array(w * h)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const i = y * w + x
      mask[i] = +(x > 26 && x < 160 && y > 67 && y < 97)
      const c = mask[i] ? 248 : 75 + (i % 4)
      rgb.set([c, c, c, 255], 4 * i)
    }
  assert.equal(textured(rgb, w, h, mask, [0.15, 0.57, 0.8, 0.81]), false)
  for (let i = 0; i < mask.length; i++) if (!mask[i] && Math.floor(i / 4) % 2) rgb.set([15, 23, 123], 4 * i)
  assert.equal(textured(rgb, w, h, mask, [0.15, 0.57, 0.8, 0.81]), true)
})

test('a Max town edit erases the silhouette and one-cell fringe, not the corners of its box', async () => {
  const { silhouette } = await import('../src/worker/town.ts')
  const mask = new Uint8Array(64 * 64)
  for (let y = 15; y < 30; y++) for (let x = 10; x < 24; x++) if (x < 17 || y > 23) mask[y * 64 + x] = 1
  const grown = silhouette(128, 128, { kind: 'bin', mask, box: [10 / 64, 15 / 64, 24 / 64, 30 / 64] })
  assert.equal(grown[128 * 36 + 23], 1)
  assert.equal(grown[128 * 36 + 19], 1)
  assert.equal(grown[128 * 36 + 45], 0)
  assert.equal(grown[128 * 56 + 40], 1)
  assert.equal(grown[0], 0)
})
test('a neural fill keeps the local palette even when a generator adds an unrelated colour', async () => {
  const { blendTexture } = await import('../src/worker/pixels.ts')
  const before = [36, 86, 70, 255, 36, 86, 70, 255, 36, 86, 70, 255]
  const p = new Uint8ClampedArray(before)
  const made = new Uint8ClampedArray([232, 70, 8, 255, 52, 96, 81, 255, 44, 80, 67, 255])
  blendTexture(p, 0, made, 0)
  assert.ok(Math.abs(p[0] - p[1] + 50) < 22)
  assert.ok(Math.abs(p[1] - p[2] - 16) < 22)
  blendTexture(p, 4, made, 4)
  assert.deepEqual(p.slice(4, 8), made.slice(4, 8))
  assert.deepEqual(p.slice(8), new Uint8ClampedArray(before.slice(8)))
})

test('Max follows a supported object edge without enlarging the recolour or erasing the entire border', async () => {
  const { components, silhouette } = await import('../src/worker/town.ts')
  const base = new Float32Array(4096 * 6),
    zoom = base.slice()
  for (let y = 12; y < 23; y++) for (let x = 12; x < 23; x++) base[4096 + 64 * y + x] = 0.999
  base[4096 + 64 * 17 + 10] = 0.68
  base[4096 + 64 * 17 + 24] = 0.1
  zoom[4096 + 64 * 23 + 32] = 0.92
  const [hit] = components(base, [zoom])
  assert.equal(hit.mask[64 * 17 + 10], 0)
  assert.equal(hit.mask[64 * 17 + 24], 0)
  const changed = silhouette(64, 64, hit)
  assert.equal(changed[64 * 17 + 10], 1)
  assert.equal(changed[64 * 17 + 24], 1)
  assert.equal(changed[64 * 12 + 24], 0)
  assert.equal(changed[64 * 17 + 9], 0)
})

test('a strong detached tip of the same object gets the same one-cell margin as the main shape', async () => {
  const { components, silhouette } = await import('../src/worker/town.ts')
  const base = new Float32Array(4096 * 6)
  for (let y = 12; y < 23; y++) for (let x = 12; x < 23; x++) base[4096 + 64 * y + x] = 0.999
  base[4096 + 64 * 10 + 17] = 0.9
  base[4096 + 64 * 7 + 17] = 0.995
  const [hit] = components(base, [new Float32Array(base.length)])
  const changed = silhouette(64, 64, hit)
  assert.equal(changed[64 * 9 + 17], 1)
  assert.equal(changed[64 * 7 + 17], 0)
  assert.equal(changed[64 * 9 + 12], 0)
})

test('Max carries the fill past a connected lip that the close view sees best', async () => {
  const { components, silhouette } = await import('../src/worker/town.ts')
  const base = new Float32Array(6 * 4096),
    zoom = base.slice()
  for (let y = 14; y < 26; y++) for (let x = 18; x < 26; x++) base[4096 + y * 64 + x] = 0.99
  base[4096 + 17 * 64 + 17] = 0.62
  base[4096 + 17 * 64 + 16] = 0.06
  zoom[4096 + 23 * 64 + 23] = 0.92
  zoom[4096 + 23 * 64 + 22] = 0.87
  const [found] = components(base, [zoom])
  const erased = silhouette(64, 64, found)
  assert.equal(found.mask[17 * 64 + 16], 0)
  assert.equal(erased[17 * 64 + 15], 1)
  assert.equal(erased[17 * 64 + 14], 0)
  assert.equal(erased[22 * 64 + 15], 0)
})

test('the high resolution fringe includes antialiased edge pixels without widening the whole object', async () => {
  const { silhouette } = await import('../src/worker/town.ts')
  const mask = new Uint8Array(64 * 64)
  mask[12 * 64 + 12] = 1
  const edge = 12 * 64 + 14
  const filled = silhouette(768, 768, { kind: 'bin', mask, fringe: [edge] })
  assert.equal(filled[150 * 768 + 185], 1)
  assert.equal(filled[150 * 768 + 193], 0)
  assert.equal(filled[150 * 768 + 131], 0)
})

test('small uncertain regions do not trigger changes across a whole object', async () => {
  const { components } = await import('../src/worker/town.ts')
  const prob = new Float32Array(6 * 4096)
  for (let y = 8; y < 13; y++) for (let x = 24; x < 32; x++) prob[3 * 4096 + 64 * y + x] = 0.89
  assert.deepEqual(components(prob), [])
  prob[3 * 4096 + 64 * 10 + 30] = 0.98
  const meters = components(prob)
  assert.equal(meters.length, 1)
  assert.equal(meters[0].kind, 'meter')
})

test('town zoom checks the same pixels in both views and never invents or double-counts a clue', async () => {
  const { components, townWindows } = await import('../src/worker/town.ts')
  const original = new Float32Array(6 * 64 * 64)
  const windows = Array.from({ length: 4 }, () => new Float32Array(original.length))
  const put = (arr, k, x, y, w, h, value) => {
    for (let v = y; v < y + h; v++) arr.fill(value, (k * 64 + v) * 64 + x, (k * 64 + v) * 64 + x + w)
  }
  put(original, 2, 52, 29, 6, 12, 0.78)
  put(original, 1, 12, 18, 5, 9, 0.99)
  assert.deepEqual(
    components(original).map((h) => h.kind),
    ['bin'],
  )
  assert.deepEqual(townWindows[1], [0.25, 0, 1, 0.75])
  put(windows[1], 2, 48, 38, 8, 17, 0.99)
  put(windows[3], 2, 48, 17, 8, 17, 0.99)
  put(windows[0], 1, 16, 24, 7, 12, 0.995)
  // A zoomed patch alone can hallucinate an object without its context.
  put(windows[0], 4, 48, 38, 8, 17, 0.999)
  const found = components(original, windows)
  assert.deepEqual(
    found.map((h) => h.kind),
    ['bin', 'mailbox'],
  )
  assert.deepEqual(found[1].box, [52 / 64, 29 / 64, 58 / 64, 41 / 64])
  assert.equal(components(original).length, 1)
})

test('weak hints need a substantial core to accept a zoom-only detection', async () => {
  const { components } = await import('../src/worker/town.ts')
  const base = new Float32Array(6 * 64 * 64),
    close = base.slice()
  for (let y = 10; y < 16; y++) for (let x = 10; x < 16; x++) base[64 * 64 + y * 64 + x] = y < 12 ? 0.8 : 0.27
  for (let y = 13; y < 21; y++) for (let x = 13; x < 21; x++) close[64 * 64 + y * 64 + x] = 0.998
  assert.equal(components(base, [close]).length, 0)
  for (let x = 10; x < 16; x++) base[64 * 64 + 12 * 64 + x] = 0.8
  assert.deepEqual(components(base, [close])[0].box, [10 / 64, 10 / 64, 16 / 64, 16 / 64])
})

test('matching shapes in both views can be recoloured without qualifying for erasure', async () => {
  const { components, townAction } = await import('../src/worker/town.ts')
  const whole = new Float32Array(6 * 4096)
  const tile = whole.slice()
  for (let y = 12; y < 18; y++) whole.fill(0.85, 4096 + 64 * y + 12, 4096 + 64 * y + 18)
  for (let y = 16; y < 24; y++) tile.fill(0.87, 4096 + 64 * y + 16, 4096 + 64 * y + 24)
  assert.deepEqual(components(whole), [])
  const matching = components(whole, [tile])
  assert.equal(matching.length, 1)
  assert.equal(townAction(matching[0], true, 0.25), 'recoloured')
  assert.equal(townAction(matching[0], true, 0.001), 'remaining')
  assert.deepEqual(components(whole, [new Float32Array(tile.length)]), [])
  assert.deepEqual(components(whole, [tile.map((n) => n * 0.75)]), [])
})

test('only a small, high-confidence non-signal may be erased in Max', async () => {
  const { components, townAction } = await import('../src/worker/town.ts')
  const whole = new Float32Array(6 * 4096)
  for (let y = 15; y < 27; y++) whole.fill(0.99, 4096 + 64 * y + 8, 4096 + 64 * y + 14)
  const [hit] = components(whole)
  assert.equal(townAction(hit, true, 0.25), 'filled')
  assert.equal(townAction(hit, false, 0.25), 'recoloured')
  assert.equal(townAction({ ...hit, kind: 'signal' }, true, 0.25), 'recoloured')
  assert.equal(townAction({ ...hit, box: [0, 0, 0.38, 0.3] }, true, 0.25), 'recoloured')
  assert.equal(townAction({ ...hit, box: [0, 0, 0.8, 0.5] }, true, 0.25), 'remaining')
})

test('a cropped view cannot overwrite a strong full-frame detection with an oversize mask', async () => {
  const { components } = await import('../src/worker/town.ts')
  const base = new Float32Array(6 * 64 * 64),
    zoom = base.slice()
  base.fill(0.22, 4096, 8192)
  for (let y = 10; y < 18; y++) for (let x = 10; x < 18; x++) base[4096 + y * 64 + x] = 0.99
  zoom.fill(0.998, 4096, 8192)
  assert.deepEqual(
    components(base, [zoom]).map((h) => h.box),
    [[10 / 64, 10 / 64, 18 / 64, 18 / 64]],
  )
})

test('bounded luma noise is allowed only for an opted-in trap, without accepting scene drift', async () => {
  const { consistent } = await import('../src/worker/pixels.ts')
  const w = 128,
    h = 96,
    original = new Uint8ClampedArray(w * h * 4).fill(145),
    copy = original.slice()
  const mask = new Uint8Array(w * h)
  for (let j = 0; j < w * h; j++) for (let c = 0; c < 3; c++) copy[j * 4 + c] += j % 2 === 0 ? -3 : 3
  assert.equal(consistent(original, copy, w, h, mask), false)
  assert.equal(consistent(original, copy, w, h, mask, true), true)
  // An altered area and a widespread colour change must still be rejected.
  for (let y = 0; y < 16; y++) copy.fill(40, 4 * w * y, 4 * (w * y + 16))
  assert.equal(consistent(original, copy, w, h, mask, true), false)
  assert.equal(consistent(original, copy.fill(155), w, h, mask, true), false)
})
test('the deployed phone assets include licence notices for the code and weights', async () => {
  const { readFileSync } = await import('node:fs')
  const notices = readFileSync(new URL('../public/models/NOTICE.txt', import.meta.url), 'utf8')
  for (const value of [
    'PaddleOCR',
    'OpenCV',
    'Apache License',
    'ZXing-C++',
    'MI-GAN',
    'Picsart AI Research',
    'Microsoft Corporation',
    'Ze-Zheng Wu',
    'Mike Kovařík',
    'MIT License',
  ])
    assert.ok(notices.includes(value), value)
})
