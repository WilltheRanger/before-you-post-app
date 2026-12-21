import { permittedPosition, type Live } from '../worker/regions.ts'

export function locationReading(): Promise<Live | null> {
  return new Promise((resolve) => {
    if (!navigator.geolocation) {
      resolve(null)
      return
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

// The original-upload route has the same freshness, accuracy and camera-roll
// requirements as the on-device editor's optional check. Never use file GPS
// as the location to score against.
export async function eligibleUpload(file: Blob, camera: boolean, read = locationReading) {
  const saved = camera ? null : await (await import('exifr')).default.gps(file).catch(() => null)
  if (!camera && !saved) return null
  const live = await read()
  const point = live && permittedPosition(live, saved ?? null, camera)
  return point ? { lat: point.latitude, lon: point.longitude } : null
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
    script.crossOrigin = 'anonymous'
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
