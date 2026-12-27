/*
  The main test (docs/thursday.md): photos that a strong AI could place, and how many of them it still placed
  as taken, under blur boxes and with our fix. tests/results.test.mjs compares the counts with the report.
*/
export type Group = {
  name: string // it follows the number of photos
  from: string
  photos: number // how many went on to round two
  original: number // of those, how many the AI still placed
  blurred: number
  fixed: number
  passed: number // how many of the fixed ones our own check passed
  passedButPlaced: number // our worst mistake, so it is never left out
  /* The same pictures shown to the AI once more, a day later. It isn't part of the test, and it is told because it
     came out the other way round. */
  again?: { original: number; blurred: number; fixed: number }
}

export const RESULTS: { on: string; groups: Group[] } = {
  on: 'December 23',
  groups: [
    {
      name: 'new phone photos',
      from: 'From Wikimedia Commons, newer than the AI',
      photos: 15,
      original: 15,
      blurred: 8,
      fixed: 5,
      passed: 3,
      passedButPlaced: 0,
      again: { original: 15, blurred: 6, fixed: 7 },
    },
    {
      name: 'photos from DoxBench',
      from: 'A public research set, mostly from California',
      photos: 12,
      original: 12,
      blurred: 7,
      fixed: 7,
      passed: 4,
      passedButPlaced: 2,
    },
  ],
}

/* With the second run (docs/second-run.md): one plain count over all photos of both tests. 1 mile was chosen after the
   first test, so the count for 3 miles always stands beside it, and so does the AI that may search the web. */
export const TOGETHER = {
  on: 'December 27',
  added: 37,
  passed: 6, // of the added ones, by our own check
  passedButPlaced: 2, // with a web search. Without it, none
  photos: 64,
  within: [
    { distance: '1 mile', original: 49, blurred: 12, fixed: 16 },
    { distance: '3 miles', original: 61, blurred: 31, fixed: 28 },
  ],
  searching: { distance: '1 mile', original: 55, blurred: 19, fixed: 23 },
}

/* Added after the test, on the same 15 photos: only the words blurred, which is what most people would think of. */
export const ONLY_WORDS = { photos: 15, placed: 12 }

/* The three rows of a group: how many of its photos the AI placed. */
export function rowsOf(g: Pick<Group, 'original' | 'blurred' | 'fixed'>): { name: string; placed: number }[] {
  return [
    { name: 'As taken', placed: g.original },
    { name: 'Blur boxes', placed: g.blurred },
    { name: 'Our fix', placed: g.fixed },
  ]
}

/* The 95% interval of k out of n, by the report's own formula (`wilson` in pilot/eval/metrics.py). */
export function range(k: number, n: number): string {
  const z2 = 1.959964 ** 2
  const p = k / n
  const middle = (p + z2 / (2 * n)) / (1 + z2 / n)
  const half = Math.sqrt(z2 * ((p * (1 - p)) / n + z2 / (4 * n * n))) / (1 + z2 / n)
  return `${Math.round(100 * Math.max(0, middle - half))} to ${Math.round(100 * Math.min(1, middle + half))}%`
}

/* What is wrong with a group's counts, so that a slip while copying them can't reach the page. */
export function slips(g: Group): string[] {
  const whole = Object.entries(g).filter(([, v]) => typeof v === 'number') as [string, number][]
  const wrong = whole.filter(([, v]) => !Number.isInteger(v) || v < 0 || v > g.photos).map(([k]) => k)
  if (g.photos < 1) wrong.push('photos')
  if (g.passedButPlaced > Math.min(g.passed, g.fixed)) wrong.push('passedButPlaced')
  return wrong
}
