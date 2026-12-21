// Everything in this file uses upright, normalized [left,top,right,bottom] coordinates.
export type Box = [number, number, number, number]
export type Point = [number, number]
export const types = [
  'house_number',
  'street_sign',
  'map_or_address_text',
  'business_name',
  'bin_hauler',
  'utility_tag',
  'community_sign',
  'yard_sign',
  'license_plate',
  'boarding_pass',
  'paper_mark',
  'qr_code',
  'landmark',
  'reflection',
  'skyline',
  'road_marking',
  'vegetation',
  'yard_decor',
  'tower',
  'house',
  'instruction_text',
  'other',
  'bin',
  'sign',
  'mailbox',
  'meter',
  'signal',
  'selection',
] as const
export type Kind = (typeof types)[number]
export type Hit = {
  kind: Kind
  box: Box
  // Private to the worker. The UI gets only the kind, box and action.
  text?: string
  quad?: Point[]
  mask?: Uint8Array
  fringe?: number[]
  canErase?: boolean
  reviewOnly?: boolean
  oblique?: boolean
}
export type Change = { kind: Kind; box: Box; action: 'filled' | 'swapped' | 'recoloured' | 'remaining' }
export type Position = { latitude: number; longitude: number }
export type Live = Position & { accuracy: number; timestamp: number }

export const clamp = (n: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, n))
export const area = ([l, t, r, b]: Box) => (r - l) * (b - t)
export function validBox(v: unknown): v is Box {
  return (
    Array.isArray(v) &&
    v.length === 4 &&
    v.every((n) => Number.isFinite(n) && n >= 0 && n <= 1) &&
    v[2] > v[0] &&
    v[3] > v[1]
  )
}
export function bounds(points: Point[]): Box {
  const xs = points.map(([x]) => clamp(x)),
    ys = points.map(([, y]) => clamp(y))
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
}
export function expand([l, t, r, b]: Box, x: number, y = x): Box {
  return [clamp(l - x), clamp(t - y), clamp(r + x), clamp(b + y)]
}
export function intersect(a: Box, b: Box) {
  return (
    Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) *
    Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]))
  )
}

// Keep in sync with the server's STREET_WORD for partial and compound names.
const suffix =
  /\b(st|street|rd|road|ave|avenue|blvd|boulevard|dr|drive|ln|lane|ct|court|pl|place|pkwy|parkway|way|cir|circle|ter|terrace|hwy|highway|trl|trail|rue|chemin|calle|avenida|rua|strada|vicolo|piazza)\b|(?:straat|straße|strasse|gasse|laan|plein)\b|[路街巷道町]([0-9０-９号番地段弄丁目]|$)/iu
// A suffix alone is enough to warn. Automatically repairing a second
// sign from an oblique reading needs evidence of a name as well.
export function namedStreet(text: string) {
  const t = text.normalize('NFKC')
  return suffix.test(t) && t.replace(suffix, '').replace(/[^\p{L}]/gu, '').length >= 2
}
// Orders and phrases that use a street word but name no street.
const order =
  /\b(?:one|wrong|all|give|right[ -]of)[ -]?way\b|\bdrive[ -]?(?:thru|through|in|slow(?:ly)?|carefully)\b|\broad ?(?:work|closed|narrows)\b/giu
const unit = /\b(?:apt|apartment|suite|ste|unit)\b\.?\s*#?\s*\d/i
const numbered = /^(?:exit|gate|room|level|limit|route|lane|line|table|page)\s*\d/i
export function classify(text: string): Kind {
  const t = text.normalize('NFKC').trim()
  if (/^#?\s*\d{1,6}[a-z]?$/i.test(t)) return 'house_number'
  const street = suffix.test(t.replace(order, ' '))
  // A web address ends in letters: "4.99" and "10.30" are a price and a time.
  if (/\d[\d .()+-]{5,}\d|https?:|www\.|\.\p{L}{2,6}\b|@/iu.test(t) || (street && /\d/.test(t)) || unit.test(t))
    return 'map_or_address_text'
  if (street) return 'street_sign'
  if (/^(?=.*[A-Za-z])(?=.*[0-9])[A-Za-z0-9]{5,9}$/.test(t.replace(/[ -]/g, '')) && !numbered.test(t))
    return 'license_plate'
  return 'business_name'
}
export const hard = (kind: Kind) => ['house_number', 'street_sign', 'map_or_address_text'].includes(kind)
// Parts of the view, not marks on a thing: the phone points these out and leaves the edit to the server.
const views: Kind[] = [
  'landmark',
  'reflection',
  'skyline',
  'road_marking',
  'vegetation',
  'yard_decor',
  'tower',
  'house',
  'other',
]
export const scene = (kind: Kind) => views.includes(kind)

// Avoid inventing a real street or merchant. No street substitution without
// confirmed absence within 25 miles. Even random numbers must survive a re-read.
export function standIn(kind: Kind, text: string, used: ReadonlySet<string> = new Set()) {
  if (kind === 'license_plate') return text.toUpperCase() === 'SAMPLE' ? 'DEMO' : 'SAMPLE'
  if (kind === 'house_number') {
    const n = clamp(text.replace(/\D/g, '').length, 2, 5)
    const start = 10 ** (n - 1)
    let next = start + (crypto.getRandomValues(new Uint32Array(1))[0] % (9 * start))
    if (String(next) === text.replace(/\D/g, '')) next = next === start ? start + 1 : next - 1
    return String(next)
  }
  if (kind !== 'business_name' || text.trim().length < 3) return null
  const words = text.length > 7 ? ['WELCOME', 'ENTRANCE', 'OPEN'] : ['OPEN', 'HELLO', 'HI']
  return words.find((w) => !text.toUpperCase().includes(w) && !used.has(w)) ?? null
}

function wordFragment(word: string, part: string) {
  if (part.length < 2 || part.length >= word.length || !/^\p{L}+$/u.test(part)) return false
  const whole = word.toUpperCase(),
    cut = part.toUpperCase()
  if (whole.includes(cut)) return true
  // Four matching letters plus one clipped character at a tile edge.
  return cut.length >= 5 && (whole.includes(cut.slice(1)) || whole.includes(cut.slice(0, -1)))
}

// Project a second quadrilateral onto the axes of the first line. Axis-aligned
// bounding boxes alone collapse separate rows of text on a rotated document.
function overlap(a: Hit, b: Hit): Hit | null {
  // An object and a line of text on it are independent observations.
  // Both must still be available when the saved photo is checked again.
  if ((a.mask || b.mask) && a.kind !== b.kind) return null
  if (intersect(a.box, b.box) <= 0.6 * Math.min(area(a.box), area(b.box))) return null
  if (a.quad && b.quad) {
    const [p, q, , r] = a.quad
    const u = q[0] - p[0],
      v = q[1] - p[1],
      s = r[0] - p[0],
      t = r[1] - p[1]
    const det = u * t - v * s
    if (Math.abs(det) < 1e-10) return null
    const xs = b.quad.map(([x, y]) => ((x - p[0]) * t - (y - p[1]) * s) / det)
    const ys = b.quad.map(([x, y]) => ((y - p[1]) * u - (x - p[0]) * v) / det)
    const rect: Box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
    const common = intersect(rect, [0, 0, 1, 1])
    if (common < 0.72 * Math.min(1, area(rect))) return null
    if (common >= 0.97 * area(rect)) return a
    // A tile that starts midway down a known word may extend into the
    // bracket below it. Keep the complete reading when this is just a
    // substring with no new horizontal extent. Always retain new evidence.
    if (
      a.kind === 'business_name' &&
      b.kind === a.kind &&
      a.text &&
      b.text &&
      rect[0] >= 0 &&
      rect[2] <= 1 &&
      rect[3] - rect[1] <= 0.85 &&
      common >= 0.85 * area(rect) &&
      wordFragment(a.text, b.text)
    )
      return a
    const l = Math.min(0, rect[0]),
      top = Math.min(0, rect[1]),
      right = Math.max(1, rect[2]),
      bottom = Math.max(1, rect[3])
    const quad = [
      [l, top],
      [right, top],
      [right, bottom],
      [l, bottom],
    ].map(([x, y]): Point => [clamp(p[0] + x * u + y * s), clamp(p[1] + x * v + y * t)])
    return { ...a, quad, box: bounds(quad) }
  }
  const [l, t, r, d] = a.box,
    v = b.box
  if (intersect(a.box, v) <= 0.78 * Math.min(area(a.box), area(v))) return null
  if (intersect(a.box, v) >= 0.97 * area(v)) return a
  return {
    ...a,
    quad: undefined,
    box: [Math.min(l, v[0]), Math.min(t, v[1]), Math.max(r, v[2]), Math.max(d, v[3])],
  }
}

export function unique(items: Hit[]) {
  const out: Hit[] = []
  const rank = (hit: Hit) => (hit.kind === 'boarding_pass' || hit.kind === 'qr_code' ? 2 : Number(hard(hit.kind)))
  for (const item of items
    .filter((r) => validBox(r.box))
    .sort((a, b) => rank(b) - rank(a) || area(b.box) - area(a.box))) {
    const duplicate = out.some((r, i) => {
      const combined = overlap(r, item)
      if (!combined) return false
      if (rank(r) < 2) out[i] = combined
      return true
    })
    if (!duplicate) out.push({ ...item })
  }
  // OCR often splits "Ln" or "St" off from the larger line on its left.
  for (const suffixHit of out.filter((h) => h.kind === 'street_sign' && h.text && h.text.length <= 9)) {
    const [x, y, right, b] = suffixHit.box
    for (const preceding of out) {
      if (preceding.kind !== 'business_name') continue
      const [l, t, r, bottom] = preceding.box
      const inline =
        r <= x + 0.01 &&
        x - r <= Math.min(0.1, (bottom - t) * 1.3) &&
        Math.min(b, bottom) - Math.max(y, t) > 0.6 * Math.min(b - y, bottom - t)
      const stacked =
        t < y &&
        bottom < b &&
        y - bottom < (b - y) * 0.7 &&
        Math.abs(l + r - x - right) < (right - x) * 0.55 &&
        Math.min(r, right) - Math.max(l, x) > 0.65 * Math.min(r - l, right - x)
      if (inline || stacked) preceding.kind = 'street_sign'
    }
  }
  return out
}

// Largest uncluttered rectangle that keeps the centre. Its edges must be
// image edges or just beyond a clue. Never silently crop a face at centre.
export function suggestCrop(boxes: Box[]): Box | null {
  if (!boxes.length || boxes.length > 32 || !boxes.every(validBox)) return null
  const avoid = boxes.map((b) => expand(b, 0.015))
  const left = [0, ...avoid.map((b) => b[2]).filter((x) => x < 0.5)]
  const right = [1, ...avoid.map((b) => b[0]).filter((x) => x > 0.5)]
  let best: Box | null = null
  for (const l of left)
    for (const r of right) {
      let t = 0,
        b = 1
      for (const [x, y, z, w] of avoid) {
        if (z <= l || x >= r) continue
        if (w <= 0.5) t = Math.max(t, w)
        else if (y >= 0.5) b = Math.min(b, y)
        else {
          b = 0
          break
        }
      }
      const candidate: Box = [l, t, r, b]
      if (area(candidate) >= 0.55 && (!best || area(candidate) > area(best))) best = candidate
    }
  return best
}

function validPosition(p: Position) {
  return (
    Number.isFinite(p.latitude) &&
    Math.abs(p.latitude) <= 90 &&
    Number.isFinite(p.longitude) &&
    Math.abs(p.longitude) <= 180
  )
}

export function permittedPosition(
  live: Live,
  photo: Position | null,
  camera: boolean,
  now = Date.now(),
): Position | null {
  if (
    !validPosition(live) ||
    !Number.isFinite(live.accuracy) ||
    live.accuracy < 0 ||
    live.accuracy > 100 ||
    !Number.isFinite(live.timestamp) ||
    Math.abs(now - live.timestamp) > 30_000
  )
    return null
  const rad = Math.PI / 180
  if (!camera || photo) {
    if (!photo || !validPosition(photo)) return null
    const a =
      Math.sin(((photo.latitude - live.latitude) * rad) / 2) ** 2 +
      Math.cos(photo.latitude * rad) *
        Math.cos(live.latitude * rad) *
        Math.sin(((photo.longitude - live.longitude) * rad) / 2) ** 2
    if (2 * 6371008.8 * Math.asin(Math.sqrt(clamp(a))) > 100) return null
  }
  const step = 100 / 6371008.8 / rad
  const latitude = clamp(Math.round(live.latitude / step) * step, -90, 90)
  const lonStep = step / Math.max(1e-6, Math.cos(latitude * rad))
  return { latitude, longitude: clamp(Math.round(live.longitude / lonStep) * lonStep, -180, 180) }
}
