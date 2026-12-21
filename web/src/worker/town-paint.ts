import { clamp, type Hit } from './regions.ts'
import { side } from './town-masks.ts'
import { lensRow, onLens } from './town-lenses.ts'

const sample = (w: number, h: number, x: number, y: number) =>
  4 * (Math.floor(((y + 0.5) * h) / side) * w + Math.floor(((x + 0.5) * w) / side))

// A post or bracket can fall between every coarse sample. Scan two
// parallel lines outside each edge at photo resolution before erasing.
function crossesEdge(p: Uint8ClampedArray, w: number, h: number, hit: Hit) {
  const [l, t, r, b] = hit.box
  function rail(horizontal: boolean, start: number, end: number, edge: number, direction: number) {
    const length = horizontal ? w : h
    const depth = horizontal ? h : w
    const stride = Math.max(1, Math.round(length / 256))
    let crossings = 0,
      texture = 0,
      pairs = 0
    for (const offset of [1.5, 2.5]) {
      const row = Math.floor((edge + (direction * offset) / side) * depth)
      let crossing = false
      for (let u = Math.floor(start * length) + stride; u < end * length; u++) {
        const j = horizontal ? row * w + u : u * w + row
        const contrast = distance(p, 4 * j, p, 4 * (j - stride * (horizontal ? 1 : w)))
        if (contrast > 44 ** 2) crossing = true
        if (contrast > 14 ** 2) texture++
        pairs++
      }
      if (crossing) crossings++
    }
    // Repeated modest contrasts (twigs, grass, brickwork) are conspicuous
    // when replaced with a flat patch even if no single edge stands out.
    return crossings === 2 || texture > 0.18 * pairs
  }
  return rail(true, l, r, t, -1) || rail(true, l, r, b, 1) || rail(false, t, b, l, -1) || rail(false, t, b, r, 1)
}

// Only fill against a fairly even background. A missing rim, a strong
// horizon or a change of material makes the reconstruction conspicuous.
export function quietBackground(p: Uint8ClampedArray, w: number, h: number, hit: Hit) {
  const [l, t, r, b] = hit.box.map((v) => v * side)
  if (l < 3 || t < 3 || r > side - 3 || b > side - 3) return false
  const sums = [0, 0, 0]
  let squares = 0,
    n = 0
  for (let y = t - 3; y < b + 3; y++)
    for (let x = l - 3; x < r + 3; x++) {
      if (x >= l - 1 && x < r + 1 && y >= t - 1 && y < b + 1) continue
      const i = sample(w, h, x, y)
      for (let c = 0; c < 3; c++) {
        sums[c] += p[i + c]
        squares += p[i + c] ** 2
      }
      n++
    }
  const variance = (squares / n - sums.reduce((sum, value) => sum + (value / n) ** 2, 0)) / 3
  return variance < 24 ** 2 && !crossesEdge(p, w, h, hit)
}

function distance(p: Uint8ClampedArray, i: number, q: Uint8ClampedArray, j: number) {
  return (p[i] - q[j]) ** 2 + (p[i + 1] - q[j + 1]) ** 2 + (p[i + 2] - q[j + 2]) ** 2
}

function room(value: number, delta: number) {
  return delta > 0 ? (255 - value) / delta : delta < 0 ? -value / delta : 1
}

// A boundary in the prediction sometimes cuts straight across a uniform
// surface. Fade inwards from those cells, leaving a genuine colour edge
// crisp. No colour is carried beyond the original silhouette.
function falloff(mask: Uint8Array, guide: Uint8ClampedArray) {
  const alpha = new Float32Array(mask)
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue
    const x = i % side,
      y = Math.floor(i / side)
    let nearest = Infinity
    for (const j of [x ? i - 1 : -1, x < side - 1 ? i + 1 : -1, i - side, i + side]) {
      if (mask[j] === 0) nearest = Math.min(nearest, distance(guide, 4 * i, guide, 4 * j))
    }
    if (nearest >= 70 ** 2) continue
    const contrast = clamp((Math.sqrt(nearest) - 24) / 46)
    for (let v = Math.max(0, y - 2); v <= Math.min(side - 1, y + 2); v++) {
      for (let u = Math.max(0, x - 2); u <= Math.min(side - 1, x + 2); u++) {
        const k = v * side + u
        const d = Math.hypot(u - x, v - y)
        const tint = clamp((d + 0.5) / 3.5)
        const opacity = tint * tint * (3 - 2 * tint)
        alpha[k] = Math.min(alpha[k], opacity + contrast * (1 - opacity))
      }
    }
  }
  return alpha
}

// A coarse boundary can land on continuous paint even when the next
// sample is on a different material. Limit the tint along smooth areas
// of the original, allowing full strength where there is a real edge.
// The fourth byte of each pending pixel holds the maximum channel shift.
function taperTint(
  p: Uint8ClampedArray,
  w: number,
  h: number,
  left: number,
  top: number,
  width: number,
  pending: Uint8ClampedArray,
) {
  const height = pending.length / (4 * width)
  const slope = clamp(Math.round(800 / Math.min(w, h)), 1, 4)
  function bound(i: number, j: number, limit: number) {
    const contrast = Math.max(Math.abs(p[i] - p[j]), Math.abs(p[i + 1] - p[j + 1]), Math.abs(p[i + 2] - p[j + 2]))
    return limit + slope + Math.max(0, contrast - 6)
  }
  // Sweep both ways twice so a small limit can travel around a corner.
  // A neighbour outside the box has no tint. A missing neighbour at the
  // edge of the photo places no restriction on the visible object.
  for (const dir of [1, -1, 1, -1]) {
    for (let row = 0; row < height; row++) {
      const v = dir > 0 ? row : height - 1 - row
      const y = top + v
      for (let col = 0; col < width; col++) {
        const u = dir > 0 ? col : width - 1 - col
        const o = 4 * (v * width + u) + 3
        if (!pending[o]) continue
        const x = left + u
        const i = 4 * (y * w + x)
        if (x - dir >= 0 && x - dir < w)
          pending[o] = Math.min(pending[o], bound(i, i - dir * 4, col ? pending[o - dir * 4] : 0))
        if (y - dir >= 0 && y - dir < h)
          pending[o] = Math.min(pending[o], bound(i, i - dir * 4 * w, row ? pending[o - dir * 4 * width] : 0))
      }
    }
  }
}

export function recolour(p: Uint8ClampedArray, w: number, h: number, hit: Hit, changed?: Uint8Array) {
  const { mask } = hit
  if (!mask) return 0
  const [l, t, r, b] = hit.box
  const cell = (x: number, y: number) => clamp(y, 0, side - 1) * side + clamp(x, 0, side - 1)
  const at = (x: number, y: number) => mask[cell(x, y)]
  // Sample from the original before touching any pixels. At the boundary
  // compare both sides of the edge, even inside a single coarse mask cell.
  const guide = new Uint8ClampedArray(mask.length * 4)
  const inside = new Int16Array(mask.length),
    outside = new Int16Array(mask.length).fill(-1)
  let colourSamples = 0,
    sceneChroma = 0,
    objectChroma = 0
  for (let k = 0; k < mask.length; k++) {
    const i = sample(w, h, k % side, Math.floor(k / side))
    for (let c = 0; c < 3; c++) guide[4 * k + c] = p[i + c]
    const chroma = Math.min(96, Math.max(p[i], p[i + 1], p[i + 2]) - Math.min(p[i], p[i + 1], p[i + 2]))
    if (chroma > 5) colourSamples++
    sceneChroma += chroma
    if (mask[k]) objectChroma += chroma
  }
  if (colourSamples < 4) return 0
  const opacity = falloff(mask, guide)
  const strength = (x: number, y: number) => opacity[cell(x, y)]
  let blueBias = 0,
    samples = 0
  for (let k = 0; k < mask.length; k++) {
    if (!mask[k]) continue
    const x = k % side,
      y = Math.floor(k / side)
    blueBias += guide[4 * k + 2] - Math.max(guide[4 * k], guide[4 * k + 1])
    samples++
    const dx = at(x - 1, y) - at(x + 1, y),
      dy = at(x, y - 1) - at(x, y + 1)
    if ((!dx && !dy) || !at(x - dx, y - dy) || at(x + dx, y + dy)) continue
    const a = cell(x - dx, y - dy) * 4,
      z = cell(x + dx, y + dy) * 4
    if (distance(guide, a, guide, z) > 36 ** 2) {
      inside[k] = a
      outside[k] = z
    }
  }
  // A small badge on a monochrome picture cannot justify adding a
  // coloured patch. A genuinely coloured object on grey still qualifies.
  const chroma = Math.max(sceneChroma / mask.length, objectChroma / Math.max(1, samples))
  const intensity = clamp((chroma - 7) / 7)
  if (!intensity) return 0
  const lamps = hit.kind === 'signal' ? lensRow(p, w, h, hit.box) : undefined
  // Weight blue highlights by their share of the object.
  const cool = clamp(blueBias / Math.max(1, 20 * samples))
  // Stage this small patch until we know the change reaches more than
  // rounding noise or a few stray pixels in an otherwise protected object.
  const left = Math.floor(l * w),
    top = Math.floor(t * h)
  const right = Math.ceil(r * w),
    bottom = Math.ceil(b * h)
  const width = right - left
  const pending = new Uint8ClampedArray(4 * width * (bottom - top))
  let count = 0,
    total = 0,
    visible = 0
  for (let y = top; y < bottom; y++)
    for (let x = left; x < right; x++) {
      const u = ((x + 0.5) / w) * side - 0.5,
        v = ((y + 0.5) / h) * side - 0.5
      const k = Math.round(v) * side + Math.round(u)
      const j = y * w + x,
        i = 4 * j
      if (!mask[k] || changed?.[j]) continue
      total++
      const red = p[i],
        green = p[i + 1],
        blue = p[i + 2]
      const high = Math.max(red, green, blue),
        saturation = high - Math.min(red, green, blue)
      // Preserve the state of a signal. Only the housing should change tone.
      if (hit.kind === 'signal' && (saturation > 26 || (lamps && onLens(lamps, x + 0.5, y + 0.5)))) continue
      const a = Math.floor(u),
        c = Math.floor(v),
        dx = u - a,
        dy = v - c
      const coverage =
        (at(a, c) * (1 - dx) + at(a + 1, c) * dx) * (1 - dy) +
        (at(a, c + 1) * (1 - dx) + at(a + 1, c + 1) * dx) * dy
      const edge = clamp(2 * coverage - 1)
      let mix = edge * edge * (3 - 2 * edge)
      if (outside[k] >= 0) {
        const near = distance(p, i, guide, inside[k]),
          far = distance(p, i, guide, outside[k])
        const support = far / (near + far + 1)
        // If the paint clearly continues to a material boundary, follow
        // that boundary. Otherwise feather *inside* the model silhouette.
        mix += (1 - mix) * clamp((support - 0.8) / 0.17) * clamp(far / 3600)
        mix *= clamp((support - 0.1) / 0.45)
      }
      // Interpolate the falloff at output resolution. Thin housings need
      // a gentler taper or the whole object would be lost.
      const taper =
        (strength(a, c) * (1 - dx) + strength(a + 1, c) * dx) * (1 - dy) +
        (strength(a, c + 1) * (1 - dx) + strength(a + 1, c + 1) * dx) * dy
      // Normalize by the in-mask sample weight so a sharp real edge can
      // still get full-strength colour right up to the material change.
      const fraction = taper / coverage
      mix *= hit.kind === 'signal' ? Math.sqrt(fraction) : fraction
      if (!mix) continue
      // Muted paint, with a single undertone per object. Solve for green to
      // keep the original luminance at each pixel, including fine texture.
      const light = 0.2126 * red + 0.7152 * green + 0.0722 * blue
      // An unlit lens in a night shot may be barely brighter than its
      // housing. Leave those blacks intact even without a visible rim.
      if (hit.kind === 'signal') mix *= clamp((light - 12) / 16)
      const shade = Math.min(46, 10 + 0.3 * saturation, light, 255 - light)
      let rr = light - 0.86 * shade - red
      let bb = light + 0.92 * shade - blue
      // Continuous transitions avoid false edges across a gentle gradient.
      const warm = clamp((red - Math.max(green, blue) - 6) / 36)
      rr += warm * (0.18 * (light - red) - 0.18 * shade - rr)
      bb += warm * (0.15 * (light - blue) + 0.16 * shade - bb)
      rr += cool * (0.12 * (light - red) - 0.3 * shade - rr)
      bb += cool * (0.21 * (light - blue) - 0.55 * shade - bb)
      const gg = -(0.2126 * rr + 0.0722 * bb) / 0.7152
      // Fade the allowed shift to zero approaching a coloured lamp.
      const limit = hit.kind === 'signal' ? Math.min(38, 1.5 * (27 - saturation)) : hit.kind === 'sign' ? 22 : 38
      mix *=
        intensity *
        Math.min(
          0.72,
          limit / Math.max(1, Math.abs(rr), Math.abs(gg), Math.abs(bb)),
          room(red, rr),
          room(green, gg),
          room(blue, bb),
        )
      const o = 4 * ((y - top) * width + x - left)
      pending[o] = red + rr * mix
      pending[o + 1] = green + gg * mix
      pending[o + 2] = blue + bb * mix
      const delta = Math.max(
        Math.abs(pending[o] - red),
        Math.abs(pending[o + 1] - green),
        Math.abs(pending[o + 2] - blue),
      )
      pending[o + 3] = delta
    }
  taperTint(p, w, h, left, top, width, pending)
  for (let o = 3; o < pending.length; o += 4) if (pending[o] >= 3) visible++
  if (visible < Math.max(3, 0.01 * total)) return 0
  for (let y = top; y < bottom; y++)
    for (let x = left; x < right; x++) {
      const o = 4 * ((y - top) * width + x - left)
      const limit = pending[o + 3]
      if (!limit) continue
      const j = y * w + x,
        i = 4 * j
      const dr = pending[o] - p[i],
        db = pending[o + 2] - p[i + 2]
      const peak = Math.max(Math.abs(dr), Math.abs(db))
      if (limit < peak) {
        pending[o] = p[i] + (dr * limit) / peak
        pending[o + 2] = p[i + 2] + (db * limit) / peak
        pending[o + 1] = p[i + 1] - (0.2126 * (pending[o] - p[i]) + 0.0722 * (pending[o + 2] - p[i + 2])) / 0.7152
      }
      for (let c = 0; c < 3; c++) p[i + c] = pending[o + c]
      if (changed) changed[j] = 1
      count++
    }
  return count
}
