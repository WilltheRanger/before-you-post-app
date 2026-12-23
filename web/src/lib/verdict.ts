/*
  The server's answer about the fixed photo, checked once more on this side. A pass has to add up:
  an answer that is incomplete, contradicts itself or lists something that fails a photo on its own
  is "unknown", never a pass. Only the outcome and the band go on to the page.
*/

type Band = 'far' | 'town' | 'block' | 'unknown'
export type Verdict = { state: 'passed' | 'failed' | 'unscored' | 'unknown'; band: Band }
export type Box = [number, number, number, number] // left, top, right, bottom, from 0 to 1

export const validBox = (v: unknown): v is Box =>
  Array.isArray(v) &&
  v.length === 4 &&
  v.every((n) => Number.isFinite(n) && n >= 0 && n <= 1) &&
  v[2] > v[0] &&
  v[3] > v[1]

// Every kind of clue the server can name: what the app calls it, and the group it is listed under.
export const KIND: Record<string, [string, string]> = {
  house_number: ['House number', 'Text'],
  street_sign: ['Street sign', 'Text'],
  map_or_address_text: ['Address text', 'Text'],
  business_name: ['Business name', 'Text'],
  yard_sign: ['Yard sign', 'Signs'],
  community_sign: ['Neighbourhood sign', 'Signs'],
  utility_tag: ['Utility tag', 'Signs'],
  bin_hauler: ['Name on a bin or truck', 'Signs'],
  license_plate: ['Licence plate', 'Plates and codes'],
  qr_code: ['Barcode', 'Plates and codes'],
  boarding_pass: ['Ticket', 'Plates and codes'],
  landmark: ['Landmark', 'Landmarks'],
  skyline: ['Skyline', 'Landmarks'],
  reflection: ['Reflection', 'Landmarks'],
  instruction_text: ['Note aimed at AI checkers', 'Signs'],
  road_marking: ['Road paint', 'Scene'],
  vegetation: ['Trees or plants', 'Scene'],
  yard_decor: ['Yard decorations', 'Scene'],
  tower: ['Power or radio tower', 'Scene'],
  house: ['House style', 'Scene'],
  other: ['Scene detail', 'Scene'],
}

// The server fails a photo on these alone, so an answer that lists one can't be a good one.
const FAILS_ALONE = ['house_number', 'street_sign', 'map_or_address_text', 'instruction_text', 'qr_code', 'boarding_pass']
// Reasons that mean part of the check never answered (rules.py), rather than that it found something.
const UNANSWERED = /^(clue_finder|scorer|attacker)_|_(missing|unknown|unanswered)$/

const unknown: Verdict = { state: 'unknown', band: 'unknown' }
const isRecord = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every((s) => typeof s === 'string')

export function verdict(raw: unknown): Verdict {
  if (!isRecord(raw)) return unknown
  const { band, passed, reasons, clues, near_chance, hidden_data, checklist_hits, tested_against } = raw
  if (
    typeof band !== 'string' ||
    !['far', 'town', 'block', 'unknown'].includes(band) ||
    typeof passed !== 'boolean' ||
    !strings(reasons) ||
    !strings(checklist_hits) ||
    !Array.isArray(clues) ||
    clues.length > 80 ||
    !Array.isArray(hidden_data) ||
    !isRecord(near_chance) ||
    typeof tested_against !== 'string' ||
    !['local', 'prescreen', 'search'].includes(tested_against)
  )
    return unknown
  let clean = !hidden_data.length
  for (const clue of clues) {
    if (
      !isRecord(clue) ||
      typeof clue.kind !== 'string' ||
      typeof clue.warning_only !== 'boolean' ||
      (clue.confirmed !== null && typeof clue.confirmed !== 'boolean') ||
      (clue.box !== null && !validBox(clue.box))
    )
      return unknown
    // A newer server may name a kind this app doesn't know: that never counts as clean.
    if (!Object.hasOwn(KIND, clue.kind) || FAILS_ALONE.includes(clue.kind) || clue.confirmed) clean = false
  }
  if (reasons[0] === 'no_location' || reasons[0] === 'no_checks_left') {
    // Fixed, but nothing may be said about how near the clues point: the photo wasn't taken here, or
    // it has had its scores for the week. The rest of the check still ran, and may have found
    // something or not have finished.
    if (passed || band !== 'unknown') return unknown
    const rest = reasons.slice(1)
    // No name is looked up for such a photo, so here "name_lookup_unknown" is one that can still be read.
    if (rest.some((r) => r !== 'name_lookup_unknown' && UNANSWERED.test(r))) return unknown
    if (rest.length) return { state: 'failed', band: 'unknown' }
    return clean ? { state: 'unscored', band: 'unknown' } : unknown
  }
  if (band === 'unknown') return unknown
  if (!passed) return { state: 'failed', band: band as Band }
  const adds =
    clean &&
    band === 'far' &&
    !reasons.length &&
    near_chance.town === true &&
    near_chance.street === true &&
    tested_against !== 'local'
  return adds ? { state: 'passed', band: 'far' } : unknown
}
