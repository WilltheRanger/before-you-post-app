import { clamp, type Hit, type Box } from './regions.ts'
import { clippedInk, reflectedLight } from './sign-paint.ts'

// The axis-aligned envelope of one tilted line can be as big as the page.
// Measure across the actual line so growing the mask never consumes that page.
export function margin(hit: Hit, w: number, h: number, strong: boolean) {
  const [l, t, r, b] = hit.box
  let span = Math.min((r - l) * w, (b - t) * h)
  if (hit.quad) {
    const [a, c, , d] = hit.quad
    const length = (p: number[]) => Math.hypot((p[0] - a[0]) * w, (p[1] - a[1]) * h)
    span = Math.min(span, length(c), length(d))
  }
  const code = hit.kind === 'qr_code' || hit.kind === 'boarding_pass'
  return clamp(span * (strong ? 0.34 : code ? 0.18 : 0.12), 4, strong ? 36 : 22)
}

// Fit an RGB plane to the paper bordering a code. A robust fit prevents
// neighbouring lines of type from streaking across the repair. No sample
// from the original code participates in the fit.
export function paper(p: Uint8ClampedArray, w: number, h: number, [l, t, r, b]: Box, mask: Uint8Array) {
  const pad = clamp(Math.round(Math.min((r - l) * w, (b - t) * h) * 0.36), 16, 65)
  const x0 = Math.max(0, Math.floor(l * w) - pad),
    x1 = Math.min(w, Math.ceil(r * w) + pad)
  const y0 = Math.max(0, Math.floor(t * h) - pad),
    y1 = Math.min(h, Math.ceil(b * h) + pad)
  const stride = Math.max(1, Math.round(Math.sqrt(((x1 - x0) * (y1 - y0)) / 2500)))
  const border: number[] = [],
    samples: number[] = []
  const gap = clamp(Math.round(stride * 1.7), 2, 6)
  for (let y = y0; y < y1; y += stride)
    for (let x = x0; x < x1; x += stride) {
      const j = y * w + x
      if (mask[j] || p[4 * j + 1] <= 124) continue
      samples.push(j)
      // For a slanted line the bounding rectangle contains more sky or desk
      // than actual paper. Prefer the narrow ring touching the masked strokes.
      if ((x >= gap && mask[j - gap]) || (x + gap < w && mask[j + gap]) || mask[j - gap * w] || mask[j + gap * w])
        border.push(j)
    }
  if (samples.length < 45) return false
  const anchor = border.length >= 32 ? border : samples
  anchor.sort((a, b) => p[4 * a + 1] - p[4 * b + 1])
  const mid = anchor[Math.floor(anchor.length / 2)] * 4
  if (
    anchor.filter(
      (j) =>
        Math.abs(p[4 * j] - p[mid]) < 25 &&
        Math.abs(p[4 * j + 1] - p[mid + 1]) < 25 &&
        Math.abs(p[4 * j + 2] - p[mid + 2]) < 25,
    ).length <
    anchor.length * 0.5
  )
    return false
  const plane = fitPlane(
    p,
    w,
    samples.filter(
      (j) =>
        Math.abs(p[4 * j] - p[mid]) <= 28 &&
        Math.abs(p[4 * j + 1] - p[mid + 1]) <= 28 &&
        Math.abs(p[4 * j + 2] - p[mid + 2]) <= 28,
    ),
  )
  if (!plane) return false
  for (let y = y0; y < y1; y++)
    for (let x = x0; x < x1; x++) {
      const j = y * w + x
      if (mask[j]) for (let k = 0; k < 3; k++) p[4 * j + k] = plane(j, k)
    }
  return true
}

// Least-squares lighting on a flat surface. Only pass known paint or
// paper as samples, never the letters or the contents of a code.
function fitPlane(p: Uint8ClampedArray, w: number, samples: number[]) {
  let sx = 0,
    sy = 0,
    xx = 0,
    xy = 0,
    yy = 0,
    n = 0
  const rgb = [0, 0, 0],
    ax = [0, 0, 0],
    ay = [0, 0, 0]
  for (const j of samples) {
    const x = j % w,
      y = Math.floor(j / w)
    n++
    sx += x
    sy += y
    xx += x * x
    xy += x * y
    yy += y * y
    for (let k = 0; k < 3; k++) {
      const v = p[4 * j + k]
      rgb[k] += v
      ax[k] += v * x
      ay[k] += v * y
    }
  }
  if (n < 32) return false
  sx /= n
  sy /= n
  xx -= sx * sx * n
  xy -= sx * sy * n
  yy -= sy * sy * n
  const det = xx * yy - xy * xy
  if (det < 1) return false
  for (let k = 0; k < 3; k++) {
    const u = ax[k] - sx * rgb[k],
      v = ay[k] - sy * rgb[k]
    rgb[k] /= n
    ax[k] = (u * yy - v * xy) / det
    ay[k] = (v * xx - u * xy) / det
  }
  return (j: number, k: number) =>
    rgb[k] + clamp(((j % w) - sx) * ax[k] + (Math.floor(j / w) - sy) * ay[k], -30, 30)
}

// Estimate how far a foreground object extends into each column of the
// text line. Only follow surfaces with support outside the OCR polygon.
function edgeProfile(columns: number, height: number, solid: (column: number, distance: number) => boolean) {
  const depth = clamp(Math.round(height * 0.06), 4, 9)
  const outline = new Uint16Array(columns)
  for (let col = 0; col < columns; col++) {
    let support = 0
    for (let d = -depth; d < 0; d++) if (solid(col, d)) support++
    if (support < depth * 0.5) continue
    for (let d = 0; d < height * 0.39 && solid(col, d); d++) outline[col]++
  }
  if (!outline.some(Boolean)) return

  // A thin shadow can join the edge. A reflection can also break it.
  // Interpolate across short breaks using the median of opposing pairs,
  // then exclude single-pixel spikes without rounding off long edges.
  for (const radius of [5, 1]) {
    const before = outline.slice()
    for (let t = radius; t < columns - radius; t++) {
      const predictions: number[] = []
      for (let d = 1; d <= radius; d++) {
        const lo = before[t - d],
          hi = before[t + d]
        if (Math.abs(lo - hi) <= 2 * d + 1) predictions.push(Math.round((lo + hi) * 0.5))
      }
      if (predictions.length < Math.min(2, radius)) continue
      predictions.sort((a, b) => a - b)
      const mid = predictions[Math.floor(predictions.length / 2)]
      if (Math.abs(mid - before[t]) > 3) outline[t] = mid
    }
  }
  return outline
}

// For a painted sign, thin strokes can occupy a small part of a very large
// OCR rectangle. Identify the substrate in the centre of the text, separate
// contrasting ink and keep the sign frame and surrounding wall intact.
export function restore(
  p: Uint8ClampedArray,
  w: number,
  h: number,
  hit: Hit,
  mask: Uint8Array,
  budget = w * h * 0.27,
  grain?: Uint8Array,
) {
  if (!hit.text || hit.kind === 'qr_code' || hit.kind === 'boarding_pass') return false
  const [l, t, r, b] = hit.box
  const q = hit.quad ?? [
    [l, t],
    [r, t],
    [r, b],
    [l, b],
  ]
  const [a, c, , d] = q.map(([x, y]) => [x * w, y * h])
  const ux = c[0] - a[0],
    uy = c[1] - a[1],
    vx = d[0] - a[0],
    vy = d[1] - a[1]
  const length = Math.hypot(ux, uy),
    height = Math.hypot(vx, vy),
    det = ux * vy - uy * vx
  if (det <= 0 || height < 10 || length < 10 || length < height * 0.6) return false
  const x0 = Math.max(0, Math.floor(w * l)),
    y0 = Math.max(0, Math.floor(h * t))
  const x1 = Math.min(w, Math.ceil(w * r)),
    y1 = Math.min(h, Math.ceil(h * b))
  const size = (x1 - x0) * (y1 - y0)
  if (size < 80 || size > w * h * 0.65) return false
  const histogram = new Int32Array(4096),
    centres = new Int32Array(size),
    inside = new Int32Array(size)
  let mode = 0,
    n = 0,
    count = 0
  for (let y = y0; y < y1; y++)
    for (let x = x0; x < x1; x++) {
      const dx = x + 0.5 - a[0],
        dy = y + 0.5 - a[1]
      const u = (vy * dx - vx * dy) / det,
        v = (ux * dy - uy * dx) / det
      if (u < 0 || u > 1 || v < 0 || v > 1) continue
      const j = y * w + x,
        i = j * 4
      inside[count++] = j
      if (u < 0.065 || u > 0.935 || v < 0.16 || v > 0.84) continue
      const bin = (p[i] >> 4) * 256 + (p[i + 1] >> 4) * 16 + (p[i + 2] >> 4)
      histogram[bin]++
      if (histogram[bin] > histogram[mode]) mode = bin
      centres[n++] = j
    }
  if (n < 36 || histogram[mode] < n * 0.08) return false
  // With a bold typeface the most common colour inside the word can
  // belong to the letters. Check both blank ends of the line, and only
  // trust a margin colour that also occurs frequently between letters.
  const flank = new Int32Array(4096)
  let support = 0,
    best = mode
  for (let line = 3; line < 17; line++)
    for (let step = 1; step <= 5; step++)
      for (const end of [0, 1]) {
        const u = end + (end ? step : -step) / length,
          v = line / 20
        const x = Math.floor(a[0] + ux * u + vx * v),
          y = Math.floor(a[1] + uy * u + vy * v)
        if (x < 0 || x >= w || y < 0 || y >= h) continue
        const i = 4 * (y * w + x)
        const bin = (p[i] >> 4) * 256 + (p[i + 1] >> 4) * 16 + (p[i + 2] >> 4)
        support++
        flank[bin]++
        if (histogram[bin] > n * 0.09 && flank[bin] > flank[best]) best = bin
      }
  // A gradual reflection or shadow along a rim can shift by a few bins.
  // Only flip the estimate if the margin is a contrasting ink/paint pair.
  const shade = (bin: number) => (bin >> 8) + 2 * ((bin >> 4) & 15) + (bin & 15)
  if (
    support >= 70 &&
    flank[best] >= support * 0.25 &&
    histogram[best] > 0.42 * histogram[mode] &&
    Math.abs(shade(mode) - shade(best)) >= 12
  )
    mode = best
  const seed = [(mode >> 8) * 16 + 8, ((mode >> 4) & 15) * 16 + 8, (mode & 15) * 16 + 8]
  const background = [0, 0, 0]
  let samples = 0
  const near = (i: number, rgb: number[], limit: number) =>
    Math.abs(p[i] - rgb[0]) < limit && Math.abs(p[i + 1] - rgb[1]) < limit && Math.abs(p[i + 2] - rgb[2]) < limit
  for (let k = 0; k < n; k++) {
    const i = centres[k] * 4
    if (near(i, seed, 24)) {
      for (let ch = 0; ch < 3; ch++) background[ch] += p[i + ch]
      samples++
    }
  }
  if (samples < n * 0.35) return false
  for (let ch = 0; ch < 3; ch++) background[ch] /= samples
  const grey = (background[0] + 2 * background[1] + background[2]) / 4
  const delta = (i: number) => (p[i] + 2 * p[i + 1] + p[i + 2]) / 4 - grey
  const tones = new Int32Array(511)
  let dark = 0,
    light = 0
  for (let k = 0; k < n; k++) {
    const diff = Math.round(delta(centres[k] * 4))
    tones[255 + diff]++
    if (diff > 18) light++
    if (diff < -18) dark++
  }
  const sign = light >= dark ? 1 : -1
  if (Math.max(dark, light) < n * 0.025 || Math.min(dark, light) > n * 0.17) return false
  let contrast = 19,
    total = 0
  for (; contrast < 255; contrast++) {
    total += tones[255 + sign * contrast]
    if (total >= Math.max(light, dark) * 0.72) break
  }
  const threshold = clamp(contrast * 0.095, 7, 16)
  const pixels = new Uint8Array(size)
  const painted = hit.kind === 'street_sign' || hit.kind === 'license_plate'
  const radius =
    painted && height > 80 ? clamp(Math.round(height * 0.082), 2, 10) : clamp(Math.round(height * 0.02), 1, 4)
  const rowWidth = x1 - x0
  const offset = (x: number, y: number) => (y - y0) * rowWidth + x - x0
  // OCR may include sky and part of a cable at either end of a sign.
  // Protect an edge only when there is a continuous path out of the sign
  // with no intervening paint and a much brighter (or darker) exterior.
  function beyondEnd(x: number, y: number) {
    const pos = ((x - a[0]) * vy - (y - a[1]) * vx) / det
    const dir = pos < 0.14 ? -1 : pos > 0.86 ? 1 : 0
    if (!dir) return false
    const stop = clamp(Math.round(height * 0.36), 8, 28)
    for (let d = 0; d <= stop; d++) {
      const u = Math.round(x + (dir * d * ux) / length),
        v = Math.round(y + (dir * d * uy) / length)
      if (u < 0 || u >= w || v < 0 || v >= h || near(4 * (v * w + u), background, 26)) return false
    }
    for (const tilt of [-0.18, 0, 0.18]) {
      const u = Math.round(x + (dir * stop * ux) / length + tilt * vx),
        v = Math.round(y + (dir * stop * uy) / length + tilt * vy)
      if (u >= 0 && u < w && v >= 0 && v < h && sign * delta(4 * (v * w + u)) > contrast * 1.32 + 12) return true
    }
    return false
  }
  let strokes = 0
  for (let k = 0; k < count; k++) {
    const j = inside[k],
      u = j % w,
      v = Math.floor(j / w),
      value = sign * delta(j * 4)
    if (value < threshold || value > contrast * 1.75 + 16) continue
    if (hit.kind === 'street_sign') {
      if (beyondEnd(u, v)) continue
      const along = (ux * (v - a[1]) - uy * (u - a[0])) / det
      // Exclude a frame or sky that continues beyond the board.
      const dir = along < 0.24 ? -1 : along > 0.76 ? 1 : 0
      if (dir) {
        let outside = true
        for (let n = 1; n <= 8; n++) {
          const x = Math.round(u + (vx * dir * n) / 30),
            y = Math.round(v + (vy * dir * n) / 30)
          if (x < 0 || y < 0 || x >= w || y >= h) {
            outside = n > 6
            break
          }
          if (sign * delta(4 * (y * w + x)) <= threshold) {
            outside = false
            break
          }
        }
        if (outside) continue
      }
    }
    strokes++
    // Heal JPEG ringing and thin shadows as well as the solid ink.
    const ry = Math.min(3, radius)
    for (let row = Math.max(v - ry, y0); row <= Math.min(v + ry, y1 - 1); row++) {
      const start = (row - y0) * (x1 - x0) - x0
      pixels.fill(1, start + Math.max(u - radius, x0), start + Math.min(u + radius + 1, x1))
    }
  }
  // Thick plate lettering and the shadow of raised characters can take up
  // most of the rectangle. Require strong one-sided contrast in that case.
  const thickPlate = painted && contrast >= 80 && Math.min(dark, light) < n * 0.08
  if (strokes < count * 0.02 || strokes > count * (thickPlate ? 0.72 : 0.59)) return false
  function sample(u: number, v: number) {
    const x = Math.floor(a[0] + ux * u + vx * v)
    const y = Math.floor(a[1] + uy * u + vy * v)
    return x >= 0 && x < w && y >= 0 && y < h ? y * w + x : -1
  }
  const lighting = hit.oblique && reflectedLight(p, length, height, sample, background)
  if (hit.oblique && !lighting) return false
  const across = (j: number) => (ux * (Math.floor(j / w) + 0.5 - a[1]) - uy * ((j % w) + 0.5 - a[0])) / det
  const extra =
    hit.kind === 'street_sign' && !hit.oblique && hit.text.length <= 4
      ? clippedInk(length, height, sample, (j) => (sign * delta(4 * j)) / contrast)
      : undefined
  // The stroke halo can cross a bracket or another sign in front.
  // Follow either rim in line coordinates. Full-strength ink must still
  // be removed even where the boundary runs through a letter.
  const hardware = 2
  if (hit.kind === 'street_sign' && height >= 36 && (lighting || contrast >= 48)) {
    const cols = Math.ceil(length)
    // With foreshortening, the sky and a bright metal lip can cross the
    // outer corners. Follow a different hue from the outside in. Neither
    // neutral ink nor a brighter reflection on the same paint qualifies.
    const hi = background.indexOf(Math.max(...background))
    const edge = (i: number) =>
      lighting ? Math.max(p[i], p[i + 1], p[i + 2]) > p[i + hi] + 4 : sign * delta(i) < 0.7 * contrast
    for (const end of [0, 1]) {
      const outline = edgeProfile(cols, height, (t, dist) => {
        const u = (t + 0.5) / cols
        const v = end + ((end ? -1 : 1) * (dist + 0.5)) / height
        const j = sample(u, v)
        return j >= 0 && !near(4 * j, background, 15) && edge(4 * j)
      })
      if (!outline) continue
      for (let k = 0; k < count; k++) {
        const j = inside[k],
          x = j % w,
          y = Math.floor(j / w)
        const dx = x + 0.5 - a[0],
          dy = y + 0.5 - a[1]
        const u = (vy * dx - vx * dy) / det
        const v = (ux * dy - uy * dx) / det
        if (height * Math.abs(end - v) < outline[Math.min(cols - 1, Math.floor(u * cols))] && edge(4 * j))
          pixels[offset(x, y)] = hardware
      }
    }
  }
  const targets = new Int32Array(count + (extra?.size ?? 0))
  let used = 0
  // Estimate the changing light across the surface from untouched paint,
  // rejecting the bright sky visible beyond the edges of a thin board.
  const bins = clamp(Math.ceil(length / 26), 2, 48)
  const sums = new Float64Array(bins * 4)
  const paint: number[] = []
  const step = Math.max(1, Math.floor(count / 8192))
  const column = (j: number) =>
    clamp(((((j % w) - a[0]) * vy - (Math.floor(j / w) - a[1]) * vx) / det) * bins - 0.5, 0, bins - 1)
  for (let k = 0; k < count; k++) {
    const j = inside[k],
      i = j * 4
    const state = pixels[offset(j % w, Math.floor(j / w))]
    if (state === hardware) continue
    if (lighting) {
      const value = sign * delta(i)
      const v = across(j)
      if ((v < 0.15 || v > 0.85) && (value < -14 || value > contrast * 1.65 + 12)) continue
      targets[used++] = j
      continue
    }
    if (state) {
      if (hit.kind === 'street_sign' && beyondEnd(j % w, Math.floor(j / w))) continue
      targets[used++] = j
    } else if (near(i, background, 23)) {
      if (grain && k % step === 0) paint.push(j)
      const bin = Math.round(column(j)) * 4
      for (let ch = 0; ch < 3; ch++) sums[bin + ch] += p[i + ch]
      sums[bin + 3]++
    }
  }
  if (extra) for (const j of extra) if (across(j) < 0 || across(j) > 1) targets[used++] = j
  if (!used) return false
  // Painting just the letters can leave their silhouette visible under
  // increased contrast. Use one lighting field across the entire line,
  // including spaces, when the unprinted paint is close to planar.
  const estimate = paint.length * step > 0.09 * count && fitPlane(p, w, paint)
  const inliers = estimate
    ? paint.filter(
        (j) =>
          Math.abs(estimate(j, 0) - p[4 * j]) <= 8 &&
          Math.abs(estimate(j, 1) - p[4 * j + 1]) <= 8 &&
          Math.abs(estimate(j, 2) - p[4 * j + 2]) <= 8,
      )
    : []
  const plane = inliers.length >= 0.75 * paint.length && fitPlane(p, w, inliers)
  for (let bin = 0; bin < sums.length; bin += 4)
    for (let ch = 0; ch < 3; ch++) sums[bin + ch] = (sums[bin + ch] + background[ch] * 16) / (sums[bin + 3] + 16)
  // A close-up may fill the frame. If needed, forgo the least visible
  // changes in the halo, never a character or part of a character.
  const levels = new Uint8Array(used),
    hist = new Int32Array(256)
  const colours = new Uint8ClampedArray(used * 3)
  for (let k = 0; k < used; k++) {
    const j = targets[k],
      pos = column(j),
      left = Math.floor(pos),
      right = Math.ceil(pos)
    const u = lighting ? (((j % w) + 0.5 - a[0]) * vy - (Math.floor(j / w) + 0.5 - a[1]) * vx) / det : 0
    const v = lighting ? across(j) : 0
    for (let ch = 0; ch < 3; ch++) {
      const c = 3 * k + ch
      colours[c] = lighting
        ? lighting(u, v, ch)
        : plane
          ? plane(j, ch)
          : sums[4 * left + ch] + (pos - left) * (sums[4 * right + ch] - sums[4 * left + ch])
      levels[k] = Math.max(levels[k], Math.abs(p[4 * j + ch] - colours[c]))
    }
    hist[levels[k]]++
  }
  let minDelta = 1,
    changed = used - hist[0]
  while (changed > budget && minDelta < threshold) changed -= hist[minDelta++]
  if (!changed || changed > budget) return false
  for (let k = 0; k < used; k++) {
    if (levels[k] < minDelta) continue
    const j = targets[k]
    mask[j] = 1
    for (let c = 0; c < 3; c++) p[4 * j + c] = colours[3 * k + c]
  }
  if (plane && grain) {
    // Match mild texture differences on the paint between characters too.
    // These pixels remain *inside* the scene comparison. Only the ink mask
    // exempts a location from that test or uses up the edit budget.
    for (let k = 0; k < count; k++) {
      const j = inside[k]
      if (mask[j] || pixels[offset(j % w, Math.floor(j / w))] === hardware) continue
      if (
        Math.abs(p[4 * j] - plane(j, 0)) > 14 ||
        Math.abs(p[4 * j + 1] - plane(j, 1)) > 14 ||
        Math.abs(p[4 * j + 2] - plane(j, 2)) > 14
      )
        continue
      for (let ch = 0; ch < 3; ch++) p[4 * j + ch] = plane(j, ch)
      grain[j] = 1
    }
  }
  return changed
}
