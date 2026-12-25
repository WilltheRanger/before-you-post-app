import assert from 'node:assert/strict'
import test from 'node:test'
import { isDisplayP3, isHeic, shortFormatList } from '../src/lib/heic.ts'
import { toSrgb } from '../src/lib/p3.ts'

const u16 = (n) => [(n >> 8) & 255, n & 255]
const u32 = (n) => [...u16(n >>> 16), ...u16(n)]
const ascii = (s) => [...s].map((c) => c.charCodeAt(0))
const box = (kind, ...parts) => {
  const body = parts.flat()
  return [...u32(body.length + 8), ...ascii(kind), ...body]
}

// a made-up place, 10° 30' N 20° 15' E, and a made-up camera and time, the way a camera saves them
const degrees = (d, m) => [...u32(d), ...u32(1), ...u32(m), ...u32(1), ...u32(0), ...u32(1)]
const entry = (tag, type, count, value) => [...u16(tag), ...u16(type), ...u32(count), ...value]
const exif = [
  ...ascii('MM'), ...u16(42), ...u32(8),
  // at 8: the maker, and where the next two lists are
  ...u16(3), ...entry(0x010f, 2, 4, [...ascii('Abc'), 0]), ...entry(0x8769, 4, 1, u32(50)), ...entry(0x8825, 4, 1, u32(88)), ...u32(0),
  // at 50: the time
  ...u16(1), ...entry(0x9003, 2, 20, u32(68)), ...u32(0), ...ascii('2026:12:21 12:00:00'), 0,
  // at 88: the place
  ...u16(4),
  ...entry(1, 2, 2, [...ascii('N'), 0, 0, 0]), ...entry(2, 5, 3, u32(142)),
  ...entry(3, 2, 2, [...ascii('E'), 0, 0, 0]), ...entry(4, 5, 3, u32(166)),
  ...u32(0), ...degrees(10, 30), ...degrees(20, 15),
]

// The boxes an iPhone writes, as far as the saved location needs them; no picture in it.
function iphone(brands) {
  const start = box('ftyp', ascii('heic'), u32(0), brands.flatMap(ascii))
  const meta = (at) =>
    box('meta', u32(0),
      box('iinf', u32(0), u16(1), box('infe', [2, 0, 0, 0], u16(7), u16(0), ascii('Exif'), [0])),
      box('iloc', [1, 0, 0, 0], [0x44, 0], u16(1), u16(7), u16(0), u16(0), u16(1), u32(at), u32(exif.length + 10)))
  const at = start.length + meta(0).length + 8
  return new Blob([new Uint8Array([...start, ...meta(at), ...box('mdat', u32(6), ascii('Exif'), [0, 0], exif)])])
}

const IPHONE_15 = ['mif1', 'MiHB', 'MiHE', 'MiPr', 'miaf', 'heic', 'tmap']
const IPHONE_17 = ['mif1', 'MiHB', 'MiHA', 'heix', 'MiHE', 'MiPr', 'miaf', 'heic', 'tmap']

test('a HEIC is known by its first bytes, whatever its name', async () => {
  assert.equal(await isHeic(iphone(IPHONE_17)), true)
  assert.equal(await isHeic(new Blob([new Uint8Array(box('ftyp', ascii('mif1'), u32(0)))])), true)
  for (const other of [ascii('MM'), [255, 216, 255, 224], box('ftyp', ascii('avif'), u32(0)), box('ftyp', ascii('qt  '), u32(0))])
    assert.equal(await isHeic(new Blob([new Uint8Array(other)])), false)
})

test('the location saved by any iPhone can be read, the newest included', async () => {
  const { default: exifr } = await import('exifr')
  for (const brands of [IPHONE_15, IPHONE_17, ['heic']]) {
    const file = iphone(brands)
    const read = await shortFormatList(file)
    assert.equal(read.size, file.size) // or the places the file names would point elsewhere
    assert.deepEqual(await exifr.gps(Buffer.from(await read.arrayBuffer())), { latitude: 10.5, longitude: 20.25 })
  }
  const jpeg = new Blob([new Uint8Array([255, 216, 255, 224, ...Array(40).fill(0)])])
  assert.equal(await shortFormatList(jpeg), jpeg)
  assert.equal((await shortFormatList(new Blob([]))).size, 0)
})

test('the receipt can say which details a file holds, and never the details', async (t) => {
  const { savedDetails } = await import('../src/lib/phone-access.ts')
  // exifr reads a Blob with the browser's FileReader, which Node leaves out
  t.after(() => delete globalThis.FileReader)
  globalThis.FileReader = class {
    readAsArrayBuffer(blob) {
      blob.arrayBuffer().then((bytes) => ((this.result = bytes), this.onloadend()))
    }
  }
  assert.deepEqual(await savedDetails(iphone(IPHONE_17)), ['location', 'time', 'camera'])
  assert.deepEqual(await savedDetails(new Blob(['not a photo'])), [])
})

test('Display P3 is told by the profile or by its number', () => {
  const named = ascii('Display P3').flatMap((c) => [0, c])
  assert.equal(isDisplayP3(new Uint8Array([1, 2, 0, 68, 0, ...named, 9])), true)
  assert.equal(isDisplayP3(new Uint8Array([...box('colr', ascii('nclx'), u16(12), u16(13), u16(6))])), true)
  assert.equal(isDisplayP3(new Uint8Array([...box('colr', ascii('nclx'), u16(1), u16(13), u16(6))])), false)
  assert.equal(isDisplayP3(new Uint8Array(ascii('Display P3'))), false)
})

test('an iPhone’s colours keep their looks in a browser that knows only sRGB', () => {
  // the same colours, written in Display P3 and in sRGB
  const colours = [
    [[234, 51, 35], [255, 0, 0]],
    [[117, 251, 76], [0, 255, 0]],
    [[0, 0, 245], [0, 0, 255]],
    [[128, 128, 128], [128, 128, 128]],
    [[255, 255, 255], [255, 255, 255]],
    [[0, 0, 0], [0, 0, 0]],
  ]
  const pixels = new Uint8ClampedArray(colours.flatMap(([p3]) => [...p3, 200]))
  toSrgb(pixels)
  colours.forEach(([, srgb], i) => {
    const [r, g, b, a] = pixels.subarray(4 * i)
    assert.ok([r, g, b].every((v, k) => Math.abs(v - srgb[k]) <= 3), `${[r, g, b]} for ${srgb}`)
    assert.equal(a, 200)
  })
})
