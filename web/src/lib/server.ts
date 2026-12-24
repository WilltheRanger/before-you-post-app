/* Where the check server is, and what it can do today. Asking sends nothing about a photo. */

// VITE_API_BASE_URL at build time: the server's address, or "/" when the server also serves this app.
export const configured = import.meta.env?.VITE_API_BASE_URL?.trim() || ''

// VITE_TURNSTILE_SITE_KEY at build time: public, and only used with a server that has the bot check on.
export const siteKey = import.meta.env?.VITE_TURNSTILE_SITE_KEY?.trim() || ''

export function endpoint(address = configured, origin = location.origin) {
  if (!address) throw new Error('endpoint')
  const base = new URL(address, origin)
  if (base.protocol !== 'http:' && base.protocol !== 'https:') throw new Error('endpoint')
  if (base.protocol !== 'https:' && !['localhost', '127.0.0.1', '[::1]'].includes(base.hostname))
    throw new Error('endpoint')
  if (base.username || base.password || base.search || base.hash) throw new Error('endpoint')
  return base.href.replace(/\/$/, '')
}

export type Capabilities = {
  fake: boolean // example answers: never shown as a real one
  turnstile: boolean // every upload needs its own proof that a person sent it
  fixes: boolean
  anywhere: boolean // also fixes a photo sent without a location, and gives it no score
  accounts: boolean // can email a code, so there is something to log in to
  over: boolean // the day's limits or the money for the AI are used up
}

/* The limits are for everybody together, and so is the money. */
export const OUT_OF_CHECKS = 'We’re out of checks for now. Try again tomorrow.'

/* Why no photo can go from this site to that server, if none can. */
export const closed = (can: Capabilities, key = siteKey) =>
  !can.fixes
    ? 'Our photo fixer is switched off right now.'
    : can.over
      ? OUT_OF_CHECKS
      : can.turnstile && !key
        ? 'Our bot check isn’t set up on this site, so we can’t take photos right now.'
        : undefined

export async function capabilities(): Promise<Capabilities> {
  const response = await fetch(endpoint() + '/healthz', {
    signal: AbortSignal.timeout(15000),
    credentials: 'omit',
    cache: 'no-store',
    referrerPolicy: 'no-referrer',
    redirect: 'error',
  })
  if (!response.ok) throw new Error('service')
  const data = await response.json()
  if (data?.ok !== true || !['fake', 'live'].includes(data.providers)) throw new Error('service')
  return {
    fake: data.providers === 'fake',
    turnstile: data.turnstile === true,
    fixes: data.server_fix === true,
    anywhere: data.anywhere === true,
    accounts: data.accounts === true,
    over: data.out_of_checks === true,
  }
}
