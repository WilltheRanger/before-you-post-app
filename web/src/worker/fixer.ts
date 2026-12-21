import { gps } from 'exifr'
import { decode, crop } from './canvas.ts'
import { plainExport } from './export.ts'
import { loadVision } from './vision.ts'
import { clean, local, touchUp, type Copy } from './local.ts'
import { canFill } from '../lib/selection.ts'
import { consistent } from './pixels.ts'
import { paintBuffer, residual, review, uncovered } from './recheck.ts'
import { hard, permittedPosition, unique, type Live, type Position, type Box, type Hit } from './regions.ts'
import { combine, maskFor } from './repair.ts'
import { localResult, loop, type Remote, type Result } from './loop.ts'
import { capabilities, editForm, formFor, submit } from './transport.ts'
import type { Action, Check, Message, RequestMessage, Start } from './protocol.ts'

const send = (message: Message) => postMessage(message)
const progress = (stage: number) => send({ type: 'progress', stage })
let answer: ((value: Live | string | null) => void) | undefined

function access(request: 'position' | 'token') {
  return new Promise<Live | string | null>((resolve) => {
    // Long enough to read and answer a permission prompt: an early give-up drops the whole check.
    const timeout = setTimeout(() => {
      answer = undefined
      resolve(null)
    }, 90000)
    answer = (value) => {
      clearTimeout(timeout)
      answer = undefined
      resolve(value)
    }
    send({ type: 'access', request })
  })
}

// Each worker owns a single original and is terminated on reset/navigation.
// GPS, OCR, model replies and the unredacted pixels never enter app state.
async function start(input: Start) {
  if (input.adult !== true) throw new Error('consent')
  progress(1)
  const { base, options, camera } = input
  let source = await decode(input.file)
  const originalPosition: Position | null = (await gps(input.file).catch(() => null)) ?? null
  const vision = await loadVision(base)
  let current = localResult(await local(vision, source, options, base, progress))
  let previous: Result | undefined
  let cropped = false,
    checks = 0
  function publish(result: Result) {
    current = result
    const { copy } = result
    const changes = review(copy.changes, [...copy.remaining, ...result.hits])
    send({
      type: 'result',
      jpeg: copy.jpeg,
      width: source.width,
      height: source.height,
      changes,
      status: result.state,
      band: result.band,
      crop: cropped ? null : result.crop,
      neural: copy.neural,
      cropped,
      submitted: checks > 0,
      canUndo: !!previous,
      canCheck: checks === 0 && (camera || !!originalPosition),
    })
  }
  publish(current)

  async function position() {
    const live = await access('position')
    const point = live && typeof live === 'object' ? permittedPosition(live, originalPosition, camera) : null
    if (!point) throw new Error('ineligible')
    return point
  }

  async function verifyEdit(copy: Copy, jpeg: Blob, box: Box | null, geo: boolean) {
    const { width: w, height: h } = source
    if (!(await plainExport(jpeg, w, h))) throw new Error('image')
    const image = await decode(jpeg)
    const allowed = box ? maskFor(w, h, [{ kind: 'other', box }], true) : new Uint8Array(w * h)
    const mask = combine(copy.mask, allowed)
    const before = await decode(copy.jpeg)
    if (
      image.width !== w ||
      image.height !== h ||
      !consistent(before.data, image.data, w, h, allowed, geo) ||
      !consistent(source.data, image.data, w, h, mask, geo)
    )
      throw new Error('scene')
    const evidence = await vision.scan(image, true)
    const replacements = box ? uncovered(copy.replacements, [{ box }]) : copy.replacements
    const remaining = unique([
      ...residual(evidence, replacements, true, options.notice),
      ...uncovered(copy.remaining, box ? [{ box }] : []),
    ])
    const changes = copy.changes.slice()
    if (box)
      changes.push({ kind: copy.changes.find((c) => c.box === box)?.kind ?? 'other', box, action: 'filled' })
    // Preserve the exact bytes the trap evaluated. No further notice, noise,
    // resizing or quality change is allowed after this point.
    const working = box ? new ImageData(paintBuffer(copy.image.data, image.data, w, h, box), w, h) : copy.image
    return { ...copy, jpeg, image: working, mask, remaining, evidence, changes, replacements }
  }

  async function check(request: Check) {
    if (!request.consent || ((request.options.nano || request.options.geo) && !request.editConsent))
      throw new Error('consent')
    if (checks > 0) throw new Error('limited')
    const initial = current.copy
    if (!camera && !originalPosition) {
      publish(localResult(initial, 'ineligible'))
      return
    }
    progress(5)
    const config = await capabilities()
    if (
      (request.options.geo && !config.geo) ||
      (request.options.nano && !config.nano) ||
      (request.options.deep && !config.deep)
    )
      throw new Error('unavailable')

    async function token() {
      if (!config.turnstile) return null
      const value = await access('token')
      if (typeof value !== 'string' || !value) throw new Error('verification')
      return value
    }
    const remote: Remote = {
      fake: config.fake,
      async check(copy, flags) {
        if (checks >= 2) throw new Error('limited')
        const proof = await token()
        const point = await position()
        const form = formFor(copy, point, flags, options.notice)
        checks++
        const response = await submit('check', form, proof)
        return response.json()
      },
      async edit(copy, flags, box) {
        const response = await submit('enhance', editForm(copy, flags, box), await token())
        return verifyEdit(copy, await response.blob(), box, flags.geo)
      },
    }
    const strengthen = (copy: Copy, hits: Hit[]) => clean(vision, source, copy, hits, options, base, true)
    // A stand-in number can still be read, and the checker must treat that
    // as a leak. Blank even digits the second OCR pass happened to miss.
    const risky = unique([
      ...initial.replacements.filter((h) => hard(h.kind)),
      ...residual(initial.evidence, initial.replacements, true, options.notice).filter((h) => hard(h.kind)),
    ])
    const ready = await strengthen(initial, risky)
    const blocking = ready.remaining.some(
      (h) => hard(h.kind) || h.kind === 'qr_code' || h.kind === 'boarding_pass',
    )
    if (blocking) {
      publish(localResult(ready, 'failed'))
      return
    }
    publish(
      await loop(ready, request.options, remote, strengthen, (n) => {
        if (n !== 5) progress(n)
      }),
    )
  }

  return async (request: Action) => {
    if (request.type === 'check') {
      previous = undefined
      try {
        await check(request)
      } catch {
        publish(localResult(current.copy, 'unknown'))
      }
    } else if (request.type === 'undo' && previous) {
      const saved = previous
      previous = undefined
      publish(saved)
    } else if (request.type === 'touchUp' && canFill(request.box)) {
      try {
        const copy = await touchUp(vision, source, current.copy, request.box, options, base, progress)
        // Untouched online findings remain visible after a manual edit.
        // Keep the old verdict only on the exact bytes available to Undo.
        copy.remaining = unique([...copy.remaining, ...uncovered(current.hits, [request])])
        previous = current
        publish(localResult(copy))
      } catch {
        send({ type: 'unchanged' })
      }
    } else if (request.type === 'crop' && !cropped && current.crop) {
      // This is a new local copy. An older band cannot follow a crop.
      progress(1)
      try {
        const smaller = crop(current.copy.image, current.crop)
        const copy = await local(vision, smaller, { ...options, standIns: false }, base, progress)
        source = smaller
        cropped = true
        previous = undefined
        publish(localResult(copy))
      } catch {
        send({ type: 'unchanged' })
      }
    } else send({ type: 'unchanged' })
  }
}

let run: Awaited<ReturnType<typeof start>> | undefined,
  busy = false
self.onmessage = async ({ data }: MessageEvent<RequestMessage>) => {
  if (data.type === 'access') {
    answer?.(data.value)
    return
  }
  if (busy) return
  busy = true
  try {
    if (data.type === 'start' && !run) run = await start(data)
    else if (data.type !== 'start' && run) await run(data)
  } catch (error) {
    const reason = error instanceof Error ? error.message : ''
    send({
      type: 'error',
      reason: reason === 'scene' || reason === 'size' || reason === 'consent' ? reason : 'process',
    })
  } finally {
    busy = false
  }
}
