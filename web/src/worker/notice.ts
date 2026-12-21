import { intersect, type Box, type Hit, type Point } from './regions.ts'

export const noticeText = 'location withheld'
export const noticeSize = (w: number, h: number) =>
  Math.min(w * 0.036, h * 0.039, Math.max(10, Math.round(Math.min(w, h) * 0.019)))

// The notice is drawn after all repairs. If the only new reading is a
// possible fragment of it, spend the existing retry moving the notice.
// Never patch the underlying picture on the strength of our own letters.
export function alternateNotice(
  w: number,
  h: number,
  remaining: Hit[],
  known: Pick<Hit, 'box'>[],
): Point | undefined {
  if (remaining.length !== 1) return
  const {
    kind,
    text,
    box: [l, t, r, b],
  } = remaining[0]
  if (kind !== 'business_name' || !text || !/^[\p{L}\s]+$/u.test(text)) return
  const word = text.toLowerCase().replace(/\s/g, '')
  const phrase = noticeText.replace(' ', '')
  if (word.length < 4 || word.length > phrase.length + 2) return
  if (!Array.from({ length: word.length - 2 }, (_, i) => phrase.includes(word.slice(i, i + 3))).some(Boolean))
    return
  const s = noticeSize(w, h)
  if (
    l * w < w - 10 * s ||
    t * h < h - 2.25 * s ||
    r * w > w - 0.2 * s ||
    b * h > h - 0.25 * s ||
    (r - l) * w < 2 * s
  )
    return
  const destination: Point = h >= 43 * s ? [w - s, h - 2.75 * s] : [w - 11 * s, h - s]
  const [x, y] = destination.map(Math.round)
  // Leave a gap between the two footprints. The recheck sees all the
  // previously covered pixels again, including anything underneath.
  if (x - 9 * s < 0.61 * w || y - 1.3 * s < 0.9 * h || (x + s >= l * w && y + 0.5 * s >= t * h)) return
  const zone: Box = [(x - 9 * s) / w, (y - 1.3 * s) / h, 1, 1]
  if (known.some((g) => intersect(g.box, zone) > 0)) return
  return [x, y]
}
