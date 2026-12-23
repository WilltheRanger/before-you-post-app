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

const SAY: Record<number, string> = {
  400: 'Enter an email like name@example.com',
  401: 'That took too long. Log in again.',
  404: 'Accounts aren’t switched on yet. You can still fix photos without one.',
  405: 'Accounts aren’t switched on yet. You can still fix photos without one.',
  422: 'Enter an email like name@example.com',
  429: 'Too many tries. Wait an hour, then try again.',
}

async function ask(path: string, body: object, session?: string): Promise<Record<string, unknown>> {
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
  if (!res.ok) throw new LoginError(SAY[res.status] ?? 'Logging in isn’t working right now. Try again later.', res.status)
  const answer = await res.json().catch(() => null)
  if (typeof answer !== 'object' || answer === null) throw new LoginError('Logging in isn’t working right now. Try again later.')
  return answer
}

export const isProof = (v: Record<string, unknown>): v is Proof =>
  typeof v.session === 'string' && v.session !== '' && typeof v.ends === 'number' && v.ends * 1000 > Date.now()

function proof(answer: Record<string, unknown>): Proof {
  if (!isProof(answer)) throw new LoginError('Logging in isn’t working right now. Try again later.')
  return { session: answer.session, ends: answer.ends }
}

export async function askForCode(email: string) {
  const answer = await ask('/v1/login/code', { email })
  if (answer.sent !== true) throw new LoginError('We couldn’t send the code. Try again later.')
}

/* 'new': the code was right, and the person still has to say they're 18 or older. */
export async function tryCode(email: string, code: string): Promise<{ status: 'wrong' } | ({ status: 'ok' | 'new' } & Proof)> {
  const answer = await ask('/v1/login', { email, code })
  if (answer.status === 'wrong') return { status: 'wrong' }
  if (answer.status !== 'ok' && answer.status !== 'new') throw new LoginError('Logging in isn’t working right now. Try again later.')
  return { status: answer.status, ...proof(answer) }
}

/* Only after the person ticked the 18+ box. */
export const finishAccount = async (session: string) => proof(await ask('/v1/account', { age_18_plus: true }, session))

export async function removeAccount(session: string) {
  const answer = await ask('/v1/account/delete', {}, session)
  if (answer.deleted !== true) throw new LoginError('We couldn’t delete your account. Try again later.')
}
