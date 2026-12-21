import type { Band } from '@/components/brand/band'
import type { Clue, Sample } from '@/lib/samples'
import { configured, endpoint } from '../worker/transport.ts'
import { verdict } from '../worker/loop.ts'
import { exportFrame } from '../worker/export.ts'
import { validBox } from '../worker/regions.ts'

/*
  The check server's /v1/fix (docs/api.md). The server sends bands, clue kinds and boxes only:
  never the AI's guess, a distance, a place name or any text read from the photo.
*/

// VITE_API_BASE_URL at build time: the server's address, or "/" when the server also serves this app.
// Unset, photos can still be fixed and saved on this device.
export const liveChecks = Boolean(configured)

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
  readonly status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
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
  signal: AbortSignal,
  proof: string | null,
  level: 'normal' | 'strong' | 'max' = 'normal',
  onProgress?: (p: FixProgress) => void,
): Promise<FixResponse> {
  const form = new FormData()
  form.set('image', file, 'photo')
  form.set('level', level) // how hard the fix works
  if (proof) form.set('turnstile_token', proof)
  form.set('lat', String(where.lat))
  form.set('lon', String(where.lon))
  // The consent step covers sending this unfixed photo; compare shows the band before the fix.
  for (const k of ['consent', 'consent_original', 'age_18_plus', 'compare', 'stream']) form.set(k, 'true')
  let res: Response
  try {
    res = await fetch(`${endpoint()}/v1/fix`, {
      method: 'POST',
      body: form,
      signal,
      credentials: 'omit',
      cache: 'no-store',
      referrerPolicy: 'no-referrer',
      redirect: 'error',
    })
  } catch {
    throw new ApiError('We couldn’t reach the checker. Check your connection and try again.', 0)
  }
  if (!res.ok) throw new ApiError(SAY[res.status] ?? 'Something went wrong on our side. Nothing was saved.', res.status)
  return readFix(res, onProgress)
}

/* The answer: one JSON object, or a stream of one a line with progress first and the result last. */
export async function readFix(res: Response, onProgress?: (p: FixProgress) => void): Promise<FixResponse> {
  if (!res.body || !(res.headers.get('content-type') ?? '').includes('ndjson')) {
    const result = (await res.json()) as FixResponse
    await verifyServerPhoto(result?.photo)
    return result
  }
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
      if (ev.type === 'result') {
        await verifyServerPhoto(ev.photo)
        return ev
      }
      // The daily limit answers before a stream starts, so an error in one is a check that broke.
      if (ev.type === 'error') throw new ApiError('The check didn’t finish. Try again in a few minutes.', 500)
      onProgress?.(ev)
    }
  }
  throw new ApiError('We lost the connection to the checker. Try again.', 0)
}

// Confirm the exact bytes that will be saved. A data URL alone says nothing
// about thumbnails, EXIF, appended content or even whether this file decodes.
export async function verifyServerPhoto(
  url: unknown,
  decode: (blob: Blob) => Promise<ImageBitmap> = (blob) => createImageBitmap(blob),
) {
  const prefix = 'data:image/jpeg;base64,'
  try {
    if (typeof url !== 'string' || !url.startsWith(prefix + '/9j/') || url.length > 24 * 1024 * 1024) throw Error()
    const raw = atob(url.slice(prefix.length))
    const bytes = new Uint8Array(raw.length)
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i)
    const frame = exportFrame(bytes)
    if (!frame) throw Error()
    const jpeg = new Blob([bytes], { type: 'image/jpeg' })
    const bitmap = await decode(jpeg)
    try {
      if (frame.width !== bitmap.width || frame.height !== bitmap.height) throw Error()
    } finally {
      bitmap.close()
    }
  } catch {
    throw new ApiError('We couldn’t verify the edited copy. Try fixing it on this device.', 0)
  }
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
  vegetation: ['Regional trees or plants', 'Scene'],
  yard_decor: ['Yard decorations', 'Scene'],
  tower: ['Power or radio tower', 'Scene'],
  house: ['House style', 'Scene'],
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
const band = (b: ApiBand | undefined): Band | null => (b === 'far' || b === 'town' || b === 'block' ? b : null)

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
export function resultSample(
  original: Sample,
  r: FixResponse,
  fake: boolean,
): { sample: Sample; outcome: 'result' | 'miss' | 'unknown'; firstUnknown: boolean } {
  if (
    typeof r?.photo !== 'string' ||
    !r.photo.startsWith('data:image/jpeg;base64,/9j/') ||
    r.photo.length > 24 * 1024 * 1024 ||
    !Array.isArray(r.fixes) ||
    !Array.isArray(r.not_fixed) ||
    !Array.isArray(r.hidden_data) ||
    !r.fixes.every((f) => f && Object.hasOwn(FIXED, f.action)) ||
    !r.not_fixed.every((f) => f && Object.hasOwn(KEPT, f.reason))
  )
    throw new ApiError('We couldn’t read the edited copy.', 0)
  const clues: Clue[] = []
  let n = 0
  const add = (kind: string, box: Box, fix: string) => {
    if (!Object.hasOwn(KIND, kind) || !validBox(box)) throw new ApiError('We couldn’t verify the edited areas.', 0)
    const [type, group] = KIND[kind]
    clues.push({ n: ++n, type, group, rect: rect(box), fix })
  }
  r.fixes.forEach((f) =>
    add(
      f.kind,
      f.box,
      f.action === 'swapped' && f.kind in MADE_UP ? MADE_UP[f.kind] : (FIXED[f.action] ?? FIXED.filled),
    ),
  )
  r.not_fixed.forEach((f) => add(f.kind, f.box, KEPT[f.reason] ?? KEPT.still_found))
  r.hidden_data.forEach((h) =>
    clues.push({
      n: ++n,
      type: h.kind === 'gps' ? 'Location in the file' : 'Details in the file',
      group: 'Hidden data',
      fix: 'Removed',
    }),
  )
  const checked = verdict(r.after)
  const after = band(checked.band)
  const outcome =
    fake || checked.state === 'unknown' || band(r.before?.band) === null
      ? 'unknown'
      : checked.state === 'passed'
        ? 'result'
        : 'miss'
  return {
    sample: {
      ...original,
      photo: { original: original.photo!.original, fixed: r.photo },
      clues,
      before: band(r.before?.band) ?? 'far',
      after: after ?? 'far',
    },
    outcome,
    firstUnknown: fake || band(r.before?.band) === null,
  }
}
