import { area, intersect, type Box, type Hit } from './regions.ts'
import { protectLamps } from './town.ts'

type Frame = Pick<ImageData, 'data' | 'width' | 'height'>

// In a zoomed tile, a round metal button can look like a printed zero.
// Check for a continuous rim with similar contrast in most directions.
function hasRim({ data, width: w, height: h }: Frame, [l, t, r, b]: Box) {
  const x = ((l + r) * w) / 2,
    y = ((t + b) * h) / 2
  const size = Math.min((r - l) * w, (b - t) * h)
  if (size < 14 || Math.max((r - l) * w, (b - t) * h) > 1.25 * size) return false
  const light = (u: number, v: number) => {
    if (u < 0 || v < 0 || u >= w || v >= h) return NaN
    const i = 4 * (Math.floor(v) * w + Math.floor(u))
    return (data[i] + 2 * data[i + 1] + data[i + 2]) / 4
  }
  for (const radius of [0.28, 0.33, 0.38]) {
    let dark = 0,
      bright = 0
    for (let i = 0; i < 16; i++) {
      const angle = (Math.PI * i) / 8
      const at = (d: number) => light(x + Math.cos(angle) * size * d, y + Math.sin(angle) * size * d)
      const rim = at(radius)
      const inside = at(0.14) - rim,
        outside = at(0.48) - rim
      if (inside > 28 && outside > 15) dark++
      if (inside < -28 && outside < -15) bright++
    }
    if (Math.max(dark, bright) >= 11) return true
  }
  return false
}

export function protectFixtures(source: Frame, readings: Hit[], objects: Pick<Hit, 'kind' | 'box'>[]) {
  const guarded = protectLamps(source, readings, objects)
  const meters = objects.filter((o) => o.kind === 'meter')
  if (!meters.length) return guarded
  return guarded.map((hit) => {
    if (hit.kind !== 'house_number' || !/^\d$/u.test(hit.text?.trim() ?? '')) return hit
    const size = area(hit.box)
    if (!meters.some((m) => size < area(m.box) * 0.18 && intersect(hit.box, m.box) >= 0.94 * size)) return hit
    return hasRim(source, hit.box) ? { ...hit, reviewOnly: true } : hit
  })
}
