import type { Band } from '@/components/brand/band'
import { ApiError, PART_OF_VIEW } from './api.ts'
import { AI_DAYS } from './keeps.ts'
import type { Clue, Sample } from './samples'
import type { StepId } from '@/components/product/flow'
import type { Level } from '@/components/product/privacy-level'

/*
  Where a check that broke sends the person. What they can fix themselves (the photo's type, the 18+
  or browser check, the hourly limit) goes back to the start. Everything else, a server nobody can
  reach included, is "couldn't check": unknown is never a pass, and never a quiet return. A stronger level that
  breaks leaves the person on the answer they had, with its copy.
*/
export const afterError = (e: unknown, had?: StepId): StepId =>
  had ?? (e instanceof ApiError && [400, 403, 429].includes(e.status) ? 'consent' : 'unknown')

/* Whether the way back to the start asks about an unsaved photo first. After the last level missed, another photo is what
   we suggest, as long as one gets a check. */
export const asksFirst = (step: StepId, level: Level, over?: string) => step !== 'miss' || level !== 'max' || !!over

export const kept = (c: Clue) => c.fix.startsWith('Kept')
/* Whether anything was swapped, or removed from the file. Where nothing was, nobody calls the copy fixed. */
export const fixed = (clues: Clue[]) => clues.some((c) => !kept(c))
/* Their copy as a file, after every ending but a check that didn't finish. Each stronger level's has its own name: the
   browser would rename a second "fixed-photo.jpg", and a message about it would lead to the first, which may still give
   the place away. The name doesn't say that, since it can go along with a post. */
export function copyOf(step: StepId, jpeg: Blob, clues: Clue[], level: Level) {
  if (step === 'unknown') return null
  const name = `${fixed(clues) ? 'fixed-photo' : 'photo-copy'}${level === 'normal' ? '' : `-${level}`}.jpg`
  return new File([jpeg], name, { type: 'image/jpeg' })
}
/* What an account keeps of their photo: the copy, never the original, and whether it still gave the place away. */
export const toSave = (step: StepId, { aspect, after }: Sample, file: File) => ({ kind: 'photo', aspect, after, still: step === 'miss', file }) as const
/* What leaving would lose with a copy they haven't saved. A photo they picked is still where they picked it if nothing
   in it was changed; one from the app's own camera is nowhere else. */
export const unsaved = (clues: Clue[], camera: boolean) =>
  fixed(clues) ? 'Your fixed photo isn’t saved.' : camera ? 'Your photo isn’t saved.' : undefined
/* Nothing in the picture was changed, so both copies look the same and one answer is enough. */
export const alike = (clues: Clue[]) => !clues.some((c) => c.rect && !kept(c))
/* What the fixed photo still gives away: a clue the fix had to leave, or one that was changed and still shows. */
export const showing = (c: Clue) => kept(c) || !!c.still

/* A clue the person had put back as it was ("Keep original"). It counts as kept, and the copy isn't the one we checked. */
const YOURS = 'Kept: your choice'
export const yours = (c: Clue) => c.fix === YOURS
export const withYours = (clues: Clue[], keys: number[]): Clue[] =>
  clues.map((c) => (keys.includes(c.key!) ? { ...c, fix: YOURS, still: undefined } : c))
/* Only what the fix changed in the picture can be put back. What was saved in the file stays out of it. */
export const mayKeep = (c: Clue) => !!c.rect && (yours(c) || !kept(c))

export const yoursTitle = (clues: Clue[]) => {
  const mine = clues.filter(yours)
  return `You kept ${new Set(mine.map((c) => c.type)).size > 2 ? `${mine.length} clues` : named(mine)}`
}
/* These can give the exact place away on their own. */
const EXACT: Record<string, string> = {
  'House number': 'A house number',
  'Street sign': 'A street sign',
  'Address text': 'Address text',
  'Business name': 'A business name',
  'Neighbourhood sign': 'A neighbourhood sign',
  Landmark: 'A landmark',
}
export function yoursLead(clues: Clue[]) {
  const mine = clues.filter(yours)
  const exact = mine.find((c) => Object.hasOwn(EXACT, c.type))
  const risk = exact
    ? `${EXACT[exact.type]} can show exactly where this was taken.`
    : mine.some((c) => c.group === 'Plates and codes')
      ? 'Anyone who sees a plate or a code can look it up.'
      : 'It can still hint at where this was taken.'
  return `${risk} We haven’t checked this version.`
}

/*
  What Normal left in because it is what the photo shows, in a word: hills and trees are "the view". It can give the
  place away to another AI even where ours missed, so every ending that has some says so. Nothing for a photo
  without any, and Strong and Max leave none.
*/
export const inView = (c: Clue) => c.fix === PART_OF_VIEW
export function viewLeft(clues: Clue[]): 'The house' | 'The landmark' | 'The view' | undefined {
  const types = new Set(clues.filter(inView).map((c) => c.type))
  if (!types.size) return undefined
  return types.size > 1 ? 'The view' : types.has('House style') ? 'The house' : types.has('Landmark') ? 'The landmark' : 'The view'
}
/* What stands under a headline about the view. Where no photo gets a check for now, the server's reason takes the
   stronger level's place. */
export const viewLead = (over?: string) => `Normal keeps it. ${over ?? 'Strong changes it.'}`

/* What can still give a photo away that the check missed or didn't score: the view, or whatever had to stay where
   nothing in the picture could be swapped. "We found nothing to swap" is for a photo without a clue. */
export const leftIn = (clues: Clue[]) =>
  viewLeft(clues) ?? (clues.some((c) => c.rect) && alike(clues) ? 'What we left in' : undefined)

/* The same, where nothing else still shows: then it is the whole reason. */
const onlyView = (clues: Clue[]) => {
  const still = clues.filter((c) => c.rect && showing(c))
  return still.every(inView) ? viewLeft(still) : undefined
}

const list = (words: string[]) => words.join(', ').replace(/, ([^,]*)$/, ' and $1')

/* A kind within a sentence: only its first letter goes small, and not the one of "QR code". */
const small = (type: string) => (/^[A-Z]{2}/.test(type) ? type : type[0].toLowerCase() + type.slice(1))

/* Clues within a sentence, two of one kind named once. Beside a `gone` one of its kind, a clue is another one. */
const named = (clues: Clue[], gone: Clue[] = []) => {
  const the = (type: string) =>
    !gone.some((c) => c.type === type) ? 'the' : / (plants|decorations|text|paint)$/.test(type) ? 'other' : 'another'
  return list([...new Set(clues.map(({ type }) => `${the(type)} ${small(type)}`))])
}

const place = (band?: Band) => (band === 'block' ? 'your block' : band === 'town' ? 'your town' : 'the place')

/* What had to stay in the picture, by name: the view in a word, and anything else as the list calls it. */
function stayed(clues: Clue[]) {
  const view = viewLeft(clues)?.toLowerCase()
  const word = (c: Clue) => (inView(c) ? view! : c.type === 'House style' ? 'the house' : `the ${small(c.type)}`)
  return list([...new Set(clues.filter((c) => c.rect && kept(c)).map(word))])
}

/*
  What stands under the headline of a photo that passed. The label on it names an answer, not a distance, and another
  AI may do better than ours (the outside review, Dec 27), so it says what a pass means, what is still in the picture,
  and `tip`, what to do about that.
*/
export function passLead(clues: Clue[], tip = true) {
  const far = '“Far off” means it passed our check. It isn’t a distance or a promise'
  if (!clues.length) return `We found nothing to swap. ${far}.`
  const left = stayed(clues)
  if (!left) return `${far}, so look it over before you post.`
  return `${far}: ${left} stayed.${tip ? ` If people would know ${left.includes(' and ') ? 'them' : 'it'}, choose another photo.` : ''}`
}

/*
  After a fix that wasn't enough. `next` is the stronger level there is still to try: the headline then
  says what the photo still does, and only the last level admits that we can't hide it.
*/
export const missTitle = (clues: Clue[], band?: Band, next?: Level) =>
  next ? `${onlyView(clues) ?? 'It'} still gives ${place(band)} away` : 'We can’t hide this one'

export const MAX = 'Max changes more of the photo. It may look edited.' // whoever picks it is told first

/* What the fix swapped, what it had to leave, and what comes next, or why nothing does for now (`over`). */
export function missLead(clues: Clue[], band?: Band, next?: Level, over?: string) {
  const seen = clues.filter((c) => c.rect)
  const swapped = seen.filter((c) => !showing(c))
  const still = seen.filter(showing)
  // some kinds are several things by their name
  const many = new Set(still.map((c) => c.type)).size > 1 || / (plants|decorations)$/.test(still[0]?.type)
  const what = named(still, swapped).replace(/^./, (c) => c.toUpperCase())
  const did = swapped.length ? `We swapped ${named(swapped)}. ` : ''
  if (next && onlyView(clues)) return viewLead(over)
  if (next) {
    const left = still.length ? `${what} still ${many ? 'show' : 'shows'}.` : 'What’s left is the view itself.'
    const more = next === 'max' ? MAX : 'Strong changes more of the photo.'
    return `${did}${left} ${over ?? more}`
  }
  if (!still.length) return 'The view itself gives the place away, and painting it out would show. Choose a photo that shows less of it.'
  const them = many ? 'them' : 'it'
  return `${did}${what} still ${many ? 'give' : 'gives'} ${place(band)} away, and painting ${them} out would show. Choose a photo without ${them}.`
}

export type Sent = {
  size: [number, number] // of the copy
  located: boolean // their rounded location went with it
  saved: string[] // the kinds of details in the file, which stayed behind
}

/* What left this device with a photo, what stayed on it, and what our server and the AI services keep. Kinds
   only, never the place or the time themselves. */
export function receipt({ size, located, saved }: Sent): [string, string[]][] {
  const pixels = size.map((n) => n.toLocaleString('en-US')).join(' × ')
  return [
    [
      'Sent',
      [
        `A copy of the picture, ${pixels} pixels, for our server and the AI services it uses`,
        located ? 'Your location, rounded to about 100 m' : 'No location',
        'A random number for this visit, so your photos get the same new names',
      ],
    ],
    ['Stayed here', [saved.length ? `The original, with the ${list(saved)} saved in it` : 'The original']],
    // without a location there is no score, and only scores are limited by photo
    ['Kept by us', [located ? 'Counts, and a photo fingerprint for seven days' : 'Counts only']],
    [
      'AI services',
      [
        ...(located ? ['Also got the names of streets and towns around you'] : []),
        `May keep ${located ? 'both' : 'a copy'} for up to ${AI_DAYS} days, to look for abuse`,
      ],
    ],
  ]
}
