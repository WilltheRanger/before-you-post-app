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
