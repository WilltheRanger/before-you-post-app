import { inView } from './outcome.ts'
import type { Clue, Rect } from './samples'

/* How much two boxes are one and the same: 1 when they are, 0 when they don't touch. */
function same(a: Rect, b: Rect) {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)
  const h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y)
  return w > 0 && h > 0 ? (w * h) / (a.w * a.h + b.w * b.h - w * h) : 0
}

/* Whether the middle of one box lies in the other. */
function over(a: Rect, b: Rect) {
  const [x, y] = [a.x + a.w / 2, a.y + a.h / 2]
  return x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h
}

/* The hills, trees and houses that Normal leaves in are one thing to the person: the view. Its largest part stands
   for it, so the same words don't come three times. */
function oneView(clues: Clue[]) {
  const parts = clues.filter((c) => c.rect && inView(c))
  if (parts.length < 2) return clues
  const main = parts.reduce((a, b) => (b.rect!.w * b.rect!.h > a.rect!.w * a.rect!.h ? b : a))
  const type = parts.every((c) => c.type === main.type) ? main.type : 'View'
  const view = { ...main, type, n: Math.min(...parts.map((c) => c.n)) }
  return [...clues.filter((c) => !parts.includes(c)), view].sort((a, b) => a.n - b.n)
}

/* Numbered from 1 without gaps: a list that goes from 1 to 3 looks like something is missing. */
const close = (clues: Clue[]) => clues.map((c) => ({ ...c, n: 1 + clues.filter((o) => o.n < c.n).length }))

/*
  The clues as the screens list them: those `found` so far, or the answer's. The server gives its answer in an order
  of its own, each clue with a box around what was edited. They keep the number and the box they had while the photo
  was being fixed, so the list reads the same from the first look to the last, and a close-up shows the same thing.
*/
export function listed(clues: Clue[], found: Clue[] = []): Clue[] {
  const now = oneView(clues)
  const left = [...oneView(found)]
  const seen = new Map<Clue, Clue>()
  // By kind first: a sign can stand in front of a hill that is in the list too. What is left may have been given
  // another name since, and is known by its box.
  const alike = [
    (c: Clue, f: Clue) => (inView(c) && inView(f)) || (c.type === f.type && (over(c.rect!, f.rect!) || over(f.rect!, c.rect!))),
    (c: Clue, f: Clue) => same(c.rect!, f.rect!) > 0.3,
  ]
  for (const is of alike)
    for (const c of now) {
      if (!c.rect || seen.has(c)) continue
      const [f] = left.filter((o) => o.rect && is(c, o)).sort((a, b) => same(b.rect!, c.rect!) - same(a.rect!, c.rect!))
      if (!f) continue
      seen.set(c, f)
      left.splice(left.indexOf(f), 1)
    }
  let last = found.length
  return close(
    now.map((c) => {
      const f = seen.get(c)
      if (!f) return { ...c, n: ++last }
      // one edit can cover several clues: then its own box shows them all
      return { ...c, n: f.n, rect: left.some((o) => o.rect && over(o.rect, c.rect!)) ? c.rect : f.rect }
    }),
  )
}
