/*
  The main test (docs/thursday.md): photos that a strong AI could place, and how many of them it still places
  as they are, blurred and fixed by us. The landing page shows it once the counts are here and leaves the
  section out until then. Copy them from the report as they are, misses and all.
*/
export type Group = {
  name: string
  photos: number // how many went on to round two
  original: number // of those, how many the AI still placed
  blurred: number
  fixed: number
  passed: number // how many of the fixed ones our own check passed
  passedButPlaced: number // our worst mistake, so it is never left out
}

export const RESULTS: { on: string; groups: Group[] } | null = null

/* The three rows of a group: how many of its photos the AI placed. */
export function rowsOf(g: Group): { name: string; placed: number }[] {
  return [
    { name: 'As it was', placed: g.original },
    { name: 'Blurred', placed: g.blurred },
    { name: 'Fixed', placed: g.fixed },
  ]
}

/* What is wrong with a group's counts, so that a slip while copying them can't reach the page. */
export function slips(g: Group): string[] {
  const whole = Object.entries(g).filter(([, v]) => typeof v === 'number') as [string, number][]
  const wrong = whole.filter(([, v]) => !Number.isInteger(v) || v < 0 || v > g.photos).map(([k]) => k)
  if (g.photos < 1) wrong.push('photos')
  if (g.passedButPlaced > Math.min(g.passed, g.fixed)) wrong.push('passedButPlaced')
  return wrong
}
