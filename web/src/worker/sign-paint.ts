import { clamp } from './regions.ts'

// Sample positions in the frame of a text line. A negative index is
// outside the photo. Neither axis is assumed to be horizontal.
type Sample = (u: number, v: number) => number

// A very tight reading of a small suffix can end *inside* a stroke.
// Continue only connected ink, stopping at the first strip of paint.
// A run that never reaches paint might be a rim, so leave it alone.
export function clippedInk(length: number, height: number, sample: Sample, response: (j: number) => number) {
  const extra = new Set<number>()
  const limit = clamp(Math.round(height * 0.15), 2, 6)
  for (const end of [0, 1]) {
    const step = (end ? 1 : -1) / height
    for (let x = 0.5; x < length; x++) {
      const u = x / length
      const j = sample(u, end - step / 2)
      if (j < 0 || response(j) < 0.35) continue
      const run = []
      for (let d = 0; d <= limit; d++) {
        const next = sample(u, end + (d + 0.5) * step)
        if (next < 0) break
        const v = response(next)
        if (Math.abs(v) < 0.16) {
          for (const value of run) extra.add(value)
          break
        }
        if (v < 0 || v > 1.6) break
        run.push(next)
      }
    }
  }
  return extra
}

// On a blade seen nearly end-on the lettering can fill the middle and
// the reflection can vary sharply from top to bottom. Read the paint
// beside the word, following the same lines as the rectified text.
export function reflectedLight(
  p: Uint8ClampedArray,
  length: number,
  height: number,
  sample: Sample,
  paint: number[],
) {
  const hi = paint.indexOf(Math.max(...paint)),
    lo = paint.indexOf(Math.min(...paint))
  const chroma = paint[hi] - paint[lo]
  if (chroma < 18) return
  const mid = 3 - hi - lo
  const ratio = (paint[mid] - paint[lo]) / chroma
  const size = clamp(Math.round(height), 12, 128)
  const strip = clamp(Math.round(length * 0.08), 3, 12)
  const rows = new Float32Array(size * 8)
  let good = 0
  for (let y = 0; y < size; y++) {
    for (const end of [0, 1])
      for (let d = 0; d < strip; d++) {
        const j = sample(end + ((end ? 1 : -1) * (d + 0.5)) / length, (y + 0.5) / size)
        if (j < 0) continue
        const i = 4 * j
        const diff = p[i + hi] - p[i + lo]
        if (
          diff < chroma * 0.42 ||
          diff > chroma * 1.7 ||
          Math.abs(p[i + mid] - p[i + lo] - ratio * diff) > 15 ||
          Math.abs(p[i + hi] - paint[hi]) > 46
        )
          continue
        const index = y * 8 + end * 4
        for (let k = 0; k < 3; k++) rows[index + k] += p[i + k]
        rows[index + 3]++
      }
    if (rows[y * 8 + 3] + rows[y * 8 + 7] >= 2) good++
  }
  if (good < size * 0.5) return
  // Estimate each end independently, borrowing the other only when a
  // mounting bracket leaves too few samples to measure the reflection.
  const light = new Float32Array(size * 8)
  for (let y = 0; y < size; y++) {
    const dest = y * 8
    for (let d = 0; d < size && (d <= 2 || light[dest + 3] + light[dest + 7] < 3); d++) {
      for (const row of d ? [y - d, y + d] : [y]) {
        if (row < 0 || row >= size) continue
        for (let k = 0; k < 8; k++) light[dest + k] += rows[row * 8 + k]
      }
    }
    for (const i of [dest, dest + 4]) {
      const count = light[i + 3]
      if (count > 0) for (let k = 0; k < 3; k++) light[i + k] /= count
    }
  }
  return (u: number, v: number, k: number) => {
    const i = 8 * clamp(Math.floor(v * size), 0, size - 1)
    const left = light[i + k],
      right = light[i + 4 + k]
    if (light[i + 3] < 3 || light[i + 7] < 3) return light[i + 3] >= light[i + 7] ? left : right
    return left + (right - left) * ((u * length + strip / 2) / (length + strip))
  }
}
