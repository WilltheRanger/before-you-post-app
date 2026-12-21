import test from 'node:test'
import assert from 'node:assert/strict'

// The optional editor is expected to send a baseline Pillow JPEG. Only
// testing the marker filter here. The browser also has to decode the file.
const marker = (id, payload) => [255, id, 0, payload.length + 2, ...payload]
const jfif = marker(224, [74, 70, 73, 70, 0, 1, 1, 0, 0, 1, 0, 1, 0, 0])
const scan = [
  ...marker(192, [8, 0, 80, 0, 120, 3, 1, 34, 0, 2, 17, 1, 3, 17, 1]),
  ...marker(218, [3, 1, 0, 2, 17, 3, 17, 0, 63, 0]),
  2,
  48,
  255,
  0,
  54,
  12,
  255,
  217,
]

test('reject remote edits carrying metadata, thumbnails, trailing payload or unexpected dimensions', async () => {
  const { plainExport } = await import('../src/worker/export.ts')
  const blob = (segments = [], tail = []) =>
    new Blob([new Uint8Array([255, 216, ...jfif, ...segments, ...scan, ...tail])], { type: 'image/jpeg' })
  assert.ok(await plainExport(blob(), 120, 80))
  assert.equal(await plainExport(blob(), 80, 120), false)
  for (const id of [224, 225, 226, 237, 239, 254]) {
    assert.equal(await plainExport(blob(marker(id, [1, 8, 0, 7])), 120, 80), false)
  }
  assert.equal(await plainExport(blob([], [255, 216, 9]), 120, 80), false)
  assert.equal(await plainExport(blob([255, 219, 1, 2]), 120, 80), false)
  assert.equal(await plainExport(new Blob([blob()], { type: 'image/png' }), 120, 80), false)
  assert.equal(await plainExport(new Blob([]), 120, 80), false)
})
test('the original-upload route verifies a clean, decodable JPEG before offering it', async () => {
  const { verifyServerPhoto } = await import('../src/lib/api.ts')
  const encode = (parts) =>
    'data:image/jpeg;base64,' + btoa(String.fromCharCode(255, 216, ...jfif, ...parts, ...scan))
  const decoded = async (blob) => ({ width: 120, height: 80, close() {} })
  await verifyServerPhoto(encode([]), decoded)
  await assert.rejects(verifyServerPhoto(encode(marker(225, [69, 120, 105, 102, 0, 0])), decoded))
  await assert.rejects(verifyServerPhoto(encode([]), async () => ({ width: 121, height: 80, close() {} })))
  for (const transfer of [
    'data:image/png;base64,/9j/2Q==',
    'data:image/jpeg;base64,/9j/2Q==',
    'data:image/jpeg;base64,/9j/!',
    null,
  ]) {
    await assert.rejects(verifyServerPhoto(transfer, decoded))
  }
  await assert.rejects(
    verifyServerPhoto(encode([]), async () => {
      throw Error('cannot decode')
    }),
  )
})
test('reject huge remote frames before allocating decoded pixels', async () => {
  const { verifyServerPhoto } = await import('../src/lib/api.ts')
  const scanCopy = [...scan]
  scanCopy.splice(5, 4, 0x7f, 255, 0x7f, 255)
  const encoded = 'data:image/jpeg;base64,' + btoa(String.fromCharCode(255, 216, ...jfif, ...scanCopy))
  let opened = false
  await assert.rejects(
    verifyServerPhoto(encoded, async () => {
      opened = true
      throw Error()
    }),
  )
  assert.equal(opened, false)
})
