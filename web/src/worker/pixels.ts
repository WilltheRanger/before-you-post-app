import { clamp, type Box } from './regions.ts'

// The analytic prefill gives a local colour reference, without the original
// clue. Accept fine texture, but suppress invented colours or large changes
// in brightness (for example a bright red spot on a grey signpost).
export function blendTexture(base: Uint8ClampedArray, i: number, proposal: Uint8ClampedArray, j: number) {
  const r = proposal[j] - base[i],
    g = proposal[j + 1] - base[i + 1],
    b = proposal[j + 2] - base[i + 2]
  const chroma = Math.max(Math.abs(r - g), Math.abs(g - b), Math.abs(b - r))
  const mix = Math.min(1, 18 / Math.max(chroma, 1), 48 / Math.max(Math.abs((r + 2 * g + b) / 4), 1))
  base[i] += r * mix
  base[i + 1] += g * mix
  base[i + 2] += b * mix
}

// A constant sign face looks worse if a generator invents texture on it.
// Estimate texture from nearby untouched pixels, never from the lettering.
export function textured(p: Uint8ClampedArray, w: number, h: number, mask: Uint8Array, [l, t, r, b]: Box) {
  const gap = clamp(Math.round(Math.min((r - l) * w, (b - t) * h) * 0.33), 6, 32)
  let pairs = 0,
    edges = 0
  for (let y = Math.max(0, Math.floor(t * h) - gap); y < Math.min(h - 3, b * h + gap); y++)
    for (let x = Math.max(0, Math.floor(l * w) - gap); x < Math.min(w - 3, r * w + gap); x++) {
      const i = y * w + x
      if (mask[i]) continue
      for (const j of [i + 3, i + 3 * w]) {
        if (mask[j]) continue
        pairs++
        if (Math.abs(p[i * 4 + 1] - p[j * 4 + 1]) > 15) edges++
      }
    }
  return pairs > 40 && edges > 0.14 * pairs
}

// A fast structure-preserving fill for flat paint, sky and paper. For each
// missing run interpolate in both directions. Prefer the shorter span and
// endpoints on the same surface. Never read another pixel in the hole.
export function fill(p: Uint8ClampedArray, w: number, h: number, mask: Uint8Array) {
  const weights = new Float32Array(mask.length)
  function pass(rows: number, cols: number, step: number, start: number, vertical: boolean) {
    for (let row = 0; row < rows; row++) {
      const base = row * start
      let x = 0
      while (x < cols) {
        if (!mask[base + x * step]) {
          x++
          continue
        }
        const lo = x
        while (x < cols && mask[base + x * step]) x++
        if (lo === 0 && x === cols) continue
        const a = 4 * (base + (lo ? lo - 1 : x) * step),
          b = 4 * (base + (x === cols ? lo - 1 : x) * step)
        const delta = Math.abs(p[a] - p[b]) + Math.abs(p[a + 1] - p[b + 1]) + Math.abs(p[a + 2] - p[b + 2])
        const confidence = 1 / ((1 + delta / 45) * (x - lo + 1) * (a === b ? 2 : 1))
        for (let j = lo; j < x; j++) {
          const i = base + j * step,
            f = (j - lo + 1) / (x - lo + 1)
          const mix = vertical ? confidence / (weights[i] + confidence) : 1
          for (let c = 0; c < 3; c++) {
            const channel = i * 4 + c,
              value = p[a + c] * (1 - f) + p[b + c] * f
            p[channel] = mix === 1 ? value : p[channel] + mix * (value - p[channel])
          }
          weights[i] = confidence
        }
      }
    }
  }
  pass(h, w, 1, w, false)
  pass(w, h, w, 1, true)
  // The middle of a cross may have no unmasked row or column. Propagate
  // from freshly reconstructed neighbours, never from the source text.
  let missing = 0
  for (let j = 0; j < mask.length; j++) if (mask[j] && !weights[j]) missing++
  while (missing) {
    let count = 0
    for (let i = 0; i < mask.length; i++)
      if (mask[i] && !weights[i]) {
        const n = [i - w, i + w, i % w ? i - 1 : -1, i % w < w - 1 ? i + 1 : -1].find(
          (j) => j >= 0 && j < mask.length && (!mask[j] || weights[j]),
        )
        if (n === undefined) continue
        p.copyWithin(i * 4, n * 4, n * 4 + 3)
        weights[i] = 1
        count++
      }
    if (!count) throw new Error('No fill context')
    missing -= count
  }
}

// Estimate the noise floor from second differences beside edits. Add only
// the missing variance to the fill. A single luminance draw avoids colour speckle.
export function topUp(p: Uint8ClampedArray, w: number, h: number, mask: Uint8Array, random = Math.random) {
  const samples = [[], []] as number[][]
  for (let y = 2; y < h - 2; y++)
    for (let x = 2; x < w - 2; x++) {
      const j = y * w + x
      if (!mask[j] && !mask[j - 2] && !mask[j + 2] && !mask[j - 2 * w] && !mask[j + 2 * w]) continue
      if (mask[j - 1] !== mask[j] || mask[j + 1] !== mask[j]) continue
      const s = samples[mask[j] ? 1 : 0],
        i = 4 * j + 1
      if (s.length < 8192) s.push(Math.abs(2 * p[i] - p[i - 4] - p[i + 4]))
    }
  const [around, inside] = samples.map((a) =>
    a.length < 6 ? 0 : a.sort((x, y) => x - y)[Math.floor(a.length / 2)] / 1.65,
  )
  const sigma = clamp(Math.sqrt(Math.max(0, around * around - inside * inside)), 0, 5)
  if (!sigma) return
  for (let j = 0; j < mask.length; j++)
    if (mask[j]) {
      const noise = (random() + random() + random() - 1.5) * 2 * sigma
      for (let c = 0; c < 3; c++) p[4 * j + c] += noise
    }
}

// Compare local structure and colour outside the allowed masks, including
// flat areas where a correlation-only metric can miss a large brightness shift.
export function consistent(
  a: Uint8ClampedArray,
  b: Uint8ClampedArray,
  w: number,
  h: number,
  mask: Uint8Array,
  geo = false,
) {
  if (a.length !== w * h * 4 || b.length !== a.length || mask.length !== w * h) return false
  let kept = 0,
    drift = 0,
    tiles = 0,
    weak = 0,
    ssim = 0
  for (let y = 0; y < h; y += 16)
    for (let x = 0; x < w; x += 16) {
      let n = 0,
        sa = 0,
        sb = 0,
        aa = 0,
        bb = 0,
        ab = 0,
        error = 0
      for (let v = y; v < Math.min(y + 16, h); v++)
        for (let u = x; u < Math.min(x + 16, w); u++) {
          const j = v * w + u
          if (mask[j]) continue
          const i = 4 * j
          const l = (a[i] + 2 * a[i + 1] + a[i + 2]) / 4,
            r = (b[i] + 2 * b[i + 1] + b[i + 2]) / 4
          error += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2])
          sa += l
          sb += r
          aa += l * l
          bb += r * r
          ab += l * r
          n++
        }
      if (n >= 24 && error > n * 3 * 32) return false
      if (n >= 24) {
        const m = sa / n,
          q = sb / n
        const variance = aa / n - m * m + bb / n - q * q
        const covariance = ab / n - m * q
        // The trap intentionally adds small luminance variations. In a flat
        // sky even a three-level deviation can dominate SSIM. Account for at
        // most that variance, only on low-error tiles of an opted-in edit.
        const noise = geo && error <= n * 3 * 5 ? Math.min(9, Math.max(0, variance - 2 * covariance)) : 0
        const value =
          ((2 * m * q + 6.5025) * (2 * covariance + 58.5225 + noise)) /
          ((m * m + q * q + 6.5025) * (variance + 58.5225))
        if (value < 0.72) weak++
        ssim += value
        tiles++
      }
      drift += error
      kept += n
    }
  return kept >= w * h * 0.67 && drift <= kept * 3 * 7 && tiles > 0 && weak / tiles < 0.04 && ssim / tiles >= 0.92
}
