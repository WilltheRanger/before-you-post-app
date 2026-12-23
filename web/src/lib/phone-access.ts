/* What the browser can tell us: where the phone is, where a photo says it was taken, and the bot check. */

import { shortFormatList } from './heic.ts'

type Position = { latitude: number; longitude: number }
type Live = Position & { accuracy: number; timestamp: number }

// The browser asks the person first, and some never say that the question was closed: no answer is a no.
const ASKING_MS = 60_000

export function locationReading(): Promise<Live | null> {
  return new Promise((done) => {
    if (!navigator.geolocation) {
      done(null)
      return
    }
    const late = setTimeout(done, ASKING_MS, null)
    const resolve = (reading: Live | null) => {
      clearTimeout(late)
      done(reading)
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords, timestamp }) =>
        resolve({
          latitude: coords.latitude,
          longitude: coords.longitude,
          accuracy: coords.accuracy,
          timestamp,
        }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
    )
  })
}

/* The GPS saved in the file, read here. It only ever decides whether the photo was taken where the phone is. */
export async function savedPosition(file: Blob): Promise<Position | null> {
  try {
    const { default: exifr } = await import('exifr')
    return (await exifr.gps(await shortFormatList(file))) ?? null
  } catch {
    return null
  }
}

// What cameras save beside the picture, by the names people would use, with the tags that hold it.
const DETAILS: [string, string[]][] = [
  ['location', ['GPSLatitude']],
  ['time', ['DateTimeOriginal', 'CreateDate', 'ModifyDate']],
  ['camera', ['Make', 'Model']],
  ['serial number', ['SerialNumber', 'LensSerialNumber']],
  ['owner’s name', ['OwnerName', 'Artist']],
]

/* The kinds of details saved in the file, for the receipt under the answer. Only that they are there. */
export async function savedDetails(file: Blob): Promise<string[]> {
  try {
    const { default: exifr } = await import('exifr')
    const found = await exifr.parse(await shortFormatList(file), DETAILS.flatMap(([, tags]) => tags))
    return DETAILS.filter(([, tags]) => tags.some((tag) => found?.[tag])).map(([name]) => name)
  } catch {
    return []
  }
}

// How long a photo from the in-app camera counts as taken here. Somebody who fixes it again later, at a
// stronger level say, may have left, and a photo of home scored from across town would look far off.
const STILL_HERE_MS = 10 * 60_000

/*
  The location a photo may be scored against: the phone's own, read now, and only for a photo taken
  here (with the in-app camera minutes ago, or with a saved GPS that matches). Anything else gets null
  and is sent without a location, so nobody can test where somebody else's photo was taken.
*/
export async function eligibleUpload(file: File, camera: boolean, read = locationReading) {
  if (camera && !(Date.now() - file.lastModified < STILL_HERE_MS)) return null
  const saved = camera ? null : await savedPosition(file)
  if (!camera && !saved) return null
  const live = await read()
  const point = live && permittedPosition(live, saved, camera)
  return point ? { lat: point.latitude, lon: point.longitude } : null
}

function validPosition(p: Position) {
  return (
    Number.isFinite(p.latitude) &&
    Math.abs(p.latitude) <= 90 &&
    Number.isFinite(p.longitude) &&
    Math.abs(p.longitude) <= 180
  )
}

const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n))

/* A fresh, accurate reading within 100 m of the photo's own GPS, rounded to about 100 m. */
export function permittedPosition(
  live: Live,
  photo: Position | null,
  camera: boolean,
  now = Date.now(),
): Position | null {
  if (
    !validPosition(live) ||
    !Number.isFinite(live.accuracy) ||
    live.accuracy < 0 ||
    live.accuracy > 100 ||
    !Number.isFinite(live.timestamp) ||
    Math.abs(now - live.timestamp) > 30_000
  )
    return null
  const rad = Math.PI / 180
  if (!camera || photo) {
    if (!photo || !validPosition(photo)) return null
    const a =
      Math.sin(((photo.latitude - live.latitude) * rad) / 2) ** 2 +
      Math.cos(photo.latitude * rad) *
        Math.cos(live.latitude * rad) *
        Math.sin(((photo.longitude - live.longitude) * rad) / 2) ** 2
    if (2 * 6371008.8 * Math.asin(Math.sqrt(clamp(a, 0, 1))) > 100) return null
  }
  const step = 100 / 6371008.8 / rad
  const latitude = clamp(Math.round(live.latitude / step) * step, -90, 90)
  const lonStep = step / Math.max(1e-6, Math.cos(latitude * rad))
  return { latitude, longitude: clamp(Math.round(live.longitude / lonStep) * lonStep, -180, 180) }
}

type Turnstile = {
  render(element: HTMLElement, options: Record<string, unknown>): string
  remove(id: string): void
}
declare global {
  interface Window {
    turnstile?: Turnstile
  }
}

let loaded: Promise<void> | undefined
function loadChallenge() {
  if (window.turnstile) return Promise.resolve()
  return (loaded ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement('script')
    script.async = true
    script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
    script.onload = () => resolve()
    script.onerror = () => {
      loaded = undefined
      reject(new Error('verification'))
    }
    document.head.append(script)
  }))
}

// One proof per request. The script loads only after online consent, and
// only for deployments which require bot verification.
export async function challenge(root: HTMLElement | null, signal: AbortSignal) {
  const key = import.meta.env.VITE_TURNSTILE_SITE_KEY
  if (!root || !key) return null
  await loadChallenge()
  const turnstile = window.turnstile
  if (!turnstile || signal.aborted) return null
  let id: string | undefined
  try {
    return await new Promise<string | null>((resolve) => {
      const stop = () => done(null)
      const timer = setTimeout(stop, 85000)
      function done(token: string | null) {
        signal.removeEventListener('abort', stop)
        clearTimeout(timer)
        resolve(token)
      }
      signal.addEventListener('abort', stop, { once: true })
      id = turnstile.render(root, {
        sitekey: key,
        callback: done,
        'error-callback': stop,
        'expired-callback': stop,
        'timeout-callback': stop,
        appearance: 'interaction-only',
        retry: 'never',
      })
    })
  } finally {
    if (id) turnstile.remove(id)
  }
}
