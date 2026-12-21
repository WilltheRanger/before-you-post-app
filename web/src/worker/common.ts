import type { Hit } from './regions.ts'

// Words that read the same in any English-speaking town: road orders, doors, warnings, greetings.
// They don't narrow a place down, and changing them is what makes a fix look fake (a red octagon
// that says OPEN). Leave out names, trades, kinds of place, and anything a map or a listing could
// be searched for (dead end, for sale). Other languages stay out too: they point to a country.
const phrases = `
  stop, yield, give way, slow, slow down, one way, all way, wrong way, do not enter, no entry, keep left, keep right,
  no left turn, no right turn, no u turn, no turn on red, no parking, no stopping, no standing, parking, speed limit,
  speed, limit, road work ahead, road closed, road closed ahead, detour, walk, don't walk, police, ambulance, taxi,
  open, closed, come in, come back soon, enter, entrance, exit, exit only, fire exit, emergency exit, push, pull,
  sale, welcome, hello, hi, home, home sweet home, please, please knock, ring bell,
  caution, warning, danger, keep out, private, private property, no trespassing, no smoking, wet floor, beware of dog,
  beware of the dog, no soliciting, fragile, do not touch,
  happy, birthday, happy birthday, merry, christmas, merry christmas, happy holidays, new year, happy new year,
  halloween, happy halloween, easter, happy easter, anniversary, happy anniversary, congrats, congratulations,
  just married, thank you, thanks, love, i love you, love you, good luck, best wishes, get well soon, mom, mum, dad
`
const bare = (s: string) => s.normalize('NFKC').toUpperCase().replace(/[^\p{L}\p{N}]/gu, '')
const known = new Set(phrases.split(',').map(bare))
// OCR reads ST0P and EX1T. Undo that only to compare with the list above, never to report a word.
const letters = (s: string) => s.replace(/0/g, 'O').replace(/1/g, 'I').replace(/5/g, 'S')

export function common(text: string) {
  const t = bare(text)
  return known.has(t) || (/\p{L}{2}/u.test(t) && known.has(letters(t))) || /^([234]WAY|(SPEED)?LIMIT\d{1,2})$/.test(t)
}

// "SPEED", "LIMIT" and "25" are three lines on one sign. Only a round number right under the word
// is a limit: the same digits anywhere else can be a house number, which must keep failing.
function speedLimit(hit: Hit, lines: Hit[]) {
  if (hit.kind !== 'house_number' || !/^[1-9]?[05]$/.test(hit.text?.trim() ?? '')) return false
  const [l, t, r, b] = hit.box
  return lines.some(({ text, box }) => {
    if (!text || !/^(SPEED)?LIMIT$/.test(letters(bare(text)))) return false
    const gap = t - box[3]
    const shared = Math.min(r, box[2]) - Math.max(l, box[0])
    return gap > -0.3 * (b - t) && gap < 0.8 * (b - t) && shared > 0.6 * Math.min(r - l, box[2] - box[0])
  })
}

// Run this on every reading before overlapping ones are merged. "STOP" cut from a longer name at a
// tile edge is dropped on its own, while the reading that holds the whole name is still repaired.
export function withoutCommon(lines: Hit[]) {
  return lines.filter((hit) => !hit.text || !(common(hit.text) || speedLimit(hit, lines)))
}
