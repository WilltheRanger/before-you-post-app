/*
  The rules of "You be the AI" (components/site/you-be-the-ai.tsx), for its two photos: what each clue
  tells, how close the clues found so far bring you, and what a tap lands on. Places are in percent of
  the photo.

  The clues work together as they do for a real search. A house number says nothing until there is a
  street to go with it. A booking opens with a name and its code, and the barcode holds both.
*/
/** r: turned by so many degrees, round its middle, for print on a page that lies at an angle. */
export type Box = { x: number; y: number; w: number; h: number; r?: number }
export type GameClue = {
  id: string
  box: Box
  /** What the fix changed there, where that is more than the clue itself. */
  patch?: Box
  /** What a screen reader calls the place to look, which doesn't say what is there. */
  spot: string
  /** How much of the photo's width its close-up shows. */
  near: number
  from: string
  to: string
  /** What it tells, with the ones found before it; read out, never shown. */
  tells: (has: (id: string) => boolean) => string
  /** What the same spot tells once the photo is fixed. */
  after: string
}
export type Level = {
  id: 'porch' | 'pass'
  goal: string
  hint: string
  /** How close you are, by level. The last one wins. */
  close: string[]
  /** The same after the fix, so that the end doesn't look like the start. */
  back: string
  retry: string
  won: string
  /** Our server's own recorded answer found these clues and made this fix. The other photo is a prepared example,
   *  and says so: the server blanks a real pass's codes, it doesn't write new ones. */
  recorded: boolean
  /** The swap, once it is found: which clues change together, in what order, and what is said. Each one takes you a
   *  step further away again. */
  swaps: { ids: string[]; says: string }[]
  /** In the order "Show me one" gives them. */
  clues: GameClue[]
  level: (has: (id: string) => boolean) => number
  /** What stands where there is no clue. The first box that holds the point answers. */
  rest: [Box, string][]
  nothing: string
}

export const LEVELS: Level[] = [
  {
    id: 'porch',
    goal: 'Find where this photo was taken.',
    hint: 'Tap the things that give it away.',
    close: ['Far off', 'Right town', 'Right street', 'Right door'],
    back: 'Far off again',
    retry: 'Try to find the house now.',
    won: 'You found it: 2817 Wrenfield Ln.',
    recorded: true,
    swaps: [
      { ids: ['number'], says: '2817 is now 5746.' },
      { ids: ['street', 'corner'], says: 'Wrenfield Ln is now River St.' },
      { ids: ['skyline'], says: 'The towers are now trees.' },
    ],
    clues: [
      {
        id: 'skyline',
        box: { x: 26, y: 44.8, w: 16.6, h: 6.9 },
        patch: { x: 24.2, y: 44.6, w: 19.4, h: 9.4 },
        spot: 'Look at the horizon',
        near: 19,
        from: 'Skyline',
        to: 'Trees',
        tells: (has) => (has('street') ? 'The towers show which city, so you know which Wrenfield Ln.' : 'The towers show which city this is.'),
        after: 'The towers are gone. There’s no city to spot.',
      },
      {
        id: 'street',
        box: { x: 2.5, y: 20.4, w: 35.6, h: 7.4 },
        spot: 'Look at the top of the pole',
        near: 38,
        from: 'Wrenfield Ln',
        to: 'River St',
        tells: (has) =>
          has('number') ? 'With the number, that’s the front door.' : has('skyline') ? 'You know the city. Now you know the street.' : 'Not many towns have a street with this name.',
        after: 'Lots of towns have a River St. It’s no help.',
      },
      {
        id: 'corner',
        box: { x: 14.6, y: 26, w: 9.2, h: 10.4 },
        spot: 'Look lower on the pole',
        near: 17,
        from: 'Oak St',
        to: 'Grant Ln',
        tells: (has) =>
          has('street') ? 'Two street names meet at one corner.' : has('skyline') ? 'You know the city. This is one of its streets.' : 'Lots of towns have an Oak St. You need another clue.',
        after: 'A stand-in. It isn’t the real cross street.',
      },
      {
        id: 'number',
        box: { x: 71, y: 48.1, w: 8, h: 3 },
        spot: 'Look beside the door',
        near: 13,
        from: '2817',
        to: '5746',
        tells: (has) => (has('street') ? 'With the street, that’s the front door.' : 'A number needs a street. Find its name.'),
        after: 'A stand-in. It isn’t this house’s number.',
      },
    ],
    level: (has) => {
      if (has('number') && has('street')) return 3
      if ((has('street') && (has('corner') || has('skyline'))) || (has('corner') && has('skyline'))) return 2
      return has('street') || has('skyline') ? 1 : 0
    },
    rest: [
      [{ x: 72.5, y: 42, w: 5, h: 5 }, 'A porch light. Every street has one.'],
      [{ x: 55, y: 42, w: 16, h: 21 }, 'A front door. It could be anywhere.'],
      [{ x: 86, y: 42, w: 14, h: 16 }, 'A lit window. There’s nothing to read in it.'],
      [{ x: 53, y: 56, w: 28, h: 13 }, 'Flower pots. Plenty of porches have those.'],
      [{ x: 64, y: 0, w: 36, h: 38 }, 'Leaves. Lots of towns have these trees.'],
      [{ x: 0, y: 7, w: 27, h: 53 }, 'Leaves. Lots of towns have these trees.'],
      [{ x: 0, y: 0, w: 64, h: 18 }, 'Just sky.'],
      [{ x: 27, y: 18, w: 14, h: 26 }, 'Just sky.'],
      [{ x: 0, y: 60, w: 30, h: 40 }, 'A quiet street, but which one?'],
      [{ x: 34, y: 18, w: 66, h: 64 }, 'A house like many others.'],
    ],
    nothing: 'Nothing here says where this is.',
  },
  {
    id: 'pass',
    goal: 'Get into this stranger’s flight booking.',
    hint: 'Tap the things that let you in.',
    close: ['No way in', 'Right route', 'Right flight', 'You’re in'],
    back: 'Locked out',
    retry: 'Try to get in now.',
    won: 'You’re in Sam Rivera’s booking.',
    recorded: false,
    swaps: [
      { ids: ['barcode', 'code'], says: 'A new barcode and code.' },
      { ids: ['name', 'flight'], says: 'A new name and flight.' },
      { ids: ['route'], says: 'A new route.' },
    ],
    clues: [
      {
        id: 'route',
        box: { x: 32.8, y: 48.7, w: 22.4, h: 5.3, r: 16.5 },
        spot: 'Look below the top line',
        near: 26,
        from: 'Route',
        to: 'New route',
        tells: (has) => (has('flight') ? 'It fits the flight you have.' : 'Seattle to Anchorage. Now you know the trip.'),
        after: 'A stand-in. It’s another route.',
      },
      {
        id: 'flight',
        box: { x: 25.9, y: 54.3, w: 29.1, h: 2.9, r: 13.5 },
        spot: 'Look in the middle of the page',
        near: 32,
        from: 'Flight, date',
        to: 'New flight',
        tells: () => 'A flight number and a date are one plane on one day.',
        after: 'A stand-in. It’s a made-up flight.',
      },
      {
        id: 'name',
        box: { x: 34, y: 44, w: 15.7, h: 2.7, r: 16.5 },
        spot: 'Look at the top line',
        near: 20,
        from: 'Name',
        to: 'New name',
        tells: (has) => (has('code') ? 'With the code, that opens the booking.' : 'A name needs the booking code.'),
        after: 'A stand-in. Nobody on this flight has it.',
      },
      {
        id: 'code',
        box: { x: 32.7, y: 63.4, w: 11.1, h: 3, r: 17.5 },
        spot: 'Look above the stripes',
        near: 16,
        from: 'Booking code',
        to: 'New code',
        tells: (has) => (has('name') ? 'With the name, that opens the booking.' : 'A booking code needs the last name.'),
        after: 'A stand-in. It opens nothing.',
      },
      {
        id: 'barcode',
        box: { x: 11.5, y: 65, w: 31.8, h: 10.2, r: 25.2 },
        spot: 'Look at the bottom of the page',
        near: 36,
        from: 'Barcode',
        to: 'New barcode',
        tells: () => 'The barcode holds the name and the code, and that opens the booking.',
        after: 'Drawn again with made-up data.',
      },
    ],
    level: (has) => {
      if (has('barcode') || (has('name') && has('code'))) return 3
      return has('flight') ? 2 : has('route') ? 1 : 0
    },
    rest: [
      [{ x: 50, y: 20, w: 50, h: 33 }, 'A coffee. You can’t tell much from that.'],
      [{ x: 0, y: 0, w: 57, h: 28 }, 'People, out of focus.'],
      [{ x: 38, y: 37, w: 30, h: 10 }, 'The airline. Thousands of people fly with it.'],
    ],
    nothing: 'Nothing here helps.',
  },
]

const holds = (found: string[]) => (id: string) => found.includes(id)
export const level = (l: Level, found: string[]) => l.level(holds(found))
export const won = (l: Level, found: string[]) => level(l, found) === l.close.length - 1
export const tells = (c: GameClue, before: string[]) => c.tells(holds(before))

/** How close the clues that aren't swapped yet still bring you. */
export const left = (l: Level, swapped: string[]) => level(l, l.clues.map((c) => c.id).filter((id) => !swapped.includes(id)))

/** The four corners of a box in the photo, in percent, `share` of the way across: 0 is only its left edge. */
export function corners({ x, y, w, h, r = 0 }: Box, share: number, tall: number) {
  const [cx, cy, a] = [x + w / 2, y + h / 2, (r * Math.PI) / 180]
  const [near, far] = [-w / 2, -w / 2 + w * share]
  const half = (h / 2) * tall
  return ([[near, -half], [far, -half], [far, half], [near, half]] as const).map(([dx, dy]) => [
    cx + dx * Math.cos(a) - dy * Math.sin(a),
    cy + (dx * Math.sin(a) + dy * Math.cos(a)) / tall,
  ])
}

/** The score, once it is over. */
export function score(l: Level, found: string[]) {
  const all = l.clues.length
  if (found.length === 1) return `One ${l.clues.find((c) => c.id === found[0])!.from.toLowerCase()} was enough.`
  if (!l.recorded) return found.length === all ? `You used all ${all} clues.` : `It took ${found.length} of the ${all} clues.`
  return found.length === all ? `You used all ${all} clues. The AI finds them too.` : `It took ${found.length} clues. The AI found all ${all}.`
}

/** How far a point is from a box, across and down, as a share of the photo's width. */
function away({ x, y, w, h, r = 0 }: Box, px: number, py: number, tall: number) {
  if (r) {
    // turn the point back round the box's middle, in units that are the same across and down
    const [cx, cy, a] = [x + w / 2, y + h / 2, (-r * Math.PI) / 180]
    const [dx, dy] = [px - cx, (py - cy) * tall]
    px = cx + dx * Math.cos(a) - dy * Math.sin(a)
    py = cy + (dx * Math.sin(a) + dy * Math.cos(a)) / tall
  }
  return Math.hypot(Math.max(x - px, 0, px - x - w), Math.max(y - py, 0, py - y - h) * tall)
}

/**
 * The clue at a point, or the nearest one within `reach` (percent of the photo's width: a fingertip is
 * wider than a house number). Where two overlap, the smaller one is meant. `tall`: height over width.
 */
export function clueAt(l: Level, px: number, py: number, reach: number, tall: number): GameClue | undefined {
  return l.clues
    .map((c) => ({ c, d: away(c.box, px, py, tall) }))
    .filter(({ d }) => d <= reach)
    .sort((a, b) => a.d - b.d || a.c.box.w * a.c.box.h - b.c.box.w * b.c.box.h)[0]?.c
}

/** How near a point is to any clue: 1 on it, 0 from a good way off. */
export function warmth(l: Level, px: number, py: number, tall: number) {
  const d = Math.min(...l.clues.map((c) => away(c.box, px, py, tall)))
  return Math.max(0, Math.min(1, 1.2 - d / 14))
}

export function nothingAt(l: Level, px: number, py: number) {
  return l.rest.find(([b]) => px >= b.x && px <= b.x + b.w && py >= b.y && py <= b.y + b.h)?.[1] ?? l.nothing
}
