import assert from 'node:assert/strict'
import test from 'node:test'
import { isDisplayP3, isHeic, shortFormatList } from '../src/lib/heic.ts'

const u16 = (n) => [(n >> 8) & 255, n & 255]
const u32 = (n) => [...u16(n >>> 16), ...u16(n)]
const ascii = (s) => [...s].map((c) => c.charCodeAt(0))
const box = (kind, ...parts) => {
  const body = parts.flat()
  return [...u32(body.length + 8), ...ascii(kind), ...body]
}

// a made-up place, 10° 30' N 20° 15' E, the way a camera saves it
const degrees = (d, m) => [...u32(d), ...u32(1), ...u32(m), ...u32(1), ...u32(0), ...u32(1)]
const entry = (tag, type, count, value) => [...u16(tag), ...u16(type), ...u32(count), ...value]
const exif = [
  ...ascii('MM'), ...u16(42), ...u32(8),
  ...u16(1), ...entry(0x8825, 4, 1, u32(26)), ...u32(0),
  ...u16(4),
  ...entry(1, 2, 2, [...ascii('N'), 0, 0, 0]), ...entry(2, 5, 3, u32(80)),
  ...entry(3, 2, 2, [...ascii('E'), 0, 0, 0]), ...entry(4, 5, 3, u32(104)),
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

test('Display P3 is told by the profile or by its number', () => {
  const named = ascii('Display P3').flatMap((c) => [0, c])
  assert.equal(isDisplayP3(new Uint8Array([1, 2, 0, 68, 0, ...named, 9])), true)
  assert.equal(isDisplayP3(new Uint8Array([...box('colr', ascii('nclx'), u16(12), u16(13), u16(6))])), true)
  assert.equal(isDisplayP3(new Uint8Array([...box('colr', ascii('nclx'), u16(1), u16(13), u16(6))])), false)
  assert.equal(isDisplayP3(new Uint8Array(ascii('Display P3'))), false)
})
