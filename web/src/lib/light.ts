/*
  How the light of "You be the AI" moves (you-be-the-ai.tsx), away from the page so it can be tested.

  The light is where it was sent plus a gap, what is left of the way there. In a hand, the place it is sent
  to goes with the hand, so the light keeps up from the first move on and only the gap it was picked up
  with still closes.
*/
export type Spot = { x: number; y: number }

/** In ms, how long the gap takes to close to about a third: in a hand, and by itself. */
const HELD = 55
const LED = 295

export function closing({ x, y }: Spot, ms: number, held: boolean): Spot {
  const k = Math.exp(-Math.max(0, ms) / (held ? HELD : LED))
  return { x: x * k, y: y * k }
}

/** Up or down sooner than this after it came down, in ms, a finger is on its way past; or faster than this, in px a ms. */
const FLICK = 90
const PAST = 0.4
/** A finger that is put down rolls a little. Moved less than this, in CSS pixels, it has only tapped. */
export const SLIP = 8

/**
 * Whether a finger that moved wants the light or the page. Sideways it is the light, wherever it came
 * down, except in a page that is zoomed in, which moves sideways too. Up and down it is the page, unless
 * the finger took hold of the light itself.
 */
export function wantsLight(dx: number, dy: number, ms: number, onLight: boolean, zoomed = false) {
  return (!zoomed && Math.abs(dx) > Math.max(SLIP, Math.abs(dy))) || (onLight && ms > FLICK && Math.hypot(dx, dy) < PAST * ms)
}

/** How far down the middle of a light of radius r can be at x before it touches one of the boxes. */
export function lowest(x: number, r: number, boxes: readonly { left: number; right: number; top: number }[]) {
  let y = Infinity
  for (const { left, right, top } of boxes) {
    const beside = Math.max(left - x, 0, x - right)
    if (beside < r) y = Math.min(y, top - Math.sqrt(r * r - beside * beside))
  }
  return y
}

/**
 * One step of the way round the words, from `was` to `now`. most: how far down it can be there. Where that is
 * far above it, beside the words, it goes up first, by `step`.
 */
export function round(was: Spot, now: Spot, most: number, step: number): Spot {
  if (now.y <= most) return now
  return most < was.y - step ? { x: was.x, y: Math.min(now.y, was.y - step) } : { x: now.x, y: most }
}

/** How much of the `way` to its next place the light goes at once in a hand that has moved: as far as the hand went that way. */
export const along = (way: number, hand: number) => (way * hand > 0 ? Math.sign(way) * Math.min(Math.abs(way), Math.abs(hand)) : 0)

/** The clue nearest to a place in the photo, and how far away its box is. */
export function nearest<C extends { box: readonly number[] }>({ x, y }: Spot, clues: readonly C[]) {
  let clue = clues[0]
  let away = Infinity
  for (const c of clues) {
    const [x0, y0, x1, y1] = c.box
    const d = Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1))
    if (d < away) [clue, away] = [c, d]
  }
  return { clue, away }
}
