/** A stretch of the photo, in px from its left edge. */
export type Span = [from: number, to: number]

const GAP = 4 // px between the divider and a label
const GIVE = 6 // of the 12 px beside a label's words, what two labels that meet can each lose

/*
  Where the divider of a before and after comes to rest, in percent of a photo that is `width` px wide: as near to
  `at` as it cuts through nothing. The labels in the two lower corners weigh most, and are given by their widths.
  Where they nearly meet it stands halfway between them. Where one would lose its words only the fixed copy's shows,
  and the original's makes way while the divider is left of `hides`. Then some of both copies has to show. The other
  groups give way one by one, the last one first, when a small photo has no place that is clear of all of them.
*/
export function rest(at: number, width: number, [left, right]: [left: number, right: number], ...groups: Span[][]) {
  const half = (width - left - right) / 2 // of the room between the labels, less than nothing where they overlap
  const alone = left > 0 && half < -GIVE
  const gap = alone ? GAP : Math.min(GAP, half - width / 200) // half a percent less, so a whole one always fits
  const hides = alone ? ((left + GAP) / width) * 100 : 0
  const all: Span[][] = [
    [[-Infinity, alone ? 0 : left + gap], [width - right - gap, Infinity]],
    [[-Infinity, 0.24 * width], [0.76 * width, Infinity]],
    ...groups,
  ]
  for (let n = all.length; n > 0; n--) {
    const taken = all.slice(0, n).flat()
    const free = (p: number) => taken.every(([from, to]) => (p / 100) * width <= from || (p / 100) * width >= to)
    for (let off = 0; off < 100; off++) for (const p of [at + off, at - off]) if (free(p)) return { at: p, hides }
  }
  return { at, hides }
}
