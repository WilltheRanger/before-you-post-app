import { area, bounds, clamp, intersect, namedStreet, type Hit, type Point } from './regions.ts'

type Frame = Pick<ImageData, 'data' | 'width' | 'height'>
type Run = { x: number; start: number; end: number }
const resolution = 32
const median = (values: number[]) => values.sort((a, b) => a - b)[Math.floor(values.length / 2)]

// A second street blade can be almost edge-on. Look for a sloped edge
// that spans most of the matching paint and touches the first sign.
function fit(runs: Run[], cols: number) {
  if (runs.length < 14) return
  const l = runs[0].x - 0.5,
    r = runs[runs.length - 1].x + 0.5
  if (r - l < 20 || r - l > 104 || runs.length < 0.58 * (r - l)) return
  if ((l + r) / 2 < cols * 0.15 || (l + r) / 2 > cols * 0.85) return
  const quarter = Math.ceil(runs.length / 4)
  const slopes = []
  for (const a of runs.slice(0, quarter))
    for (const b of runs.slice(-quarter)) slopes.push((b.end - a.end) / (b.x - a.x))
  const slope = median(slopes)
  if (Math.abs(slope) < 0.27 || Math.abs(slope) > 1.35) return
  const base = median(runs.map((c) => c.end - c.x * slope))
  const bottom = (x: number) => base + x * slope
  const inliers = runs.filter((c) => Math.abs(c.end - bottom(c.x)) <= 3)
  if (inliers.length < (r - l) * 0.5) return
  const thick = median(inliers.map((c) => c.end - c.start + 1))
  if (thick < 21 || thick > 51 || Math.min(bottom(l), bottom(r)) > thick + 10) return
  return { l, r, left: bottom(l), right: bottom(r), thick }
}

function candidate({ data: p, width: w, height: h }: Frame, hit: Hit) {
  if (!hit.quad) return
  const [a, b, , d] = hit.quad.map(([x, y]) => [x * w, y * h])
  const ux = b[0] - a[0],
    uy = b[1] - a[1],
    vx = d[0] - a[0],
    vy = d[1] - a[1]
  const height = Math.hypot(vx, vy)
  const cols = Math.round((resolution * Math.hypot(ux, uy)) / height)
  if (height < 18 || cols < 68 || cols > 528 || ux * vy <= vx * uy) return
  const point = (x: number, y: number): Point => [
    a[0] + (ux * x) / cols + (vx * y) / resolution,
    a[1] + (uy * x) / cols + (vy * y) / resolution,
  ]
  function pixel(x: number, y: number) {
    const [u, v] = point(x, y)
    return u >= 0 && v >= 0 && u < w && v < h ? 4 * (Math.floor(v) * w + Math.floor(u)) : -1
  }
  // Use the paint between characters. A neutral surface does not give
  // enough evidence to connect two separate panels.
  const samples: number[] = []
  for (let x = 1; x < cols; x += 3)
    for (let y = 4; y < 30; y += 3) {
      const i = pixel(x, y)
      if (i >= 0) samples.push(i)
    }
  if (samples.length < 48) return
  const paint = [0, 1, 2].map((c) => median(samples.map((i) => p[i + c])))
  const hi = paint.indexOf(Math.max(...paint)),
    lo = paint.indexOf(Math.min(...paint))
  const range = paint[hi] - paint[lo]
  if (range < 32) return
  const mid = 3 - hi - lo,
    ratio = (paint[mid] - paint[lo]) / range
  function matches(i: number) {
    if (i < 0) return false
    const chroma = p[i + hi] - p[i + lo]
    return (
      chroma >= Math.max(16, range * 0.3) &&
      chroma <= range * 1.55 &&
      p[i + hi] <= paint[hi] * 1.4 + 10 &&
      Math.abs(p[i + mid] - p[i + lo] - ratio * chroma) < 15
    )
  }
  if (samples.filter(matches).length < samples.length * 0.38) return

  for (const dir of [1, -1]) {
    const at = (v: number) => (dir === 1 ? resolution + v : -v)
    const groups: Run[][] = []
    for (let x = 0; x <= cols; x++) {
      let start = 1,
        last = 0,
        count = 0,
        best = 0
      let run: Run | undefined
      for (let y = 1; y <= 80; y++) {
        if (!matches(pixel(x, at(y)))) continue
        if (y - last > 3 || !count) {
          start = y
          count = 0
        }
        last = y
        if (++count > best) {
          run = { x, start, end: y }
          best = count
        }
      }
      if (!run || best < 15 || run.end >= 79) continue
      const prior = groups.at(-1)
      if (!prior || x - prior[prior.length - 1].x > 7) groups.push([run])
      else prior.push(run)
    }
    for (const group of groups) {
      const edge = fit(group, cols)
      if (!edge) continue
      const { l, r, left, right, thick } = edge
      const a = at(left),
        b = at(right)
      const top = dir === 1 ? -thick : 0
      const quad = [point(l, a + top), point(r, b + top), point(r, b + top + thick), point(l, a + top + thick)]
      if (quad.every(([x, y]) => x >= 0 && x < w && y >= 0 && y < h))
        return quad.map(([x, y]): Point => [x / w, y / h])
    }
  }
}

export function crossing(image: Frame, hits: Hit[]) {
  for (const anchor of hits.filter((r) => r.kind === 'street_sign' && r.quad && !r.reviewOnly).slice(0, 3)) {
    const view = candidate(image, anchor)
    if (!view) continue
    const box = bounds(view)
    if (hits.some((r) => r !== anchor && intersect(box, r.box) > 0.45 * Math.min(area(box), area(r.box)))) continue
    return view
  }
}

function project([a, b, , d]: Point[], x: number, y: number): Point {
  return [a[0] + (b[0] - a[0]) * x + (d[0] - a[0]) * y, a[1] + (b[1] - a[1]) * x + (d[1] - a[1]) * y]
}

// A fragment on a previously confirmed street sign still needs review
// even if the suffix has disappeared. Never fill the whole panel on retry.
export function recheckSide(view: Point[], hits: Hit[]): Hit[] {
  return hits.map((hit) => {
    const [l, t, r, b] = hit.box
    const quad = [project(view, l, t), project(view, r, t), project(view, r, b), project(view, l, b)]
    return {
      ...hit,
      kind: hit.kind === 'business_name' ? 'street_sign' : hit.kind,
      quad,
      box: bounds(quad),
      reviewOnly: true,
    }
  })
}

export function sideReading(view: Point[], hits: Hit[]): Hit | undefined {
  const words = hits
    .filter((r) => !r.reviewOnly && r.text && (r.kind === 'street_sign' || r.kind === 'business_name'))
    .sort((a, b) => a.box[0] - b.box[0])
  if (!words.some((r) => r.kind === 'street_sign') || words.length > 3 || hits.length !== words.length) return
  for (let i = 1; i < words.length; i++) {
    const [, y0, x1, y1] = words[i - 1].box,
      [l, t, , b] = words[i].box
    if (l - x1 > 0.25 || Math.min(b, y1) - Math.max(t, y0) < 0.5 * Math.min(b - t, y1 - y0)) return
  }
  const text = words.map((r) => r.text).join(' ')
  if (!namedStreet(text)) return
  const l = Math.min(...words.map((r) => r.box[0])),
    r = Math.max(...words.map((r) => r.box[2]))
  if (r - l < 0.35 || !words.some((r) => r.box[3] - r.box[1] > 0.35)) return
  const left = clamp(l - 0.04),
    right = clamp(r + 0.04)
  // Text detection can fill the height of the crop. Leave a margin
  // for the folded rims where the two plates meet.
  const quad = [
    project(view, left, 0.08),
    project(view, right, 0.08),
    project(view, right, 0.88),
    project(view, left, 0.88),
  ]
  return { kind: 'street_sign', quad, box: bounds(quad), text, oblique: true }
}
