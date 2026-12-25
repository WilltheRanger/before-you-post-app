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
const SLIP = 8

/**
 * Whether a finger that moved wants the light or the page. Sideways it is the light, wherever it came
 * down, except in a page that is zoomed in, which moves sideways too. Up and down it is the page, unless
 * the finger took hold of the light itself.
 */
export function wantsLight(dx: number, dy: number, ms: number, onLight: boolean, zoomed = false) {
  return (!zoomed && Math.abs(dx) > Math.max(SLIP, Math.abs(dy))) || (onLight && ms > FLICK && Math.hypot(dx, dy) < PAST * ms)
}

/** Two fingers that come down this soon after one another, in ms, are there to zoom the page. */
const TOGETHER = 300
/** One that only holds the phone rolls no further than this, in CSS pixels, while another begins to move. */
const ROLL = 3

type Pointer = Pick<PointerEvent, 'type' | 'pointerType' | 'pointerId' | 'isPrimary' | 'clientX' | 'clientY' | 'timeStamp'>
type Finger = Spot & {
  at: number // when it was there
  on: boolean // on the light itself
  far: boolean // it has gone further than a tap that rolls, or can't be a tap for another reason
  last: Spot
  kind: string
  came: number
  idle: boolean // it came down on the words
  zooms: boolean
  again?: boolean // another one has come or gone since
}

/**
 * The fingers on the street, and the one that has the light. One that has just come down may be about to scroll the
 * page: the light goes to the first that shows that it wants it, and stays with that one until it is lifted. Then
 * another can take it, also one that was down already, like the other thumb. One that only holds the phone is not in
 * the way, nor a hand that rests on the screen beside a pen.
 */
export function grip(onLight: (at: Spot) => boolean) {
  const down = new Map<number, Finger>()
  let has: Finger | undefined
  let beside = -Infinity // when one last came down beside the street
  const gone = (id: number) => {
    if (has === down.get(id)) has = undefined
    down.delete(id)
  }
  // when another one comes or goes, they start again from where they are, and won't have tapped
  const anew = (at: number) => down.forEach((f) => Object.assign(f, f.last, { at, on: onLight(f.last), far: true, zooms: false, again: true }))
  const way = (f: Finger) => [f.last.x - f.x, f.last.y - f.y] as const
  const rolls = (f: Finger) => Math.hypot(...way(f)) <= ROLL
  const moves = (f: Finger, at: Spot, now: number, zoomed: boolean) => {
    f.last = at
    f.far ||= Math.hypot(...way(f)) > SLIP
    if (has) return
    // two that move are there to zoom too, however late the second one came
    if (!rolls(f)) down.forEach((o) => o !== f && o.kind === f.kind && !rolls(o) && (o.zooms = f.zooms = true))
    if (!f.idle && !f.zooms && wantsLight(...way(f), now - f.at, f.on, zoomed)) has = f
  }
  return {
    /** What the light does about a finger, or a pen: it comes to a tap, or follows. */
    hear(e: Pointer, { idle = false, far = false, zoomed = false } = {}): 'comes' | 'follows' | undefined {
      const { type, pointerType: kind, pointerId: id, timeStamp: now } = e
      const at = { x: e.clientX, y: e.clientY }
      if (type === 'pointerdown') {
        // the first one on the screen: any other has gone without a word
        if (e.isPrimary) down.forEach((o, other) => o.kind === kind && gone(other))
        anew(now)
        const f = { ...at, at: now, on: onLight(at), far, last: at, kind, came: now, idle, zooms: !e.isPrimary && now - beside <= TOGETHER }
        down.forEach((o) => {
          if (o.kind !== kind || now - o.came > TOGETHER) return
          f.zooms = o.zooms = true
          has = undefined
        })
        down.set(id, f)
        return
      }
      const f = down.get(id)
      if (!f) return
      if (type === 'pointermove') {
        moves(f, at, now, zoomed)
        return has === f && f.far ? 'follows' : undefined
      }
      const tapped = type === 'pointerup' && !f.far && !f.idle && !f.zooms && (!has || has === f)
      gone(id)
      anew(now)
      return tapped ? 'comes' : undefined
    },
    /** One came down beside the street. It zooms the page with one that came to the street at the same time. */
    besides(now: number) {
      beside = now
      down.forEach((f) => (f.zooms ||= f.kind === 'touch' && now - f.came <= TOGETHER))
      if (has?.zooms) has = undefined
    },
    /**
     * Whether the page has to stay under these touches. They don't say which pointer they are, but one alone is the only
     * finger. Beside another the browser takes its first pixel for a zoom, and after another for a scroll, and then says
     * nothing of a new one. So as long as it goes sideways the page waits, and as long as it only rolls, like a thumb
     * that holds the phone, but not for that when one is beside the street, which wants the page.
     */
    holds({ touches, timeStamp }: TouchEvent, zoomed: boolean) {
      const all = [...down.values()]
      if (all.length === 1 && touches.length === 1) moves(all[0], { x: touches[0].clientX, y: touches[0].clientY }, timeStamp, zoomed)
      if (has || !all.length || (touches.length === 1 && !all[0].again) || zoomed) return !!has
      return all.every((f) => !f.zooms && ((touches.length <= all.length && rolls(f)) || Math.abs(way(f)[0]) >= Math.abs(way(f)[1])))
    },
    has: () => !!has,
    lies: () => [...down.values()].some((f) => f.on),
    drop: () => [...down.keys()].forEach(gone),
  }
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
