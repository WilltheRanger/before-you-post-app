import type { Box, Point } from './regions.ts'
import { noticeSize, noticeText } from './notice.ts'

export function canvas(w: number, h: number) {
  const ctx = new OffscreenCanvas(w, h).getContext('2d', { willReadFrequently: true })
  if (!ctx) throw new Error('canvas')
  return ctx
}

export function draw(image: ImageData) {
  const ctx = canvas(image.width, image.height)
  ctx.putImageData(image, 0, 0)
  return ctx
}

export function read(ctx: OffscreenCanvasRenderingContext2D) {
  return ctx.getImageData(0, 0, ctx.canvas.width, ctx.canvas.height)
}

// Always re-encode an upright raster. Neither EXIF nor an embedded thumbnail
// is copied to the download, the shared file, or the optional server check.
export async function decode(file: Blob, longEdge = 2048) {
  if (!file.size || file.size > 40 * 1024 * 1024) throw new Error('size')
  const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
  try {
    const w = bitmap.width,
      h = bitmap.height
    if (w * h > 52e6 || Math.min(w, h) < 64 || Math.max(w / h, h / w) > 12) throw new Error('size')
    const scale = Math.min(1, longEdge / Math.max(w, h))
    const ctx = canvas(Math.round(w * scale), Math.round(h * scale))
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height)
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(bitmap, 0, 0, ctx.canvas.width, ctx.canvas.height)
    return read(ctx)
  } finally {
    bitmap.close()
  }
}

export function crop(image: ImageData, [l, t, r, b]: Box) {
  const x = Math.ceil(image.width * l),
    y = Math.ceil(image.height * t)
  return draw(image).getImageData(x, y, Math.floor(image.width * r) - x, Math.floor(image.height * b) - y)
}

export function encode(image: ImageData, notice: boolean, mask?: Uint8Array, position?: Point) {
  const ctx = draw(image)
  if (notice) {
    const { width: w, height: h, data } = image
    const size = noticeSize(w, h)
    const [x, y] = position ?? [w - size, h - size]
    const at = (Math.max(0, Math.floor(y - 0.5 * size)) * w + Math.max(0, Math.floor(x - 3 * size))) * 4
    ctx.font = '500 ' + size + 'px sans-serif'
    ctx.textAlign = 'right'
    ctx.fillStyle = data[at] + data[at + 1] + data[at + 2] > 400 ? 'rgba(0,0,0,.26)' : 'rgba(255,255,255,.30)'
    ctx.fillText(noticeText, x, y)
    if (mask) {
      const l = Math.max(0, Math.floor(x - size * 11)),
        t = Math.max(0, Math.floor(y - size * 1.5))
      const patch = ctx.getImageData(l, t, w - l, h - t).data
      for (let y = t; y < h; y++)
        for (let x = l; x < w; x++) {
          const j = y * w + x,
            k = (y - t) * (w - l) + (x - l)
          if (data[4 * j + 1] !== patch[4 * k + 1]) mask[j] = 1
        }
    }
  }
  return ctx.canvas.convertToBlob({ type: 'image/jpeg', quality: 0.94 })
}
