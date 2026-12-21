import { clamp, type Hit } from './regions.ts'

const side = 64
const sample = (w: number, h: number, x: number, y: number) =>
  4 * (Math.floor(((y + 0.5) * h) / side) * w + Math.floor(((x + 0.5) * w) / side))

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
  return variance < 24 ** 2
}

function distance(p: Uint8ClampedArray, i: number, q: Uint8ClampedArray, j: number) {
  return (p[i] - q[j]) ** 2 + (p[i + 1] - q[j + 1]) ** 2 + (p[i + 2] - q[j + 2]) ** 2
}

export function recolour(p: Uint8ClampedArray, w: number, h: number, hit: Hit, changed?: Uint8Array) {
  const { mask } = hit
  if (!mask) return 0
  const [l, t, r, b] = hit.box
  const cell = (x: number, y: number) => clamp(y, 0, 63) * side + clamp(x, 0, 63)
  const at = (x: number, y: number) => mask[cell(x, y)]
  // Sample from the original before touching any pixels. At the boundary
  // compare both sides of the edge, even inside a single coarse mask cell.
  const guide = new Uint8ClampedArray(mask.length * 4)
  const inside = new Int16Array(mask.length),
    outside = new Int16Array(mask.length).fill(-1)
  for (let k = 0; k < mask.length; k++) {
    const i = sample(w, h, k % side, Math.floor(k / side))
    for (let c = 0; c < 3; c++) guide[4 * k + c] = p[i + c]
  }
  let blueBias = 0
  for (let k = 0; k < mask.length; k++) {
    if (!mask[k]) continue
    const x = k % side,
      y = Math.floor(k / side)
    blueBias += guide[4 * k + 2] - Math.max(guide[4 * k], guide[4 * k + 1])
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
  let count = 0
  for (let y = Math.floor(t * h); y < Math.ceil(b * h); y++)
    for (let x = Math.floor(l * w); x < Math.ceil(r * w); x++) {
      const u = ((x + 0.5) / w) * side - 0.5,
        v = ((y + 0.5) / h) * side - 0.5
      const k = Math.round(v) * side + Math.round(u)
      const j = y * w + x,
        i = 4 * j
      if (!mask[k] || changed?.[j]) continue
      const red = p[i],
        green = p[i + 1],
        blue = p[i + 2]
      const high = Math.max(red, green, blue),
        saturation = high - Math.min(red, green, blue)
      // Preserve the state of a signal. Only the housing should change tone.
      if (hit.kind === 'signal' && saturation > 26) continue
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
      if (!mix) continue
      // Muted paint, with a single undertone per object. Solve for green to
      // keep the original luminance at each pixel, including fine texture.
      const light = 0.2126 * red + 0.7152 * green + 0.0722 * blue
      const shade = Math.min(46, 10 + 0.3 * saturation, light, 255 - light)
      const dr = shade * (blueBias > 0 ? -0.3 : -0.86)
      const db = shade * (blueBias > 0 ? -0.85 : 0.92)
      const rr = light + dr - red,
        gg = light - (0.2126 * dr + 0.0722 * db) / 0.7152 - green
      const bb = light + db - blue
      mix *= Math.min(0.72, 60 / Math.max(1, Math.abs(rr), Math.abs(gg), Math.abs(bb)))
      p[i] += rr * mix
      p[i + 1] += gg * mix
      p[i + 2] += bb * mix
      if (p[i] === red && p[i + 1] === green && p[i + 2] === blue) continue
      if (changed) changed[j] = 1
      count++
    }
  return count
}
