import * as ort from 'onnxruntime-web'
import { canvas, draw, read } from './canvas.ts'
import { clamp, type Box } from './regions.ts'
import { blendTexture } from './pixels.ts'

let model: Promise<ort.InferenceSession> | undefined
async function load(base: string) {
  const parts = await Promise.all(
    ['fill.0', 'fill.1'].map(async (file) => {
      const res = await fetch(new URL('models/' + file, base), { mode: 'same-origin' })
      if (!res.ok) throw new Error('fill')
      return res.arrayBuffer()
    }),
  )
  const bytes = new Uint8Array(await new Blob(parts).arrayBuffer())
  return ort.InferenceSession.create(bytes, { executionProviders: ['wasm'] })
}

// Send only a small contextual square to MI-GAN, after the analytic fill
// removed the source ink. A zero in this model's mask means "replace".
export async function inpaint(image: ImageData, hole: Uint8Array, [l, t, r, b]: Box, base: string) {
  const { width: w, height: h } = image
  const side = Math.max(256, Math.ceil(Math.max(w * (r - l), h * (b - t)) * 2.4))
  const x = clamp(Math.floor(((r + l) * w) / 2 - side / 2), 0, Math.max(0, w - side))
  const y = clamp(Math.floor(((b + t) * h) / 2 - side / 2), 0, Math.max(0, h - side))
  const size = 512,
    plane = size * size
  const source = canvas(size, size),
    sw = Math.min(side, w),
    sh = Math.min(side, h)
  const sx = size / sw,
    sy = size / sh
  source.drawImage(draw(image).canvas, x, y, sw, sh, 0, 0, size, size)
  const crop = read(source)
  const rgb = new Uint8Array(3 * plane),
    keep = new Uint8Array(plane)
  const margin = clamp(Math.round(Math.min((r - l) * w, (b - t) * h) * 0.25), 8, 48)
  const selected = (u: number, v: number) =>
    u >= w * l - margin && u <= w * r + margin && v >= h * t - margin && v <= h * b + margin && hole[v * w + u]
  for (let j = 0; j < plane; j++) {
    for (let i = 0; i < 3; i++) rgb[i * plane + j] = crop.data[j * 4 + i]
    const u = Math.floor(((j % size) + 0.5) / sx),
      v = Math.floor((Math.floor(j / size) + 0.5) / sy)
    keep[j] = selected(x + u, y + v) ? 0 : 255
  }
  const session = await (model ??= load(base))
  const result = await session.run({
    image: new ort.Tensor('uint8', rgb, [1, 3, size, size]),
    mask: new ort.Tensor('uint8', keep, [1, 1, size, size]),
  })
  const output = result[session.outputNames[0]].data
  if (!(output instanceof Uint8Array) || output.length !== 3 * plane) throw new Error('fill')
  // Discard every output pixel beyond the requested hole.
  for (let j = 0; j < plane; j++) for (let i = 0; i < 3; i++) crop.data[j * 4 + i] = output[i * plane + j]
  const enlarged = canvas(sw, sh)
  enlarged.drawImage(draw(crop).canvas, 0, 0, sw, sh)
  const filled = read(enlarged).data
  for (let v = 0; v < sh; v++)
    for (let u = 0; u < sw; u++) {
      const p = (v + y) * w + u + x
      if (selected(x + u, y + v)) blendTexture(image.data, 4 * p, filled, 4 * (v * sw + u))
    }
}
