import { inputSide, side, type Region } from './town-masks.ts'
import type { Box } from './regions.ts'

type Row = { x: number; y: number; step: number; vertical: boolean }
const directions = Array.from({ length: 8 }, (_, i) => [Math.cos((i * Math.PI) / 4), Math.sin((i * Math.PI) / 4)])

// Work in the original photo. A row of three round lenses has three
// nearly uniform centres, each with a darker housing around its rim.
// Colour alone misses monochrome shots and unlit lamps.
export function lensRow(p: Uint8ClampedArray, w: number, h: number, box: Box): Row | undefined {
  const [l, t, r, b] = box
  const width = (r - l) * w,
    height = (b - t) * h
  const vertical = height > width
  const length = Math.max(width, height),
    short = Math.min(width, height)
  if (short < 12 || length < 1.8 * short || length > 4.5 * short) return

  function sample(x: number, y: number) {
    if (x < 0 || y < 0 || x >= w || y >= h) return 255
    const i = 4 * (Math.floor(y) * w + Math.floor(x))
    return Math.max(p[i], p[i + 1], p[i + 2])
  }

  function spokes(x: number, y: number, step: number) {
    const centre = sample(x, y)
    let votes = 0
    for (const [dx, dy] of directions) {
      const inner = sample(x + dx * step * 0.18, y + dy * step * 0.18)
      const rim = sample(x + dx * step * 0.48, y + dy * step * 0.48)
      if (rim < 135 && inner >= rim + 4 && Math.abs(inner - centre) <= Math.max(8, 0.2 * centre)) votes++
    }
    return votes
  }

  // Allow a little slack for the low-resolution model boundary. Require
  // a majority of spokes on every lens. A single circle is insufficient.
  let best: Row | undefined
  let highest = 0
  for (const scale of [0.3, 0.33, 0.27]) {
    const step = scale * length
    for (const offset of [0, -0.04, 0.04]) {
      const x = ((l + r) * w) / 2 + (vertical ? 0 : offset * length)
      const y = ((t + b) * h) / 2 + (vertical ? offset * length : 0)
      const middle = spokes(x, y, step)
      if (middle < 5) continue
      const dx = vertical ? 0 : step,
        dy = vertical ? step : 0
      const first = spokes(x - dx, y - dy, step)
      const last = spokes(x + dx, y + dy, step)
      if (Math.min(first, last) < 5) continue
      const total = first + middle + last
      if (total > highest) {
        best = { x, y, step, vertical }
        highest = total
        if (total === 24) return best
      }
    }
  }
  return best
}

export function onLens(row: Row, x: number, y: number, radius = 0.46) {
  const dx = (x - row.x) / row.step,
    dy = (y - row.y) / row.step
  const along = row.vertical ? dy : dx
  const across = row.vertical ? dx : dy
  const nearest = Math.max(-1, Math.min(1, Math.round(along)))
  return (along - nearest) ** 2 + across ** 2 <= radius ** 2
}

export function coversLenses(row: Row, box: Box, w: number, h: number, single: boolean) {
  const [l, t, r, b] = box
  const width = (r - l) * w,
    height = (b - t) * h
  if (Math.min(width, height) < 0.45 * row.step) return false
  if (Math.max(width, height) <= 1.5 * row.step) return onLens(row, ((l + r) * w) / 2, ((t + b) * h) / 2, 0.29)
  if (single) return false
  let centres = 0
  for (const d of [-row.step, 0, row.step]) {
    const x = (row.x + (row.vertical ? 0 : d)) / w
    const y = (row.y + (row.vertical ? d : 0)) / h
    if (x >= l && x <= r && y >= t && y <= b) centres++
  }
  return centres >= 2
}

// Look for one compact red or green emitter on the exact RGB input to
// the detector. The 64 × 64 mask is too coarse to check a lamp directly.
export function litLamp({ cells, box }: Region, rgb: Float32Array) {
  const plane = inputSide ** 2
  const step = inputSide / side
  const colours = new Uint8Array(plane)
  function light(i: number) {
    const r = rgb[i],
      g = rgb[i + plane],
      b = rgb[i + 2 * plane]
    if (r >= 0.7 && r - Math.max(g, b) >= 0.6) return 1
    if (g >= 0.7 && g - r >= 0.6 && g >= b - 0.1) return 2
    return 0
  }
  let lit = 0,
    clipped = 0,
    highlight = false
  for (const cell of cells) {
    const left = (cell % side) * step,
      top = Math.floor(cell / side) * step
    for (let y = top; y < top + step; y++) {
      for (let x = left; x < left + step; x++) {
        const i = y * inputSide + x
        const r = rgb[i],
          g = rgb[i + plane]
        if (Math.max(r, g) > 0.8 && Math.min(r, g) > 0.6) highlight = true
        colours[i] = light(i)
        if (colours[i]) {
          lit++
          if (Math.max(r, g) >= 0.98) clipped++
        }
      }
    }
  }
  // The emitter should have a highlight and some tonal variation.
  // A coloured surface or blown-out glow alone cannot qualify.
  if (!highlight || lit < 9 || 2 * clipped >= lit || 2 * lit > cells.length * step ** 2) return false
  const [l, t, r, b] = box.map((v) => v * inputSide)
  const margin = 2 * step
  const neighbours = [-inputSide - 1, -inputSide, -inputSide + 1, -1, 1, inputSide - 1, inputSide, inputSide + 1]
  let outside = 0,
    found = false
  // Require a solid 3 × 3 core and fewer similar pixels in the
  // immediate surroundings. Strings of lights often spill outside.
  for (let y = Math.max(0, t - margin); y < Math.min(b + margin, inputSide); y++) {
    for (let x = Math.max(0, l - margin); x < Math.min(r + margin, inputSide); x++) {
      const i = y * inputSide + x
      if (!colours[i]) {
        if (light(i) && ++outside >= lit) return false
      } else if (x > 0 && x + 1 < inputSide && neighbours.every((d) => colours[i + d] === colours[i])) {
        found = true
      }
    }
  }
  return found
}
