import type { Band } from '@/components/brand/band'
import type { Clue, Rect, Sample } from '@/lib/samples'
import { exportFrame } from './jpeg.ts'
import { configured, endpoint, OUT_OF_CHECKS } from './server.ts'
import { KIND, validBox, verdict, type Box } from './verdict.ts'

/*
  The check server's /v1/fix (docs/api.md). The server sends bands, clue kinds and boxes only:
  never the AI's guess, a distance, a place name or any text read from the photo.
*/

// Every photo is fixed on the server. Built without its address, the app can only show its samples.
export const liveChecks = Boolean(configured)

type ApiBand = Band | 'unknown'

export type FixResponse = {
  request_id: string
  photo: string // data URL of the fixed JPEG, no metadata
  fixes: { kind: string; box: Box; action: 'filled' | 'swapped' }[]
  not_fixed: { kind: string; box: Box; reason: 'too_big' | 'still_found' | 'part_of_the_scene' }[]
  before: { band: ApiBand } | null
  after: { band: ApiBand; passed: boolean; reasons: string[] }
}

/* Progress while the server works: clue kinds and boxes only, never text. */
export type FixProgress =
  | { type: 'found'; clues: { kind: string; box: Box; stays?: true }[] } // stays: Normal keeps it as part of the view
  | { type: 'fixed'; kind: string; box: Box }
  | { type: 'checking' }
  | { type: 'again' } // something still showed, so another round of swaps starts

export class ApiError extends Error {
  readonly status: number
  readonly over: boolean // no photo gets a check for now, so there is nothing to try again
  constructor(message: string, status: number, over = false) {
    super(message)
    this.status = status
    this.over = over
  }
}

const SAY: Record<number, string> = {
  400: 'We couldn’t read that photo. Try a JPEG or PNG.',
  403: 'We couldn’t verify this browser. Reload the page and try again.', // the app always sends 18+
  404: 'Fixing isn’t switched on for this server.',
  408: 'The photo took too long to arrive. Check your connection and try again.',
  429: 'That’s the limit for now. Try again in an hour.',
  503: OUT_OF_CHECKS,
}

/* What a refusal means for the person. The hourly limit comes without this header. */
export const refused = (res: Response) =>
  new ApiError(
    res.status === 429 && res.headers.has('Retry-After')
      ? 'Too many photos are on their way from your network. Try again in a minute.'
      : (SAY[res.status] ?? 'Something went wrong on our side. Try again in a few minutes.'),
    res.status,
    res.status === 404 || res.status === 503,
  )

type Place = { lat: number; lon: number }

/* Made anew whenever the page opens, and kept nowhere else. Photos sent with the same one get the same made-up names,
   so a door doesn't have one number in the first photo and another in the second. */
const VISIT = Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, '0')).join('')

/* Everything that leaves with a photo. It goes without the file's name, which can say where it was taken. */
export function fixForm(photo: Blob, where: Place | null, proof: string | null, level: 'normal' | 'strong' | 'max') {
  const form = new FormData()
  form.set('image', photo, 'photo')
  form.set('level', level) // how hard the fix works
  form.set('visit', VISIT)
  if (proof) form.set('turnstile_token', proof)
  // The consent step covers all of it: that this unfixed photo is sent, and that the app is for ages 18 and over.
  for (const k of ['consent', 'consent_original', 'age_18_plus', 'stream']) form.set(k, 'true')
  if (where) {
    form.set('lat', String(where.lat))
    form.set('lon', String(where.lon))
    form.set('compare', 'true') // also answer for the photo as it was
  }
  return form
}

/* ``where`` is null for a photo that wasn't taken where the person is now: fixed, but not scored. */
export async function fixPhoto(
  photo: Blob,
  where: Place | null,
  signal: AbortSignal,
  proof: string | null,
  level: 'normal' | 'strong' | 'max',
  onProgress?: (p: FixProgress) => void,
): Promise<FixResponse> {
  let res: Response
  try {
    const answer = fetch(`${endpoint()}/v1/fix`, {
      method: 'POST',
      body: fixForm(photo, where, proof, level),
      // as events: the server's host may hold any other kind of line back until the answer is complete
      headers: { Accept: 'text/event-stream' },
      signal,
      credentials: 'omit',
      cache: 'no-store',
      referrerPolicy: 'no-referrer',
      redirect: 'error',
    })
    res = await heard(answer, 36) // three minutes: the photo has 90 seconds to arrive, and the server may be waking up
  } catch {
    throw new ApiError('We couldn’t reach the checker. Check your connection and try again.', 0)
  }
  if (!res.ok) throw refused(res)
  return readFix(res, onProgress)
}

const lost = () => new ApiError('We lost the connection to the checker. Try again.', 0)

/* The server is never quiet for more than ten seconds. A phone between two networks isn't always told that its
   connection is gone, so 45 of them mean it is: nine turns of a clock that stands still while the phone sleeps. */
function heard<T>(next: Promise<T>, turns = 9): Promise<T> {
  return new Promise((resolve, reject) => {
    const clock = setInterval(() => {
      if (--turns) return
      clearInterval(clock)
      reject(lost())
    }, 5000)
    next.then(resolve, () => reject(lost())).finally(() => clearInterval(clock))
  })
}

/* The answer: one JSON object, or a stream with one a line, progress first and the result last. The stream comes as
   events, or from a server that doesn't send those as plain lines. */
export async function readFix(res: Response, onProgress?: (p: FixProgress) => void): Promise<FixResponse> {
  if (!res.body || !/event-stream|ndjson/.test(res.headers.get('content-type') ?? '')) {
    const result = (await res.json()) as FixResponse
    await verifyServerPhoto(result?.photo)
    return result
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buf = ''
  for (;;) {
    const chunk = await heard(reader.read())
    if (chunk.done) break
    buf += chunk.value
    let nl: number
    while ((nl = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, nl).replace(/^data:/, '').trim()
      buf = buf.slice(nl + 1)
      if (!line.startsWith('{')) continue // an empty line, sent to keep the connection open
      const ev = JSON.parse(line) as FixProgress | ({ type: 'result' } & FixResponse) | { type: 'error'; status?: number }
      if (ev.type === 'result') {
        await verifyServerPhoto(ev.photo)
        return ev
      }
      if (ev.type === 'error')
        throw ev.status === 503 // the money ran out during this check; the day's limits answer before a stream starts
          ? new ApiError(OUT_OF_CHECKS, 503, true)
          : new ApiError('The check didn’t finish. Try again in a few minutes.', 500)
      onProgress?.(ev)
    }
  }
  throw lost()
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
    throw new ApiError('We couldn’t verify the edited copy.', 0)
  }
}

// What is in a clue's place now. It stands beside the fixed copy's close-up, so it only says what that can't show.
export const LOOK_ALIKE = 'An ordinary look-alike'
const FIXED: Record<FixResponse['fixes'][number]['action'], string> = {
  filled: 'Cleared',
  swapped: LOOK_ALIKE,
}
// the server takes these out whole (REMOVE_KINDS in edit_loop.py), so there is nothing left to read or not
const TAKEN_OUT = ['road_marking', 'yard_decor', 'tower', 'instruction_text']
// these get stand-ins the server made up: never the real place, and a code that says it isn't a real one
const MADE_UP: Record<string, string> = {
  house_number: 'A made-up number',
  street_sign: 'A street not near you',
  boarding_pass: 'Made-up details',
  qr_code: 'Redrawn with fake data',
}
// Normal leaves these in: what the photo shows, like its hills or its house. The headline says why, so the list
// needs no more than this.
export const PART_OF_VIEW = 'Kept'
// "Kept" leads, so the endings show these as what the fix had to leave
const KEPT: Record<FixResponse['not_fixed'][number]['reason'], string> = {
  too_big: 'Kept: too big to change',
  still_found: 'Kept: it still gives a clue',
  part_of_the_scene: PART_OF_VIEW,
}

// Why a fixed photo has no score. The rest of the check ran, and found nothing.
export const UNSCORED: Record<string, string> = {
  no_location: 'We only score a photo taken where you are now',
  no_checks_left: 'This photo has already had its scores for this week',
}

const rect = ([x0, y0, x1, y1]: Box) => ({ x: x0 * 100, y: y0 * 100, w: (x1 - x0) * 100, h: (y1 - y0) * 100 })

/* How much of the smaller box the two share, so a box inside another is 1 (as the server counts it). */
function overlap(a: Rect, b: Rect) {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)
  const h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y)
  return w > 0 && h > 0 ? (w * h) / Math.min(a.w * a.h, b.w * b.h) : 0
}

const named = (kind: string) => {
  const [type, group] = KIND[Object.hasOwn(KIND, kind) ? kind : 'other']
  return { type, group }
}

/* The clues while the server works on the photo: each one it found, and whether it has changed yet. */
export function track(clues: Clue[], p: FixProgress): Clue[] {
  if (p.type === 'found')
    return p.clues
      .filter((c) => validBox(c.box))
      .map((c, i) => ({ n: i + 1, ...named(c.kind), rect: rect(c.box), fix: c.stays ? PART_OF_VIEW : '' }))
  if (p.type !== 'fixed' || !validBox(p.box)) return clues
  // a change can cover a little more than the clue, or several clues at once
  const [l, t, r, b] = p.box.map((v) => v * 100)
  const under = ({ rect: c, fix }: Clue) => {
    const [x, y] = [c!.x + c!.w / 2, c!.y + c!.h / 2]
    return fix !== PART_OF_VIEW && x >= l && x <= r && y >= t && y <= b
  }
  if (clues.some(under)) return clues.map((c) => (under(c) ? { ...c, changed: true } : c))
  return [...clues, { n: clues.length + 1, ...named(p.kind), rect: rect(p.box), fix: '', changed: true }]
}

const band = (b: ApiBand | undefined): Band | undefined => (b === 'far' || b === 'town' || b === 'block' ? b : undefined)

/* A picked photo, before any check: shown on the consent step. ``located``: its file says where it was taken. */
export function uploadSample(original: string, size: [number, number], located = false): Sample {
  return {
    id: 'upload',
    name: 'Your photo',
    hint: 'Checked live',
    mode: 'photo',
    aspect: `${size[0]} / ${size[1]}`,
    size,
    slot: 'Your photo',
    photo: { original, fixed: original },
    // left behind when the copy to send is drawn (photo.ts)
    clues: located ? [{ n: 1, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' }] : [],
  }
}

/* What the server said about the person's own photo, in the shape the screens already draw. */
export function resultSample(original: Sample, r: FixResponse, fake: boolean) {
  if (
    typeof r?.photo !== 'string' ||
    !r.photo.startsWith('data:image/jpeg;base64,/9j/') ||
    r.photo.length > 24 * 1024 * 1024
  )
    throw new ApiError('We couldn’t read the edited copy.', 0)
  return drawAnswer(original, r, r.photo, fake)
}

/*
  The same for any answer, with the fixed photo wherever it is. A band is only there when the server
  gave one: a photo sent without a location has none, and a first check that didn't finish leaves
  ``before`` out rather than guessing.
*/
export function drawAnswer(
  original: Sample,
  r: Pick<FixResponse, 'fixes' | 'not_fixed' | 'before' | 'after'>,
  fixed: string,
  fake: boolean,
): { sample: Sample; outcome: 'result' | 'miss' | 'unscored' | 'unknown'; why?: string } {
  if (
    !Array.isArray(r.fixes) ||
    !Array.isArray(r.not_fixed) ||
    !r.fixes.every((f) => f && Object.hasOwn(FIXED, f.action)) ||
    !r.not_fixed.every((f) => f && Object.hasOwn(KEPT, f.reason))
  )
    throw new ApiError('We couldn’t read the edited copy.', 0)
  const clues: Clue[] = []
  let n = 0
  const checkedClue = (kind: string, box: Box) => {
    if (!Object.hasOwn(KIND, kind) || !validBox(box)) throw new ApiError('We couldn’t verify the edited areas.', 0)
    return { ...named(kind), rect: rect(box) }
  }
  const checked = fake ? null : verdict(r.after)
  const why = checked?.state === 'unscored' ? UNSCORED[r.after.reasons[0]] : undefined
  // sent without a location, nothing was looked up near the person, and a sample's house is near nobody
  const placed = !original.recording && r.after?.reasons?.[0] !== 'no_location'
  const did = ({ kind, action }: FixResponse['fixes'][number]) => {
    if (action === 'filled' && TAKEN_OUT.includes(kind)) return 'Taken out'
    if (action === 'filled') return FIXED.filled
    if (kind === 'street_sign' && !placed) return 'Another street name'
    return MADE_UP[kind] ?? FIXED.swapped
  }
  r.fixes.forEach((f) => clues.push({ n: ++n, ...checkedClue(f.kind, f.box), fix: did(f) }))
  const changed = [...clues]
  r.not_fixed.forEach((f) => {
    const left = checkedClue(f.kind, f.box)
    // changed, and the last attack still pointed at it: that is one clue, not two
    const same = f.reason === 'still_found' && changed.find((c) => c.type === left.type && overlap(c.rect!, left.rect) > 0.6)
    if (same) Object.assign(same, { still: true, fix: 'Changed, but it still gives a clue' })
    else clues.push({ n: ++n, ...left, fix: KEPT[f.reason] })
  })
  original.clues.forEach((c) => clues.push({ ...c, n: ++n }))
  const OUTCOME = { passed: 'result', failed: 'miss', unscored: 'unscored', unknown: 'unknown' } as const
  return {
    sample: {
      ...original,
      photo: { original: original.photo!.original, fixed },
      clues: clues.map((c) => ({ ...c, key: c.n })),
      before: checked ? band(r.before?.band) : undefined,
      after: checked ? band(checked.band) : undefined,
    },
    outcome: OUTCOME[checked?.state ?? 'unknown'],
    why,
  }
}
