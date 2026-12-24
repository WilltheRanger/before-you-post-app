import * as React from 'react'
import type { Band } from '@/components/brand/band'
import { askForCode, finishAccount, isProof, LoginError, removeAccount, tryCode, type Proof } from './login'
import { getSample, type Sample } from './samples'
import { configured } from './server'
import { createStore, isRecord } from './store'

/*
  Accounts. The check server emails the codes and keeps the accounts (lib/login.ts): the email, to log in,
  until the person deletes it. The fixed copies they save stay in this browser (localStorage, and IndexedDB
  for the photo files) and are never sent. Never an original, a location or the AI's guess.

  Built without a server there is nobody to email a code: then ACCOUNT_PREVIEW is true, any six digits
  pass, nothing leaves the browser, and the screens that would mislead because of that say so.
*/
export const ACCOUNT_PREVIEW = !configured

export type Session = ({ email: string } & Partial<Proof>) | null

export type SavedPhoto = {
  id: string
  savedAt: number
  kind: Sample['mode']
  /** a sample saved from the demo flow; its fixed picture ships with the site */
  sample?: Exclude<Sample['id'], 'upload'>
  aspect: string
  /** the band of the fixed copy's own check, when it had one online */
  after?: Band
  /** it still gave the place away when it was saved */
  still?: true
}

const SAMPLE_IDS = ['porch', 'pass', 'screenshot'] as const
const BANDS = ['block', 'town', 'far'] as const

const session = createStore<Session>('byp-session', null, (raw) => {
  if (!isRecord(raw) || typeof raw.email !== 'string') return null
  if (ACCOUNT_PREVIEW) return { email: raw.email }
  // one from the preview, or one that ended: log in again
  const { email } = raw
  return isProof(raw) ? { email, session: raw.session, ends: raw.ends } : null
})
// the preview's list of accounts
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
        (p.after === undefined || (BANDS as readonly unknown[]).includes(p.after)) &&
        (p.still === undefined || p.still === true),
    )
  }
  return out
})

/* The login, for as long as it lasts: one that ran out in an open tab is none, so the person can log in again. */
const lasting = (s: Session) => (s && (ACCOUNT_PREVIEW || isProof(s)) ? s : null)
export const currentSession = () => lasting(session.read())
export const useSession = () => lasting(session.use())

const RUN_OUT = 'Your login has run out. Log in again.'

/* ---------- sign in ---------- */

export const normaliseEmail = (email: string) => email.trim().toLowerCase()
export const validEmail = (email: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email.trim())

const pause = (ms: number) => new Promise((r) => setTimeout(r, ms))

// The code was right, but the person hasn't said they are 18 or older yet. Kept for this visit only.
let unfinished: ({ email: string; code: string } & Proof) | null = null

/* A code is emailed whether or not the address has an account, so the form never says which addresses
   have one. The preview sends nothing. */
export async function sendCode(email: string) {
  if (ACCOUNT_PREVIEW) return pause(450)
  await askForCode(normaliseEmail(email))
}

/* 'new' means the code was right but the address has no account yet: the person confirms they
   are 18 or older before one is made. */
export async function verifyCode(email: string, code: string): Promise<'ok' | 'new' | 'wrong'> {
  const address = normaliseEmail(email)
  if (!/^\d{6}$/.test(code)) return 'wrong'
  if (ACCOUNT_PREVIEW) {
    await pause(350)
    if (!accounts.read().includes(address)) return 'new'
    session.write({ email: address })
    return 'ok'
  }
  // a code works once: when only the step after it failed, it isn't sent again
  if (unfinished?.email === address && unfinished.code === code && isProof(unfinished)) return 'new'
  const answer = await tryCode(address, code)
  if (answer.status === 'wrong') return 'wrong'
  const { status, ...proof } = answer
  if (status === 'new') unfinished = { email: address, code, ...proof }
  else session.write({ email: address, ...proof })
  return status
}

/* Only after the 18+ box was ticked. */
export async function createAccount(email: string) {
  const address = normaliseEmail(email)
  if (ACCOUNT_PREVIEW) {
    accounts.write([...accounts.read().filter((e) => e !== address), address])
    session.write({ email: address })
    return
  }
  if (unfinished?.email !== address) throw new LoginError('That took too long. Log in again.')
  session.write({ email: address, ...(await finishAccount(unfinished.session)) })
  unfinished = null
}

export const logOut = () => session.write(null)

export async function deleteAccount() {
  const current = currentSession()
  if (!current) throw new LoginError(RUN_OUT)
  // the server first: if it can't, the person still has their account and their photos
  if (!ACCOUNT_PREVIEW)
    await removeAccount(current.session ?? '').catch((e: unknown) => {
      if (!(e instanceof LoginError && e.status === 401)) throw e
      logOut() // the server doesn't take this login any more
      throw new LoginError(RUN_OUT)
    })
  await deleteAllSaved().catch(() => {
    throw new LoginError('Your account is gone, but we couldn’t delete the photos in this browser. Try again.')
  })
  accounts.write(accounts.read().filter((e) => e !== current.email))
  session.write(null)
}

/* ---------- saved photos ---------- */

const EMPTY: SavedPhoto[] = []

export function useSaved(): SavedPhoto[] {
  const current = useSession()
  const all = library.use()
  return (current && all[current.email]) || EMPTY
}

function mine(): SavedPhoto[] {
  const current = currentSession()
  return (current && library.read()[current.email]) || EMPTY
}

function setList(change: (list: SavedPhoto[]) => SavedPhoto[]) {
  const current = currentSession()
  if (!current) throw new LoginError(RUN_OUT)
  const { [current.email]: mine = [], ...others } = library.read()
  const list = change(mine)
  // no photos, no entry: the address isn't kept once its photos or the account are deleted
  return library.write(list.length ? { ...others, [current.email]: list } : others)
}

const newId = () =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`

/* Only a fixed copy is ever saved. A sample keeps a reference to its picture; the person's own
   fixed photo is stored as a file. */
export async function savePhoto(input: {
  kind: Sample['mode']
  aspect: string
  after?: Band
  still?: boolean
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
    ...(input.still ? { still: true } : {}),
  }
  // The file first: another tab looks for it as soon as the list has the photo. Saved means both are kept.
  if (input.file) await files.put(item.id, input.file)
  try {
    if (!setList((list) => [item, ...list])) throw new Error('storage')
  } catch (e) {
    await remove([item])
    throw e
  }
  return item
}

/* The files go first: a photo whose file can't be deleted stays in the list, where it can be tried again. */
async function remove(photos: SavedPhoto[]) {
  const own = photos.filter((p) => !p.sample).map((p) => p.id) // a sample has no file here
  if (own.length) await files.remove(own)
  setList((list) => list.filter((p) => !photos.some((gone) => gone.id === p.id)))
}

export const deleteSaved = (id: string) => remove(mine().filter((p) => p.id === id))
export const deleteAllSaved = () => remove(mine())

export const savedName = (p: SavedPhoto) => (p.sample ? getSample(p.sample).name : p.kind === 'screenshot' ? 'Your screenshot' : 'Your photo')
/** What its file is called when it leaves: the name it came in with, which only says fixed where something was. */
export const savedFileName = (p: SavedPhoto, file?: Blob | null) =>
  file instanceof File ? file.name : p.sample === 'pass' || p.sample === 'porch' ? 'fixed-photo.webp' : 'fixed-photo.jpg'

/* The saved files on the page. Each is read once and has one address, however many places show it: the wall, the row
   of small ones, the large photo. So the next photo is there as soon as it is asked for. The last place to go
   releases the address. */
type Shown = { places: Set<() => void>; url?: string | null }
const shown = new Map<string, Shown>()

/** `place` hears when the picture can be shown. Returns what to call once it no longer is. */
export function showFile(id: string, place: () => void) {
  const photo: Shown = shown.get(id) ?? { places: new Set() }
  photo.places.add(place)
  // one that couldn't be read is tried again
  if (!shown.has(id) || photo.url === null) {
    shown.set(id, photo)
    void files
      .get(id)
      .catch(() => undefined)
      .then((blob) => {
        if (photo.url || !photo.places.size) return
        photo.url = blob ? URL.createObjectURL(blob) : null
        photo.places.forEach((tell) => tell())
      })
  }
  return () => {
    photo.places.delete(place)
    if (photo.places.size) return
    shown.delete(id)
    if (photo.url) URL.revokeObjectURL(photo.url)
  }
}

export const shownUrl = (id: string) => shown.get(id)?.url

/* The picture to show: a sample's fixed photo from the site, or the saved file; null when this browser doesn't
   have that file any more. A sample drawn in code (the ride screenshot) has none, so this stays empty and the
   caller draws it. */
export function useSavedUrl(p: SavedPhoto | null | undefined): string | null | undefined {
  const fromSite = p?.sample ? getSample(p.sample).photo?.fixed : undefined
  const id = p && !p.sample ? p.id : null
  const url = React.useSyncExternalStore(
    React.useCallback((place: () => void) => (id ? showFile(id, place) : () => {}), [id]),
    () => (id ? shownUrl(id) : undefined),
    () => undefined,
  )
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

/* A photo is kept as its bytes: in a private window Safari can't keep a file (WebKit bug 156347). The ones saved
   before are files. */
type Kept = { bytes: ArrayBuffer; type: string; name?: string }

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
    const begin = async () => (await db()).transaction('photos', mode)
    const tx = await begin().catch(() => {
      opening = null // the browser may have closed the store since: opened again, it takes the next one
      return begin()
    })
    const req = work(tx.objectStore('photos'))
    return new Promise<T | undefined>((resolve, reject) => {
      tx.oncomplete = () => resolve(req ? req.result : undefined)
      tx.onerror = tx.onabort = () => reject(tx.error)
    })
  }
  return {
    put: async (id: string, file: Blob) => {
      const kept: Kept = { bytes: await file.arrayBuffer(), type: file.type, ...(file instanceof File ? { name: file.name } : {}) }
      return run('readwrite', (s) => s.put(kept, id))
    },
    get: async (id: string) => {
      const kept = await run<Kept | Blob>('readonly', (s) => s.get(id) as IDBRequest<Kept | Blob>)
      if (!kept || kept instanceof Blob) return kept
      const { bytes, type, name } = kept
      return name ? new File([bytes], name, { type }) : new Blob([bytes], { type })
    },
    remove: (ids: string[]) =>
      run('readwrite', (s) => {
        ids.forEach((id) => s.delete(id))
      }),
  }
})()
