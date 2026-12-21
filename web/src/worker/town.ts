import { area, intersect, type Box, type Hit } from './regions.ts'
import { quietBackground, recolour } from './town-paint.ts'
import { coversLenses, lensRow } from './town-lenses.ts'

import { classify, confidence, count, fringe, islands, kinds, maxEdit, side } from './town-masks.ts'

export { contextual } from './town-context.ts'

export const townWindows: Box[] = [
  [0, 0, 0.75, 0.75],
  [0.25, 0, 1, 0.75],
  [0, 0.25, 0.75, 1],
  [0.25, 0.25, 1, 1],
]

// Check a second scale before thresholding. Anchor each class to the
// full-frame context, so a crop cannot introduce a new object on its own.
// Project scores onto one grid before extracting connected components.
function zoomScores(windows: Float32Array[]) {
  const out = new Float32Array(count * 6)
  for (const [i, tile] of windows.entries()) {
    const [l, t, r, b] = townWindows[i]
    for (let y = t * side; y < b * side; y++)
      for (let x = l * side; x < r * side; x++) {
        const u = Math.floor((x + 0.5 - l * side) / (r - l)),
          v = Math.floor((y + 0.5 - t * side) / (b - t))
        for (let k = 1; k <= 5; k++) {
          const j = k * count + y * side + x
          const zoom = tile[k * count + v * side + u]
          out[j] = Math.max(out[j], zoom)
        }
      }
  }
  return out
}

// Retain the five-view path for cached single-output models and comparisons.
export function components(whole: Float32Array, windows: Float32Array[] = []) {
  const zoom = windows.length ? zoomScores(windows) : null
  // A street detail can be easier to recognise close up. Retain very strong
  // zooms, otherwise use the geometric mean to penalise disagreement.
  const probabilities = zoom
    ? whole.map((p, j) => (p > 0.1 && zoom[j] > 0.94 ? Math.max(p, zoom[j]) : Math.sqrt(p * zoom[j])))
    : whole
  const labels = classify(probabilities, zoom ? 0.5 : confidence)
  // Augment the full-frame detections. A cropped view can join two objects
  // or run off the edge, neither of which should discard a good first mask.
  const result: Hit[] = windows.length ? components(whole) : []
  for (const { k, cells, box } of islands(labels)) {
    let peak = 0
    for (const j of cells) peak = Math.max(peak, probabilities[k * count + j])
    if (peak < (zoom ? 0.82 : 0.97) || cells.length < 11 || cells.length > count * 0.14) continue
    // Confirm zoom-only components against the original frame. This drops
    // isolated texture on façades and windows.
    if (zoom) {
      let core = 0,
        agreement = 0
      for (const c of cells) {
        const j = k * count + c
        if (whole[j] > 0.6) {
          core++
          if (zoom[j] > 0.8) agreement++
        }
      }
      if (core < 18 || agreement < Math.max(5, 0.3 * cells.length)) continue
      if (result.some((hit) => cells.some((c) => hit.mask![c]))) continue
    }
    const mask = new Uint8Array(count)
    for (const c of cells) mask[c] = 1
    result.push({ kind: kinds[k - 1], box, mask, canErase: !zoom })
  }
  if (zoom) for (const hit of result) hit.fringe = fringe(hit, whole, zoom)
  return result.sort((a, b) => a.box[1] - b.box[1] || a.box[0] - b.box[0])
}

// Max can only remove small, well supported objects. Keep a larger or
// ambiguous detection in the review list even if its core looks compact.
export function townAction(hit: Hit, erase: boolean, budget: number) {
  const size = area(hit.box)
  if (hit.reviewOnly || size > budget || size > maxEdit) return 'remaining'
  return erase && hit.canErase && size < 0.065 && hit.kind !== 'signal' ? 'filled' : 'recoloured'
}

export function silhouette(w: number, h: number, hit: Hit) {
  const out = new Uint8Array(w * h)
  if (!hit.mask) return out
  function paint(i: number, pad: number, margin = 0) {
    const x = i % side,
      y = Math.floor(i / side)
    const l = Math.max(0, Math.floor(((x - pad) * w) / side) - margin),
      r = Math.min(w, Math.ceil(((x + 1 + pad) * w) / side) + margin)
    const top = Math.max(0, Math.floor(((y - pad) * h) / side) - margin)
    const bottom = Math.min(h, Math.ceil(((y + 1 + pad) * h) / side) + margin)
    for (let v = top; v < bottom; v++) out.fill(1, v * w + l, v * w + r)
  }
  for (let i = 0; i < count; i++) if (hit.mask[i]) paint(i, 1)
  // The last predicted cell can end partway through a curved edge in
  // the original. Pad just these supported tips by less than one cell.
  const margin = Math.min(10, Math.floor((0.75 * Math.min(w, h)) / side))
  for (const i of hit.fringe ?? []) paint(i, 0, margin)
  return out
}

// A zoomed lamp can be read as a digit or part of a short word. Keep
// the reading and its original kind for review and the hard-fail rules.
export function protectLamps(
  source: Pick<ImageData, 'width' | 'height' | 'data'>,
  readings: Hit[],
  objects: Pick<Hit, 'kind' | 'box'>[],
) {
  const signals = objects.filter((hit) => hit.kind === 'signal')
  if (!signals.length || !readings.length) return readings
  const { data, width, height } = source
  const rows = signals.map(({ box }) => lensRow(data, width, height, box))
  return readings.map((hit) => {
    if (!hit.quad || !hit.text || hit.text.trim().length > 4) return hit
    const digit = hit.kind === 'house_number' && /^\d$/.test(hit.text.trim())
    if (!digit && hit.kind !== 'business_name') return hit
    if (
      rows.some(
        (row, i) =>
          row &&
          intersect(signals[i].box, hit.box) >= 0.65 * area(hit.box) &&
          coversLenses(row, hit.box, width, height, digit),
      )
    )
      return { ...hit, reviewOnly: true }
    if (digit) return hit
    const [l, t, r, b] = hit.box
    const w = (r - l) * width,
      h = (b - t) * height
    if (Math.max(w, h) < 1.5 * Math.min(w, h)) return hit
    if (!signals.some((s) => intersect(s.box, hit.box) >= Math.max(0.65 * area(hit.box), 0.4 * area(s.box))))
      return hit
    let lit = 0,
      dark = 0
    for (let i = 0; i < 24; i++)
      for (let j = 0; j < 24; j++) {
        const x = Math.floor(l * width + ((j + 0.5) * w) / 24)
        const y = Math.floor(t * height + ((i + 0.5) * h) / 24)
        const p = 4 * (y * width + x)
        const high = Math.max(data[p], data[p + 1])
        if (high >= 135 && high - Math.min(data[p], data[p + 1], data[p + 2]) > 65) lit++
        if (Math.max(high, data[p + 2]) < 100) dark++
      }
    return lit >= 0.04 * 24 ** 2 && dark >= 0.2 * 24 ** 2 ? { ...hit, reviewOnly: true } : hit
  })
}

// Select actions and paint on the actual photo. Fills are queued for a
// single reconstruction alongside any other removals in the same pass.
export function applyTown(
  source: Pick<ImageData, 'width' | 'height' | 'data'>,
  output: Uint8ClampedArray,
  town: Hit[],
  erase: boolean,
  budget: number,
  text: Hit[] = [],
) {
  const { width: w, height: h } = source
  const edited = new Uint8Array(w * h)
  const skipped: Hit[] = [],
    filled: Hit[] = [],
    recoloured: Hit[] = []
  for (const hit of town) {
    // An apparent part of a larger sign can be a logo or glyph. The
    // text pass already handles it. Never paint it a second time.
    if (!hit.mask || text.some((r) => !r.reviewOnly && intersect(r.box, hit.box) > 0.28 * area(hit.box))) continue
    const action = townAction(hit, erase, budget)
    if (action === 'remaining') {
      skipped.push(hit)
      continue
    }
    if (action === 'filled' && quietBackground(source.data, w, h, hit)) filled.push(hit)
    else if (recolour(output, w, h, hit, edited)) recoloured.push(hit)
    else {
      skipped.push(hit)
      continue
    }
    budget -= area(hit.box)
  }
  return { edited, skipped, filled, recoloured }
}

export { quietBackground, recolour }
