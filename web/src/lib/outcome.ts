import type { Band } from '@/components/brand/band'
import { ApiError } from './api.ts'
import type { Clue } from './samples'

/*
  Where a check that broke sends the person. What they can fix themselves (the photo's type, the 18+
  or browser check, the hourly limit) goes back to the start. Everything else, a server nobody can
  reach included, is "couldn't check": unknown is never a pass, and never a quiet return.
*/
export const afterError = (e: unknown): 'consent' | 'unknown' =>
  e instanceof ApiError && [400, 403, 429].includes(e.status) ? 'consent' : 'unknown'

export const kept = (c: Clue) => c.fix.startsWith('Kept')
/* What the fixed photo still gives away: a clue the fix had to leave, or one that was changed and still shows. */
export const showing = (c: Clue) => kept(c) || !!c.still

/* Why a photo can't be hidden: what the fix swapped, and what it had to leave because painting it out would show. */
export function missLead(clues: Clue[], band?: Band) {
  const place = band === 'block' ? 'your block' : band === 'town' ? 'your town' : 'the place'
  const seen = clues.filter((c) => c.rect)
  const swapped = seen.filter((c) => !showing(c))
  const still = seen.filter(showing)
  if (!still.length) return 'The view itself gives the place away. Blurring it would show, so we don’t.'
  const names = (cs: Clue[]) =>
    [...new Set(cs.map((c) => `the ${c.type.toLowerCase()}`))]
      .join(', ')
      .replace(/, ([^,]*)$/, ' and $1')
  const many = still.length > 1
  const rest = `${names(still).replace(/^t/, 'T')} still ${many ? 'give' : 'gives'} ${place} away, and painting ${many ? 'them' : 'it'} out would show.`
  return swapped.length ? `We swapped ${names(swapped)}. ${rest}` : rest
}
