import { clamp, type Hit, type Box } from './regions.ts'
import { fill } from './pixels.ts'

// A stamp may include lettering too fine or curved for OCR. Limit this pass
// to dense paper documents with a code and a connected light sheet around it.
// Run after all fills and before drawing the replacement symbols.
export function finishPage(
  source: Uint8ClampedArray,
  p: Uint8ClampedArray,
  w: number,
  h: number,
  hits: Hit[],
  mask: Uint8Array,
): Box | null {
  if (hits.length < 6) return null
  const codes = hits.filter((hit) => hit.kind === 'qr_code' || hit.kind === 'boarding_pass')
  if (!codes.length) return null
  const [l, t, r, b] = codes[0].box
  const span = Math.min((r - l) * w, (b - t) * h)
  if (span < 28) return null
  const anchor = Math.floor((b + t) * 0.5 * h) * w + Math.floor((l + r) * 0.5 * w)
  if (!mask[anchor]) return null
  const green = p[anchor * 4 + 1],
    rg = p[anchor * 4] - green,
    bg = p[anchor * 4 + 2] - green
  if (green < 124 || Math.max(Math.abs(rg), Math.abs(bg)) > 36) return null
  const n = w * h,
    page = new Uint8Array(n),
    queue = new Int32Array(n)
  const chroma = (a: Uint8ClampedArray, j: number) => {
    const i = 4 * j,
      g = a[i + 1]
    return Math.max(Math.abs(a[i] - g - rg), Math.abs(a[i + 2] - g - bg))
  }
  queue[0] = anchor
  page[anchor] = 1
  let count = 1
  const gap = clamp(Math.round(span * 0.065), 4, 14)
  const sheet = (j: number) => Math.abs(p[4 * j + 1] - green) <= 20 && chroma(p, j) <= 9
  let minX = w,
    maxX = 0,
    minY = h,
    maxY = 0
  for (let i = 0; i < count; i++) {
    const j = queue[i],
      x = j % w
    const y = Math.floor(j / w)
    minX = Math.min(minX, x)
    maxX = Math.max(maxX, x)
    minY = Math.min(minY, y)
    maxY = Math.max(maxY, y)
    for (const d of [-w, w, -1, 1]) {
      let k = j + d
      if (k < 0 || k >= n || page[k] || (d === -1 && !x) || (d === 1 && x === w - 1)) continue
      // Cross a thin printed outline to reach the paper inside a seal.
      if (!sheet(k)) {
        if (Math.abs(d) === 1 && (x < gap || x >= w - gap)) continue
        k = j + gap * d
        if (k < 0 || k >= n || page[k] || !sheet(k)) continue
      }
      page[k] = 1
      queue[count++] = k
    }
  }
  if (count < 2 * span * span || count > 0.56 * n) return null

  const paper = { minX, minY, maxX, maxY }
  const print = findPrint(w, h, page, queue, gap, paper)
  if (!print) return null
  const { box, clean } = print
  // Leave room for the footer and a small correction during the zoom check.
  let area = 0,
    extra = 0
  for (let j = 0; j < n; j++) {
    area += mask[j]
    if (clean[j] && !mask[j]) extra++
  }
  if (extra > n * 0.055 || area + extra > n * 0.3) return null
  fill(p, w, h, clean)
  for (let j = 0; j < n; j++) if (clean[j]) mask[j] = 1
  const protectedCode = new Uint8Array(n)
  for (const {
    box: [x, y, right, bottom],
  } of codes) {
    for (let v = Math.floor(y * h); v < bottom * h; v++)
      protectedCode.fill(1, v * w + Math.floor(x * w), v * w + Math.ceil(right * w))
  }
  const foreign = (j: number) => !protectedCode[j] && chroma(source, j) > 24 && source[4 * j + 1] < green - 13
  repairEdge(p, w, h, mask, queue, page, foreign, gap, span)
  return box
}

function findPrint(
  w: number,
  h: number,
  page: Uint8Array,
  queue: Int32Array,
  gap: number,
  { minX, minY, maxX, maxY }: { minX: number; minY: number; maxX: number; maxY: number },
) {
  const n = w * h
  // Look for narrow print flanked by the same sheet in two directions.
  // Wide objects entering from the edge of the paper never satisfy this.
  const patches = new Uint8Array(n)
  let left = w,
    top = h,
    right = 0,
    bottom = 0,
    used = 0
  const axes = [1, w, w + 1, w - 1]
  for (let y = minY; y <= maxY; y++)
    for (let x = minX; x <= maxX; x++) {
      const j = y * w + x
      if (page[j]) continue
      const search = Math.min(x, w - x - 1, 2 * gap)
      for (let span = 2; span <= search; span++) {
        let votes = 0
        for (const stride of axes) {
          if (page[j - stride * span] && page[j + stride * span]) votes++
        }
        if (votes >= 2 || ((y < span || y + span >= h) && votes && page[j - span] && page[j + span])) {
          patches[j] = 1
          break
        }
      }
      if (!patches[j]) continue
      left = Math.min(left, x)
      right = Math.max(right, x + 1)
      top = Math.min(top, y)
      bottom = Math.max(bottom, y + 1)
      used++
    }
  if (used < 9 || used > 0.04 * n) return null
  // Intersecting strokes can hide the paper on both axes. Fill small
  // holes enclosed by the reconstructed sheet, without crossing its edge.
  const holes = new Uint8Array(n)
  for (let j = 0; j < n; j++) if (patches[j]) page[j] = 1
  let extra = 0
  for (let y = top; y < bottom; y++)
    for (let x = left; x < right; x++) {
      const j = y * w + x
      if (page[j]) continue
      queue[0] = j
      page[j] = 2
      let size = 1,
        touches = false
      for (let k = 0; k < size; k++) {
        const q = queue[k],
          u = q % w,
          v = Math.floor(q / w)
        if (u <= left || u + 1 >= right || v <= top || v + 1 >= bottom) {
          touches = true
          continue
        }
        for (const near of [q - 1, q + 1, q + w, q - w]) {
          if (page[near]) continue
          page[near] = 2
          queue[size++] = near
        }
      }
      if (touches || size > (gap * 4) ** 2 || size + used + extra > 0.04 * n) continue
      extra += size
      for (let k = 0; k < size; k++) holes[queue[k]] = 1
    }
  // Include the anti-aliased edge, so ink with almost the same brightness
  // as the paper cannot survive as a trace around the replacement.
  const clean = holes.slice()
  for (let y = top; y < bottom; y++)
    for (let x = left; x < right; x++) {
      const j = y * w + x
      if (!holes[j] && !patches[j]) continue
      for (let v = Math.max(y - 2, 0); v <= Math.min(y + 2, h - 1); v++)
        for (let u = Math.max(x - 2, 0); u <= Math.min(x + 2, w - 1); u++) {
          const k = v * w + u
          if (page[k] === 1) clean[k] = 1
        }
    }

  const box: Box = [
    Math.max(left - 2, 0) / w,
    Math.max(top - 2, 0) / h,
    Math.min(right + 2, w) / w,
    Math.min(bottom + 2, h) / h,
  ]
  return { box, clean }
}

function repairEdge(
  p: Uint8ClampedArray,
  w: number,
  h: number,
  mask: Uint8Array,
  queue: Int32Array,
  page: Uint8Array,
  foreign: (j: number) => boolean,
  gap: number,
  span: number,
) {
  // Text boxes sometimes extend over a hand or the cover of a pass.
  // Trace only broad stretches of a different material that continue into
  // the fill from outside. Reconstruct their colour from unmasked neighbours.
  // Never copy a source pixel back into a repair, even at the edge.

  const depth = clamp(Math.round(span * 0.2), 9, 36)
  const step = Math.max(3, Math.floor(gap / 2))
  const reached = new Uint8Array(w * h)
  let last = 0
  for (let y = gap; y < h - gap; y++)
    for (let x = gap; x < w - gap; x++) {
      const j = y * w + x
      if (!mask[j] || !foreign(j)) continue
      let support = 0
      for (let v = -step; v <= step; v++) for (let u = -step; u <= step; u++) if (foreign(j + v * w + u)) support++
      if (support < 0.74 * (step * 2 + 1) ** 2) continue
      reached[j] = 1
      if (
        [-1, 1, -w, w].some(
          (d) =>
            !mask[j + d] &&
            foreign(j + d) &&
            page[j + d * gap] !== 1 &&
            !mask[j + d * gap] &&
            foreign(j + d * gap),
        )
      ) {
        reached[j] = 3
        queue[last++] = j
      }
    }
  let first = 0
  for (let layer = 0; layer < depth && first < last; layer++) {
    const end = last
    while (first < end) {
      const j = queue[first++]
      const sums = [0, 0, 0]
      let samples = 0
      for (const k of [j - 1, j + 1, j - w, j + w, j - w - 1, j - w + 1, j + w - 1, j + w + 1]) {
        if (reached[k] !== 2 && (mask[k] || !foreign(k))) continue
        for (let c = 0; c < 3; c++) sums[c] += p[4 * k + c]
        samples++
      }
      if (!samples) continue
      for (let c = 0; c < 3; c++) p[4 * j + c] = sums[c] / samples
      reached[j] = 2
      for (const k of [j - 1, j + 1, j - w, j + w])
        if (reached[k] === 1) {
          reached[k] = 3
          queue[last++] = k
        }
    }
  }
}
