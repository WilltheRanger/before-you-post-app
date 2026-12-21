import type { Band } from '@/components/brand/band'
import type { Clue, Sample } from '@/lib/samples'

/*
  The check server's /v1/fix (docs/api.md). The server sends bands, clue kinds and boxes only:
  never the AI's guess, a distance, a place name or any text read from the photo.
*/

// VITE_API_BASE_URL at build time: the server's address, or "/" when the server also serves this app.
// Unset, the app plays its samples only.
const RAW = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''
export const API_BASE = RAW.replace(/\/$/, '')
export const liveChecks = RAW !== ''

type ApiBand = Band | 'unknown'
type Box = [number, number, number, number]

export type FixResponse = {
  request_id: string
  photo: string // data URL of the fixed JPEG, no metadata
  hidden_data: { kind: string; message: string }[]
  fixes: { kind: string; box: Box; action: 'filled' | 'swapped' }[]
  not_fixed: { kind: string; box: Box; reason: 'too_big' | 'still_found' | 'part_of_the_scene' }[]
  before: { band: ApiBand } | null
  after: { band: ApiBand; passed: boolean; reasons: string[] }
}

/* Progress while the server works: clue kinds and boxes only, never text. */
export type FixProgress =
  | { type: 'found'; clues: { kind: string; box: Box }[] }
  | { type: 'fixed'; kind: string; box: Box }
  | { type: 'checking' }

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

const SAY: Record<number, string> = {
  400: 'We couldn’t read that photo. Try a JPEG or PNG.',
  403: 'Before You Post is for adults (18+) only.',
  404: 'Fixing isn’t switched on for this server.',
  429: 'That’s the limit for now. Try again in an hour, or with another photo.',
  503: 'We’ve used up today’s checks. Please try again tomorrow.',
}

export async function fixPhoto(
  file: File,
  where: { lat: number; lon: number },
  level: 'normal' | 'strong' | 'max' = 'normal',
  signal?: AbortSignal,
  onProgress?: (p: FixProgress) => void,
): Promise<FixResponse> {
  const form = new FormData()
  form.set('image', file)
  form.set('level', level) // how hard the fix works
  form.set('lat', String(where.lat))
  form.set('lon', String(where.lon))
  // The consent step covers sending this unfixed photo; compare shows the band before the fix.
  for (const k of ['consent', 'consent_original', 'age_18_plus', 'compare', 'stream']) form.set(k, 'true')
  let res: Response
  try {
    res = await fetch(`${API_BASE}/v1/fix`, { method: 'POST', body: form, signal })
  } catch {
    throw new ApiError('We couldn’t reach the checker. Check your connection and try again.', 0)
  }
  if (!res.ok) throw new ApiError(SAY[res.status] ?? 'Something went wrong on our side. Nothing was saved.', res.status)
  if (!res.body || !(res.headers.get('content-type') ?? '').includes('ndjson')) return (await res.json()) as FixResponse
  // Streamed: one JSON object a line, progress first, the result last.
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ''
  for (;;) {
    let chunk: ReadableStreamReadResult<string>
    try {
      chunk = await reader.read()
    } catch {
      throw new ApiError('We lost the connection to the checker. Try again.', 0)
    }
    if (chunk.done) break
    buf += chunk.value
    let nl: number
    while ((nl = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, nl).trim()
      buf = buf.slice(nl + 1)
      if (!line) continue
      const ev = JSON.parse(line) as FixProgress | ({ type: 'result' } & FixResponse) | { type: 'error' }
      if (ev.type === 'result') return ev
      if (ev.type === 'error') throw new ApiError(SAY[503], 503)
      onProgress?.(ev)
    }
  }
  throw new ApiError('We lost the connection to the checker. Try again.', 0)
}

/* The phone's live location, read once for this check. Never typed in, never kept. */
export function liveLocation(): Promise<{ lat: number; lon: number }> {
  return new Promise((resolve, reject) => {
    if (!('geolocation' in navigator)) return reject(new Error('This browser can’t share its location.'))
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lon: p.coords.longitude }),
      () => reject(new Error('We need your location for a moment to know what counts as near you.')),
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 60000 },
    )
  })
}

const KIND: Record<string, [string, string]> = {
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
  other: ['Scene detail', 'Scene'],
}

const FIXED: Record<FixResponse['fixes'][number]['action'], string> = {
  filled: 'Cleared, so nothing on it can be read',
  swapped: 'Swapped for an ordinary look-alike',
}
// house numbers and street signs get stand-ins the server made up, never a real place
const MADE_UP: Record<string, string> = {
  house_number: 'Swapped for a made-up number',
  street_sign: 'Swapped for a street that isn’t near you',
}
// "Kept" leads, so the endings show these as what the fix had to leave
const KEPT: Record<FixResponse['not_fixed'][number]['reason'], string> = {
  too_big: 'Kept: too big to change quietly',
  still_found: 'Kept: it still gives a clue',
  part_of_the_scene: 'Kept: it is part of the view',
}

const rect = ([x0, y0, x1, y1]: Box) => ({ x: x0 * 100, y: y0 * 100, w: (x1 - x0) * 100, h: (y1 - y0) * 100 })
const band = (b: ApiBand | undefined): Band | null => (b && b !== 'unknown' ? b : null)

/* The photo's own size, for its ratio and for the close-ups. */
export function photoSize(url: string): Promise<[number, number]> {
  return new Promise((resolve) => {
    const img = new Image()
    img.onload = () => resolve([img.naturalWidth, img.naturalHeight])
    img.onerror = () => resolve([4, 5])
    img.src = url
  })
}

/* A picked photo, before any check: shown on the consent step. */
export function uploadSample(original: string, size: [number, number]): Sample {
  return {
    id: 'upload',
    name: 'Your photo',
    hint: 'Checked live',
    mode: 'photo',
    aspect: `${size[0]} / ${size[1]}`,
    size,
    slot: 'Your photo',
    photo: { original, fixed: original },
    clues: [],
    before: 'far',
    after: 'far',
  }
}

/* What the server said, in the shape the screens already draw. */
export function resultSample(original: Sample, r: FixResponse): { sample: Sample; outcome: 'result' | 'miss' | 'unknown'; firstUnknown: boolean } {
  const clues: Clue[] = []
  let n = 0
  const add = (kind: string, box: Box, fix: string) => {
    const [type, group] = KIND[kind] ?? KIND.other
    clues.push({ n: ++n, type, group, rect: rect(box), fix })
  }
  r.fixes.forEach((f) =>
    add(f.kind, f.box, f.action === 'swapped' && f.kind in MADE_UP ? MADE_UP[f.kind] : (FIXED[f.action] ?? FIXED.filled)),
  )
  r.not_fixed.forEach((f) => add(f.kind, f.box, KEPT[f.reason] ?? KEPT.still_found))
  r.hidden_data.forEach((h) =>
    clues.push({ n: ++n, type: h.kind === 'gps' ? 'Location in the file' : 'Details in the file', group: 'Hidden data', fix: 'Removed' }),
  )
  const after = band(r.after.band)
  const outcome = after === null ? 'unknown' : r.after.passed ? 'result' : 'miss'
  return {
    sample: {
      ...original,
      photo: { original: original.photo!.original, fixed: r.photo },
      clues,
      before: band(r.before?.band) ?? 'far',
      after: after ?? 'far',
    },
    outcome,
    firstUnknown: band(r.before?.band) === null,
  }
}
