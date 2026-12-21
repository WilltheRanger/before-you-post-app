import * as React from 'react'
import type { Band } from '@/components/brand/band'
import { getSample, type Sample } from './samples'
import { createStore, isRecord } from './store'

/*
  Accounts, in preview. No server holds them yet: the session, the list of accounts and the saved
  photos stay in this browser (localStorage, and IndexedDB for the photo files), no email is sent,
  and any six digits pass as the code. Screens that would mislead because of that say so in one
  quiet line while ACCOUNT_PREVIEW is true.

  What an account keeps, and the copy promises: the email, to log in, and the fixed copies the
  person chooses to save, until they delete them. Never an original, a location or the AI's guess.
*/
export const ACCOUNT_PREVIEW = true

export type Session = { email: string } | null

export type SavedPhoto = {
  id: string
  savedAt: number
  kind: Sample['mode']
  /** a sample saved from the demo flow; its fixed picture ships with the site */
  sample?: Exclude<Sample['id'], 'upload'>
  aspect: string
  /** the band of the fixed copy's own check, when it had one online */
  after?: Band
}

const SAMPLE_IDS = ['porch', 'pass', 'screenshot'] as const
const BANDS = ['block', 'town', 'far'] as const

const session = createStore<Session>('byp-session', null, (raw) =>
  isRecord(raw) && typeof raw.email === 'string' ? { email: raw.email } : null,
)
const accounts = createStore<string[]>('byp-accounts', [], (raw) =>
  Array.isArray(raw) ? raw.filter((e): e is string => typeof e === 'string') : [],
)
const library = createStore<Record<string, SavedPhoto[]>>('byp-saved', {}, (raw) => {
  if (!isRecord(raw)) return {}
  const out: Record<string, SavedPhoto[]> = {}
  for (const [email, list] of Object.entries(raw)) {
    if (!Array.isArray(list)) continue
    out[email] = list.filter(
      (p): p is SavedPhoto =>
        isRecord(p) &&
        typeof p.id === 'string' &&
        typeof p.savedAt === 'number' &&
        (p.kind === 'photo' || p.kind === 'screenshot') &&
        typeof p.aspect === 'string' &&
        (p.sample === undefined || (SAMPLE_IDS as readonly unknown[]).includes(p.sample)) &&
        (p.after === undefined || (BANDS as readonly unknown[]).includes(p.after)),
    )
  }
  return out
})

/* ---------- sign in ---------- */

export const normaliseEmail = (email: string) => email.trim().toLowerCase()
export const validEmail = (email: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email.trim())

const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))

/* The real server emails a code whether or not the address has an account, so the form never
   says which addresses have one. The preview sends nothing. */
export async function sendCode(email: string) {
  void email
  await pause(450)
}

/* 'new' means the code was right but no account uses the address yet: the person confirms they
   are 18 or older before one is made. */
export async function verifyCode(email: string, code: string): Promise<'ok' | 'new' | 'wrong'> {
  await pause(350)
  if (!/^\d{6}$/.test(code)) return 'wrong'
  const address = normaliseEmail(email)
  if (!accounts.read().includes(address)) return 'new'
  session.write({ email: address })
  return 'ok'
}

export function createAccount(email: string) {
  const address = normaliseEmail(email)
  accounts.write([...accounts.read().filter((e) => e !== address), address])
  session.write({ email: address })
}

export const logOut = () => session.write(null)

export async function deleteAccount() {
  const current = session.read()
  if (!current) return
  await deleteAllSaved()
  accounts.write(accounts.read().filter((e) => e !== current.email))
  session.write(null)
}

export const useSession = session.use

/* ---------- saved photos ---------- */

const EMPTY: SavedPhoto[] = []

export function useSaved(): SavedPhoto[] {
  const current = useSession()
  const all = library.use()
  return (current && all[current.email]) || EMPTY
}

function setList(change: (list: SavedPhoto[]) => SavedPhoto[]) {
  const current = session.read()
  if (!current) throw new Error('Log in first')
  const all = library.read()
  library.write({ ...all, [current.email]: change(all[current.email] ?? []) })
}

const newId = () =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`

/* Only a fixed copy is ever saved. A sample keeps a reference to its picture; the person's own
   fixed photo is stored as a file. */
export async function savePhoto(input: {
  kind: Sample['mode']
  aspect: string
  after?: Band
  sample?: Exclude<Sample['id'], 'upload'>
  file?: Blob
}): Promise<SavedPhoto> {
  const item: SavedPhoto = {
    id: newId(),
    savedAt: Date.now(),
    kind: input.kind,
    aspect: input.aspect,
    ...(input.sample ? { sample: input.sample } : {}),
    ...(input.after ? { after: input.after } : {}),
  }
  if (input.file) await files.put(item.id, input.file)
  setList((list) => [item, ...list])
  return item
}

export async function deleteSaved(id: string) {
  setList((list) => list.filter((p) => p.id !== id))
  await files.remove([id]).catch(() => {})
}

export async function deleteAllSaved() {
  const current = session.read()
  if (!current) return
  const ids = (library.read()[current.email] ?? []).map((p) => p.id)
  setList(() => [])
  await files.remove(ids).catch(() => {})
}

export const savedName = (p: SavedPhoto) => (p.sample ? getSample(p.sample).name : p.kind === 'screenshot' ? 'Your screenshot' : 'Your photo')

/* The picture to show: a sample's fixed photo from the site, or the saved file. A sample drawn in
   code (the ride screenshot) has no file, so this stays empty and the caller draws it. */
export function useSavedUrl(p: SavedPhoto | null | undefined): string | undefined {
  const fromSite = p?.sample ? getSample(p.sample).photo?.fixed : undefined
  const [url, setUrl] = React.useState<string>()
  const id = p && !p.sample ? p.id : null
  React.useEffect(() => {
    if (!id) return setUrl(undefined)
    let alive = true
    let made: string | undefined
    files
      .get(id)
      .then((blob) => {
        if (!alive || !blob) return
        made = URL.createObjectURL(blob)
        setUrl(made)
      })
      .catch(() => {})
    return () => {
      alive = false
      if (made) URL.revokeObjectURL(made)
    }
  }, [id])
  return fromSite ?? url
}

export async function savedFile(p: SavedPhoto): Promise<Blob | undefined> {
  if (p.sample) {
    const src = getSample(p.sample).photo?.fixed
    return src ? (await fetch(src)).blob() : undefined
  }
  return files.get(p.id)
}

/* ---------- the files, in IndexedDB ---------- */

const files = (() => {
  let opening: Promise<IDBDatabase> | null = null
  const db = () =>
    (opening ??= new Promise<IDBDatabase>((resolve, reject) => {
      const req = indexedDB.open('byp-saved-photos', 1)
      req.onupgradeneeded = () => req.result.createObjectStore('photos')
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => {
        opening = null
        reject(req.error)
      }
    }))
  const run = async <T>(mode: IDBTransactionMode, work: (store: IDBObjectStore) => IDBRequest<T> | void) => {
    const tx = (await db()).transaction('photos', mode)
    const req = work(tx.objectStore('photos'))
    return new Promise<T | undefined>((resolve, reject) => {
      tx.oncomplete = () => resolve(req ? req.result : undefined)
      tx.onerror = tx.onabort = () => reject(tx.error)
    })
  }
  return {
    put: (id: string, blob: Blob) => run('readwrite', (s) => s.put(blob, id)),
    get: (id: string) => run<Blob>('readonly', (s) => s.get(id) as IDBRequest<Blob>),
    remove: (ids: string[]) =>
      run('readwrite', (s) => {
        ids.forEach((id) => s.delete(id))
      }),
  }
})()
