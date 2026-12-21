import { area, clamp, type Box, type Hit } from './regions.ts'

// The segmenter emits six 64x64 planes. Only a connected, high-confidence
// component may drive a colour change, never its entire bounding rectangle.
const side = 64,
  count = side * side
const kinds = ['bin', 'mailbox', 'meter', 'sign', 'signal'] as const
const confidence = 0.84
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

// Max fills one cell beyond the core. At the next cell, include a narrow
// protrusion only where the original view or both views still support it.
// Growing the whole silhouette twice takes too much background with it.
function fringe(hit: Hit, whole: Float32Array, zoom: Float32Array) {
  const plane = (1 + kinds.findIndex((kind) => kind === hit.kind)) * count
  const mask = hit.mask!
  const [l, t, r, b] = hit.box.map((v) => v * side)
  const extra = new Set<number>()
  for (let y = Math.max(0, t - 2); y < Math.min(side, b + 2); y++) {
    for (let x = Math.max(0, l - 2); x < Math.min(side, r + 2); x++) {
      const i = y * side + x,
        j = plane + i
      if (mask[i] || !(whole[j] >= 0.35 || (whole[j] > 0.025 && zoom[j] >= 0.6))) continue
      let distance = 3,
        connected = false
      for (let v = Math.max(0, y - 2); v <= Math.min(side - 1, y + 2); v++)
        for (let u = Math.max(0, x - 2); u <= Math.min(side - 1, x + 2); u++) {
          const cell = v * side + u
          const d = Math.max(Math.abs(u - x), Math.abs(v - y))
          if (mask[cell]) distance = Math.min(distance, d)
          if (d === 1 && (mask[cell] || (whole[plane + cell] >= 0.35 && zoom[plane + cell] >= 0.6)))
            connected = true
        }
      if (distance === 2) extra.add(i)
      // A narrow lid or tip needs the same margin as the body. Require
      // support in a neighbouring cell before trusting a close view alone.
      if (distance <= 2 && (whole[j] > confidence || (connected && zoom[j] > 0.8))) {
        for (let v = Math.max(0, y - 1); v <= Math.min(side - 1, y + 1); v++)
          for (let u = Math.max(0, x - 1); u <= Math.min(side - 1, x + 1); u++) extra.add(v * side + u)
      }
    }
  }
  return [...extra]
}

export function components(whole: Float32Array, windows: Float32Array[] = []) {
  const zoom = windows.length ? zoomScores(windows) : null
  // A street detail can be easier to recognise close up. Retain very strong
  // zooms, otherwise use the geometric mean to penalise disagreement.
  const probabilities = zoom
    ? whole.map((p, j) => (p > 0.1 && zoom[j] > 0.94 ? Math.max(p, zoom[j]) : Math.sqrt(p * zoom[j])))
    : whole
  if (probabilities.length !== count * 6) throw new Error('Invalid town model')
  const labels = new Uint8Array(count)
  for (let i = 0; i < count; i++) {
    let best = zoom ? 0.5 : confidence
    for (let k = 1; k <= 5; k++) {
      const p = probabilities[k * count + i]
      if (p > best) {
        labels[i] = k
        best = p
      }
    }
  }
  // Augment the full-frame detections. A cropped view can join two objects
  // or run off the edge, neither of which should discard a good first mask.
  const result: Hit[] = windows.length ? components(whole) : []
  for (let i = 0; i < count; i++) {
    const k = labels[i]
    if (!k) continue
    const cells = [i]
    labels[i] = 0
    let l = side,
      t = side,
      r = 0,
      b = 0,
      peak = 0
    for (let f = 0; f < cells.length; f++) {
      const j = cells[f],
        x = j % side,
        y = Math.floor(j / side)
      peak = Math.max(peak, probabilities[k * count + j])
      l = Math.min(l, x)
      r = Math.max(r, x + 1)
      t = Math.min(t, y)
      b = Math.max(b, y + 1)
      for (const n of [x ? j - 1 : -1, x < side - 1 ? j + 1 : -1, j - side, j + side]) {
        if (labels[n] === k) {
          labels[n] = 0
          cells.push(n)
        }
      }
    }
    if (
      peak < (zoom ? 0.82 : 0.97) ||
      cells.length < 11 ||
      cells.length > count * 0.14 ||
      Math.min(r - l, b - t) < 2
    )
      continue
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
    result.push({ kind: kinds[k - 1], box: [l / side, t / side, r / side, b / side], mask, canErase: !zoom })
  }
  if (zoom) for (const hit of result) hit.fringe = fringe(hit, whole, zoom)
  return result.sort((a, b) => a.box[1] - b.box[1] || a.box[0] - b.box[0])
}

// A detection rescued by a closer view qualifies for a colour change only.
// Max may remove a small object only when the full frame alone supported it.
export function townAction(hit: Hit, erase: boolean, budget: number) {
  const size = area(hit.box)
  if (size > budget || size > 0.12) return 'remaining'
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

export function recolour(p: Uint8ClampedArray, w: number, h: number, hit: Hit, changed?: Uint8Array) {
  const [l, t, r, b] = hit.box
  if (!hit.mask) return
  const at = (x: number, y: number) => hit.mask![clamp(y, 0, 63) * 64 + clamp(x, 0, 63)]
  for (let y = Math.floor(t * h); y < Math.ceil(b * h); y++)
    for (let x = Math.floor(l * w); x < Math.ceil(r * w); x++) {
      const u = ((x + 0.5) / w) * side - 0.5,
        v = ((y + 0.5) / h) * side - 0.5
      if (!at(Math.round(u), Math.round(v))) continue
      const a = Math.floor(u),
        c = Math.floor(v),
        dx = u - a,
        dy = v - c
      const mix =
        (at(a, c) * (1 - dx) + at(a + 1, c) * dx) * (1 - dy) +
        (at(a, c + 1) * (1 - dx) + at(a + 1, c + 1) * dx) * dy
      const j = y * w + x,
        i = 4 * j
      const light = 0.2126 * p[i] + 0.7152 * p[i + 1] + 0.0722 * p[i + 2]
      // Keep highlights, shadows and fine detail. Replace the local paint scheme.
      const newColour = [light * 0.91, light * 1.01, light * 1.08]
      for (let ch = 0; ch < 3; ch++) p[i + ch] += (newColour[ch] - p[i + ch]) * mix * 0.92
      if (changed) changed[j] = 1
    }
}
