import type { Clue, Rect } from './samples'

type Spot = NonNullable<Rect['b']>
type Area = [x0: number, y0: number, x1: number, y1: number] // px

// As drawn (photo-slot.tsx) on a small phone. On anything larger a badge takes up less of the photo.
const BADGE = 20
const GAP = 4
const WIDTH = 300
// Corners first: there a large box has room for its number. The others lie beside the box and cover none of it.
const SPOTS: Spot[] = ['tl', 'tr', 'bl', 'br', 'above', 'out', 'below', 'before']
const LITTLE = 0.02 // of a clue: covering no more than this is no harm

const size = ([x0, y0, x1, y1]: Area) => Math.max(0, x1 - x0) * Math.max(0, y1 - y0)
const shared = (a: Area, b: Area) =>
  size([Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])])

function badge([x0, y0, x1, y1]: Area, at: Spot, height: number): Area {
  const hang = BADGE / 2.5
  const from = (x: number, y: number): Area => [x, y, x + BADGE, y + BADGE]
  // wherever it hangs over, or runs along the box, it stops at the photo's edge
  const left = Math.max(2, x0 - hang)
  const top = Math.max(2, y0 - hang)
  const right = Math.min(WIDTH - 2, x1 + hang) - BADGE
  const bottom = Math.min(height - 2, y1 + hang) - BADGE
  const middle = Math.max(2, Math.min(height - 2 - BADGE, (y0 + y1 - BADGE) / 2))
  const along = Math.min(x0, WIDTH - 2 - BADGE)
  if (at === 'tl') return from(left, top)
  if (at === 'tr') return from(right, top)
  if (at === 'bl') return from(left, bottom)
  if (at === 'br') return from(right, bottom)
  if (at === 'above') return from(along, y0 - GAP - BADGE)
  if (at === 'below') return from(along, y1 + GAP)
  return from(at === 'before' ? x0 - GAP - BADGE : x1 + GAP, middle)
}

/* A photo's width by its height, from its CSS aspect-ratio. */
export const ratio = (aspect: string) => {
  const [w, h] = aspect.split('/').map((v) => parseFloat(v))
  return w / h
}

/*
  Says where each clue's number goes, so that it hides neither its own clue nor another: on a corner of a large box,
  and beside a small one, such as a plate, which it would cover whole. A place that was picked by hand stays.
  `ratio`: the photo's width by its height.
*/
export function besideClues<T extends Clue>(clues: T[], ratio: number): T[] {
  const height = WIDTH / ratio
  const area = (r: Rect): Area => [r.x, r.y, r.x + r.w, r.y + r.h].map((v, i) => (v / 100) * (i % 2 ? height : WIDTH)) as Area
  const boxes = clues.flatMap((c) => (c.rect ? [area(c.rect)] : []))
  const taken: Area[] = []
  return clues.map((c) => {
    if (!c.rect || c.rect.b) return c
    const box = area(c.rect)
    const harm = (at: Spot) => {
      const b = badge(box, at, height)
      const hidden = boxes.map((o) => shared(b, o) / size(o)).filter((part) => part > LITTLE)
      const outside = 1 - shared(b, [0, 0, WIDTH, height]) / size(b)
      const onOthers = taken.reduce((sum, o) => sum + shared(b, o) / size(b), 0)
      return hidden.reduce((sum, part) => sum + part, 0) + 10 * outside + 2 * onOthers
    }
    const best = SPOTS.reduce((a, b) => (harm(b) < harm(a) - 1e-6 ? b : a))
    taken.push(badge(box, best, height))
    return { ...c, rect: { ...c.rect, b: best } }
  })
}
