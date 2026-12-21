import { area, hard, intersect, type Change, type Hit, type Box } from './regions.ts'
import { noticeText } from './notice.ts'

const samePlace = (a: Box, b: Box) => intersect(a, b) > 0.6 * Math.min(area(a), area(b))
const normal = (s?: string) => s?.normalize('NFKC').toUpperCase().replace(/\s/g, '')

// A missed second reading doesn't clear an earlier warning on untouched
// pixels. Only a repair covering the clue can retire its previous state.
export function uncovered<T extends { box: Box }>(items: T[], edits: { box: Box }[]) {
  return items.filter((item) => !edits.some((edit) => intersect(item.box, edit.box) >= 0.96 * area(item.box)))
}

// A crop or touch-up starts another export. Keep the accepted retouch
// without baking a second notice or the old global perturbation into it.
// The downloaded JPEG remains the exact copy checked by the server.
export function paintBuffer(
  original: Uint8ClampedArray<ArrayBuffer>,
  saved: Uint8ClampedArray,
  w: number,
  h: number,
  box: Box | null,
) {
  if (!box) return original
  const next = original.slice()
  const [l, t, r, b] = box.map((v, i) => Math.round(v * (i % 2 ? h : w)))
  const pad = Math.max(2, Math.round(0.1 * Math.min(r - l, b - t)))
  for (let y = Math.max(0, t - pad); y < Math.min(h, b + pad); y++) {
    const from = 4 * (y * w + Math.max(0, l - pad))
    const to = 4 * (y * w + Math.min(w, r + pad))
    next.set(saved.subarray(from, to), from)
  }
  return next
}

// Match a misread character or two in our own faint footer. This exception
// is only for an opted-in, bottom-right notice with no digits or address.
function isNotice(text: string) {
  const word = normal(noticeText)!
  if (text === word) return true
  if (Math.abs(text.length - word.length) > 2 || /\d/.test(text)) return false
  let row = Array.from({ length: word.length + 1 }, (_, i) => i)
  for (const c of text) {
    const next = [row[0] + 1]
    for (let i = 0; i < word.length; i++)
      next.push(Math.min(row[i + 1] + 1, next[i] + 1, row[i] + Number(c !== word[i])))
    row = next
  }
  return row[word.length] <= 2
}
export function residual(hits: Hit[], replacements: Hit[], online: boolean, notice: boolean) {
  return hits.filter((hit) => {
    const text = normal(hit.text)
    if (notice && text && hit.kind === 'business_name' && hit.box[0] > 0.6 && hit.box[1] > 0.9 && isNotice(text))
      return false
    if (!text || (online && hard(hit.kind))) return true
    return !replacements.some(
      (r) =>
        normal(r.text) === text &&
        (r.kind === hit.kind || (r.kind === 'license_plate' && hit.kind === 'business_name')) &&
        samePlace(r.box, hit.box),
    )
  })
}

// Rebuild every public item. A spread of a private Hit would also expose OCR,
// precise quadrilaterals, barcode payloads or the detector's segmentation map.
export function review(changes: Change[], remaining: Hit[]) {
  const out: Change[] = []
  function add({ kind, box }: Hit, action: Change['action']) {
    const seen = out.find((item) => item.kind === kind && samePlace(item.box, box))
    if (seen) {
      seen.action = action
      seen.box = box
    } else out.push({ kind, box, action })
  }
  for (const c of changes) add(c, c.action)
  for (const r of remaining) add(r, 'remaining')
  return out
}
