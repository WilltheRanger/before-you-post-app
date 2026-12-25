import libheif from 'libheif-js/libheif-wasm/libheif.js'
import wasmUrl from 'libheif-js/libheif-wasm/libheif.wasm?url'
import { toSrgb } from './p3'

// The parts of libheif used here. The package's own types leave most of them out.
type Handle = { is_primary(): boolean; handle: unknown }
type Pixels = { channels: { data: Uint8Array; width: number; height: number; stride: number }[] }
type Heif = {
  HeifDecoder: new () => { decode(file: Uint8Array): Handle[] }
  heif_js_decode_image2(handle: unknown, colorspace: unknown, chroma: unknown): Pixels
  heif_colorspace: { heif_colorspace_RGB: unknown }
  heif_chroma: { heif_chroma_interleaved_RGBA: unknown }
}

type Job = { bytes: Uint8Array; edge: number; p3: boolean }

self.onmessage = ({ data }: MessageEvent<Job>) => {
  jpeg(data).then(
    (photo) => self.postMessage(photo),
    () => self.postMessage(null),
  )
}

async function jpeg({ bytes, edge, p3 }: Job) {
  const wasmBinary = await (await fetch(wasmUrl)).arrayBuffer()
  const heif = libheif({ wasmBinary }) as unknown as Heif
  const photos = new heif.HeifDecoder().decode(bytes)
  const photo = photos.find((p) => p.is_primary()) ?? photos[0]
  const { channels } = heif.heif_js_decode_image2(
    photo.handle,
    heif.heif_colorspace.heif_colorspace_RGB,
    heif.heif_chroma.heif_chroma_interleaved_RGBA,
  )
  // Looked at where the decoder left them: a 48 MP photo is 200 MB of pixels, and a copy as much again.
  // Rows can be a little longer than the photo is wide, so what sticks out is cut off below.
  const { data, width, height, stride } = channels[0]
  const pixels = new Uint8ClampedArray(data.buffer as ArrayBuffer, data.byteOffset, data.length)
  const rows = new ImageData(pixels, stride / 4, height, { colorSpace: p3 ? 'display-p3' : 'srgb' })
  const scale = Math.min(1, edge / Math.max(width, height))
  const small = await createImageBitmap(rows, 0, 0, width, height, {
    resizeWidth: Math.max(1, Math.round(width * scale)),
    resizeHeight: Math.max(1, Math.round(height * scale)),
    resizeQuality: 'high',
  })
  const canvas = new OffscreenCanvas(small.width, small.height)
  const ctx = canvas.getContext('2d')!
  ctx.drawImage(small, 0, 0)
  if (p3 && rows.colorSpace !== 'display-p3') {
    const photo = ctx.getImageData(0, 0, small.width, small.height)
    toSrgb(photo.data)
    ctx.putImageData(photo, 0, 0)
  }
  return canvas.convertToBlob({ type: 'image/jpeg', quality: 0.95 })
}
