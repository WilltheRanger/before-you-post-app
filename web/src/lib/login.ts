import { endpoint } from './server.ts'

/*
  Logging in, on the check server (docs/api.md). It has the codes emailed and keeps the accounts; the app
  holds a session, which is a signed note with a random id in it. Nothing here goes anywhere else.
*/

export type Proof = { session: string; ends: number } // ends: seconds since 1970

export class LoginError extends Error {
  readonly status: number
  constructor(message: string, status = 0) {
    super(message)
    this.status = status
  }
}

const CANT_LOG_IN = 'Logging in isn’t working. Try again later.'
const CANT_DELETE = 'We couldn’t delete your account. Try again later.'
const SAY: Record<number, string> = {
  400: 'Enter an email like name@example.com',
  401: 'That took too long. Log in again.',
  404: 'Accounts aren’t switched on yet. You can still fix photos without one.',
  405: 'Accounts aren’t switched on yet. You can still fix photos without one.',
  422: 'Enter an email like name@example.com',
  429: 'Too many tries. Wait an hour, then try again.',
}

async function ask(path: string, body: object, session?: string, otherwise = CANT_LOG_IN): Promise<Record<string, unknown>> {
  let res: Response
  try {
    res = await fetch(endpoint() + path, {
      method: 'POST',
      body: JSON.stringify(body),
      headers: { 'Content-Type': 'application/json', ...(session ? { Authorization: `Bearer ${session}` } : {}) },
      signal: AbortSignal.timeout(30000),
      credentials: 'omit',
      cache: 'no-store',
      referrerPolicy: 'no-referrer',
      redirect: 'error',
    })
  } catch {
    throw new LoginError('We couldn’t reach the server. Check your connection and try again.')
  }
  if (!res.ok) throw new LoginError(SAY[res.status] ?? otherwise, res.status)
  const answer = await res.json().catch(() => null)
  if (typeof answer !== 'object' || answer === null) throw new LoginError(otherwise)
  return answer
}

export const isProof = (v: Record<string, unknown>): v is Proof =>
  typeof v.session === 'string' && v.session !== '' && typeof v.ends === 'number' && v.ends * 1000 > Date.now()

function proof(answer: Record<string, unknown>): Proof {
  if (!isProof(answer)) throw new LoginError(CANT_LOG_IN)
  return { session: answer.session, ends: answer.ends }
}

export const ASKED = 'byp-asked' // where the form keeps the email and the time, for a page that is loaded again
let last = { email: '', at: 0 }
try {
  last = { ...last, ...JSON.parse(sessionStorage.getItem(ASKED) ?? '{}') }
} catch {
  // blocked: it only knows what this page has asked for
}

export async function askForCode(email: string) {
  const answer = await ask('/v1/login/code', { email }).catch((e: LoginError) => {
    // the accounts service emails one address a code a minute
    const soon = e.status === 429 && email === last.email && Date.now() - last.at < 60_000
    throw soon ? new LoginError('Wait a minute, then ask for a new code.', 429) : e
  })
  if (answer.sent !== true) throw new LoginError('We couldn’t send the code. Try again later.')
  last = { email, at: Date.now() }
}

/* 'new': the code was right, and the person still has to say they're 18 or older. */
export async function tryCode(email: string, code: string): Promise<{ status: 'wrong' } | ({ status: 'ok' | 'new' } & Proof)> {
  const answer = await ask('/v1/login', { email, code })
  if (answer.status === 'wrong') return { status: 'wrong' }
  if (answer.status !== 'ok' && answer.status !== 'new') throw new LoginError(CANT_LOG_IN)
  return { status: answer.status, ...proof(answer) }
}

/* Only after the person ticked the 18+ box. */
export const finishAccount = async (session: string) => proof(await ask('/v1/account', { age_18_plus: true }, session))

export async function removeAccount(session: string) {
  const answer = await ask('/v1/account/delete', {}, session, CANT_DELETE)
  if (answer.deleted !== true) throw new LoginError(CANT_DELETE)
}
