import { bounds, clamp, type Point, type Hit, type Kind } from './regions.ts'

export function symbolFormat(kind: Kind, width: number, height: number) {
  return kind === 'boarding_pass' || width > height * 1.8 ? 'PDF417' : 'QRCode'
}

// Fallback for a torn, low-resolution or out-of-focus symbol which today's
// decoder misses. Require dense, high-contrast light/dark transitions over
// a compact area. Use only as a hint on documents, never on distant foliage.
export function visualCodes({ width: w, height: h, data }: Pick<ImageData, 'width' | 'height' | 'data'>) {
  const step = clamp(Math.round(Math.min(w, h) / 65), 6, 20)
  const cols = Math.floor(w / step) - 1,
    rows = Math.floor(h / step) - 1
  if (cols < 4 || rows < 4) return []
  const ink = new Uint8Array(w * h)
  for (let j = 0; j < ink.length; j++) ink[j] = (data[j * 4] + 2 * data[j * 4 + 1] + data[j * 4 + 2]) >> 2
  const cells = new Uint8Array(cols * rows)
  const side = step * 2,
    area = side * side
  for (let r = 0; r < rows; r++)
    for (let c = 0; c < cols; c++) {
      const start = r * step * w + c * step
      let low = 255,
        high = 0
      for (let v = 0; v < side; v++)
        for (let i = start + v * w; i < start + v * w + side; i++) {
          low = Math.min(low, ink[i])
          high = Math.max(high, ink[i])
        }
      if (high - low < 65) continue
      const threshold = (high + low) * 0.5
      let black = 0,
        xEdges = 0,
        yEdges = 0
      for (let v = 0; v < side; v++)
        for (let u = 0; u < side; u++) {
          const i = start + v * w + u
          const dark = ink[i] < threshold
          if (dark) black++
          if (u && ink[i - 1] < threshold !== dark) xEdges++
          if (v && ink[i - w] < threshold !== dark) yEdges++
        }
      if (
        black > area * 0.24 &&
        black < area * 0.77 &&
        (Math.max(xEdges, yEdges) > 0.17 * area || xEdges + yEdges > 0.23 * area)
      )
        cells[r * cols + c] = 1
    }
  const result: Hit[] = []
  // Bridge one quiet strip between runs of parallel bars.
  for (let r = 1; r < rows - 1; r++)
    for (let c = 1; c < cols - 1; c++) {
      const j = r * cols + c
      if ((cells[j - 1] && cells[j + 1]) || (cells[j - cols] && cells[j + cols])) cells[j] = 1
    }
  for (let i = 0; i < cells.length; i++) {
    if (!cells[i]) continue
    const indices = [i],
      points: Point[] = []
    cells[i] = 0
    for (let k = 0; k < indices.length; k++) {
      const j = indices[k],
        x = j % cols,
        y = Math.floor(j / cols)
      points.push([(x + 1) * step, (y + 1) * step])
      for (const n of [x ? j - 1 : -1, x < cols - 1 ? j + 1 : -1, j - cols, j + cols]) {
        if (cells[n]) {
          cells[n] = 0
          indices.push(n)
        }
      }
    }
    if (points.length < 13) continue
    const { quad: core, width, height } = rectangle(points, w, h, step)
    const size = width * height
    if (
      height < 3 * step ||
      width < 5 * step ||
      width / height > 9 ||
      size > 0.14 * w * h ||
      (points.length * step * step) / size < 0.5
    )
      continue
    const quad = paperSymbol(core, width, height, w, h, ink, step)
    if (!quad) continue
    result.push({ kind: width / height < 1.42 ? 'qr_code' : 'boarding_pass', box: bounds(quad), quad })
  }
  return result
}

// A run of fine detail in hair or wood grain can look like a code. Require
// a light, fairly uniform paper border. Walk out to the quiet zone on all
// four sides so sparse guard bars aren't left beside the replacement.
function paperSymbol(
  core: Point[],
  width: number,
  height: number,
  w: number,
  h: number,
  ink: Uint8Array,
  step: number,
) {
  const [a, b, , d] = core.map(([x, y]) => [x * w, y * h])
  function point(u: number, v: number): Point {
    return [
      a[0] + ((b[0] - a[0]) * u) / width + ((d[0] - a[0]) * v) / height,
      a[1] + ((b[1] - a[1]) * u) / width + ((d[1] - a[1]) * v) / height,
    ]
  }
  function tone(u: number, v: number) {
    const [x, y] = point(u, v)
    if (x < 0 || x >= w || y < 0 || y >= h) return 0
    return ink[Math.floor(x) + Math.floor(y) * w]
  }
  const samples: number[] = []
  for (let y = 0; y < height; y += height / 36)
    for (let x = 0; x < width; x += width / 48) samples.push(tone(x, y))
  samples.sort((a, b) => a - b)
  const black = samples[Math.floor(samples.length * 0.1)],
    white = samples[Math.floor(samples.length * 0.9)]
  if (white < 138 || white - black < 72) return
  const threshold = white - (white - black) * 0.36
  function edge(vertical: boolean, end: boolean) {
    const length = vertical ? height : width,
      span = vertical ? width : height
    let gap = 0,
      last = 0
    for (let t = 0; t < Math.max(step * 2, length * 0.54); t++) {
      const u = end ? length + t : -t
      let dark = 0
      for (let j = 0; j < 32; j++) {
        const v = ((j + 4) * span) / 40
        if ((vertical ? tone(v, u) : tone(u, v)) < threshold) dark++
      }
      if (dark > 3) {
        gap = 0
        last = t
      } else if (++gap >= Math.max(8, step * 0.72)) break
    }
    return end ? length + last : -last
  }
  const l = edge(false, false),
    r = edge(false, true),
    t = edge(true, false),
    b0 = edge(true, true)
  if ((r - l) * (b0 - t) > Math.min(w * h * 0.16, width * height * 2.8)) return
  let quiet = 0
  for (let i = 2; i < 18; i++) {
    const u = l + ((r - l) * i) / 20,
      v = t + ((b0 - t) * i) / 20
    for (const s of [tone(l - 4, v), tone(r + 4, v), tone(u, t - 4), tone(u, b0 + 4)])
      if (s >= Math.max(130, white - 30)) quiet++
  }
  if (quiet < 46) return
  return [point(l, t), point(r, t), point(r, b0), point(l, b0)].map(
    ([x, y]): Point => [clamp(x / w), clamp(y / h)],
  )
}

// Search a half quadrant for the tightest rotated rectangle. Project back
// to the original image in long-edge-first order for a replacement symbol.
function rectangle(points: Point[], w: number, h: number, step: number) {
  let best = Infinity,
    quad: Point[] = [],
    width = 0,
    height = 0
  for (let angle = -45; angle < 45; angle += 2) {
    const s = Math.sin((angle * Math.PI) / 180),
      c = Math.cos((angle * Math.PI) / 180)
    let l = Infinity,
      r = -Infinity,
      t = Infinity,
      b = -Infinity
    for (const [x, y] of points) {
      const u = x * c + y * s,
        v = -x * s + y * c
      l = Math.min(l, u)
      r = Math.max(r, u)
      t = Math.min(t, v)
      b = Math.max(b, v)
    }
    const pad = step * 0.5
    l -= pad
    r += pad
    t -= pad
    b += pad
    const size = (b - t) * (r - l)
    if (size >= best) continue
    best = size
    const corners = [
      [l, t],
      [r, t],
      [r, b],
      [l, b],
    ]
    if (b - t > r - l) corners.push(corners.shift()!)
    width = Math.max(b - t, r - l)
    height = Math.min(b - t, r - l)
    quad = corners.map(([x, y]) => [clamp((x * c - y * s) / w), clamp((x * s + y * c) / h)])
  }
  return { quad, width, height }
}
