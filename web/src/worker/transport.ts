import { residual } from './recheck.ts'
import { validBox, type Position, type Box } from './regions.ts'
import type { Copy } from './local.ts'
import type { Checks } from './loop.ts'

export const configured = import.meta.env?.VITE_API_BASE_URL?.trim() || ''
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
  fake: boolean
  nano: boolean
  geo: boolean
  turnstile: boolean
  deep: boolean
  serverFix: boolean
}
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
    nano: data.nano === true,
    geo: data.geo === true,
    turnstile: data.turnstile === true,
    deep: data.deep === true,
    serverFix: data.server_fix === true,
  }
}

function formWithCopy(copy: Copy) {
  if (copy.jpeg.type !== 'image/jpeg' || !copy.jpeg.size || copy.jpeg.size > 15 * 1024 * 1024)
    throw new Error('image')
  const form = new FormData()
  form.set('image', copy.jpeg, 'copy.jpg')
  form.set('age_18_plus', 'true')
  form.set('consent', 'true')
  return form
}

export function formFor(copy: Copy, position: Position, options: Checks, notice = false) {
  if (!position) throw new Error('ineligible')
  const form = formWithCopy(copy)
  const texts = residual(copy.evidence, copy.replacements, true, notice).flatMap((h) =>
    h.text && h.kind !== 'qr_code' && h.kind !== 'boarding_pass' ? [h.text] : [],
  )
  // The server rejects evidence beyond these bounds. Never truncate it to pass.
  if (texts.length > 60 || texts.some((t) => t.length > 120)) throw new Error('evidence')
  form.set('ocr_texts', JSON.stringify(texts))
  form.set('lat', String(position.latitude))
  form.set('lon', String(position.longitude))
  form.set('mode', 'photo')
  form.set('geo', String(options.geo))
  form.set('deep', String(options.deep))
  return form
}

export function editForm(copy: Copy, options: Checks, box: Box | null) {
  const form = formWithCopy(copy)
  form.set('consent_edit', 'true')
  form.set('nano', String(options.nano))
  form.set('geo', String(options.geo))
  if (options.nano) {
    if (!validBox(box)) throw new Error('target')
    form.set('box', JSON.stringify(box))
  }
  return form
}

export async function submit(path: 'check' | 'enhance', form: FormData, token: string | null) {
  if (token) form.set('turnstile_token', token)
  const response = await fetch(endpoint() + '/v1/' + path, {
    method: 'POST',
    body: form,
    signal: AbortSignal.timeout(120000),
    cache: 'no-store',
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    redirect: 'error',
  })
  if (response.status === 429) throw new Error('limited')
  if (!response.ok) throw new Error('service')
  return response
}
