import { area, hard, scene, suggestCrop, types, validBox, type Hit, type Box, type Kind } from './regions.ts'
import type { Copy } from './local.ts'
import { uncovered } from './recheck.ts'

export type Checks = { nano: boolean; geo: boolean; deep: boolean }
type Outcome = 'unknown' | 'passed' | 'failed' | 'demo' | 'local' | 'ineligible' | 'limited'
type Band = 'unknown' | 'far' | 'town' | 'block'
type Verdict = { state: 'unknown' | 'passed' | 'failed'; band: Band; hits: Hit[] }
export type Result = { copy: Copy; state: Outcome; crop: Box | null; band: Band; hits: Hit[] }
export type Remote = {
  fake: boolean
  check(copy: Copy, checks: Checks): Promise<unknown>
  edit(copy: Copy, checks: Checks, box: Box | null): Promise<Copy>
}
const unknown: Verdict = { state: 'unknown', band: 'unknown', hits: [] }
const isRecord = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v)

// Never forward server prose, OCR, coordinates, arbitrary kinds or even
// reason strings to the page. Check the pass criteria again on the phone.
export function verdict(raw: unknown, deep = false): Verdict {
  if (!isRecord(raw)) return unknown
  const { band, passed, reasons, clues, near_chance, hidden_data, checklist_hits, tested_against } = raw
  if (
    (band !== 'far' && band !== 'block' && band !== 'town') ||
    typeof passed !== 'boolean' ||
    !Array.isArray(reasons) ||
    !reasons.every((r) => typeof r === 'string') ||
    !Array.isArray(clues) ||
    clues.length > 80 ||
    !Array.isArray(hidden_data) ||
    !Array.isArray(checklist_hits) ||
    !checklist_hits.every((hit) => typeof hit === 'string') ||
    !isRecord(near_chance) ||
    typeof tested_against !== 'string' ||
    !['local', 'prescreen', 'search'].includes(tested_against)
  )
    return unknown
  const hits: Hit[] = []
  for (const item of clues) {
    if (
      !isRecord(item) ||
      typeof item.kind !== 'string' ||
      typeof item.warning_only !== 'boolean' ||
      (item.confirmed !== null && typeof item.confirmed !== 'boolean') ||
      (item.box !== null && !validBox(item.box))
    )
      return unknown
    // A newer server may name a kind this app doesn't know. That never counts as a pass,
    // and a failure still says where to look.
    const known = types.includes(item.kind as Kind)
    const kind = known ? (item.kind as Kind) : 'other'
    if (passed && (!known || hard(kind) || kind === 'instruction_text' || item.confirmed)) return unknown
    if (item.box) hits.push({ kind, box: item.box })
  }
  if (
    passed &&
    (band !== 'far' ||
      reasons.length ||
      hidden_data.length ||
      near_chance.town !== true ||
      near_chance.street !== true ||
      tested_against === 'local' ||
      (deep && tested_against !== 'search'))
  )
    return unknown
  return { state: passed ? 'passed' : 'failed', band, hits }
}

export function localResult(copy: Copy, state: Outcome = 'local'): Result {
  return { copy, state, band: 'unknown', hits: [], crop: suggestCrop(copy.remaining.map((hit) => hit.box)) }
}

function cropFor(hits: Hit[]) {
  if (!hits.length) return [0.075, 0.075, 0.925, 0.925] as Box
  return suggestCrop(hits.map((hit) => hit.box))
}

function result(copy: Copy, v: Verdict, fake: boolean): Result {
  if (v.state === 'unknown') return localResult(copy, 'unknown')
  const failed = v.state === 'failed' || copy.remaining.length > 0
  const hits = failed ? v.hits : []
  return {
    copy,
    state: fake ? 'demo' : failed ? 'failed' : 'passed',
    band: fake ? 'unknown' : v.band,
    hits,
    crop: failed ? cropFor([...copy.remaining, ...hits]) : null,
  }
}

// Match the editor's crop geometry before asking the server to do work.
// The server repeats the checks and applies any tighter deployment limits.
export function nanoTarget(boxes: Box[], image: Pick<ImageData, 'width' | 'height'>) {
  const { width: w, height: h } = image
  for (const box of boxes) {
    if (!validBox(box) || area(box) > 0.15) continue
    const [l, t, r, b] = box
    const dx = Math.round(w * r) - Math.round(w * l),
      dy = Math.round(h * b) - Math.round(h * t)
    if (!dx || !dy) continue
    const pad = Math.max(2, Math.round(Math.min(dx, dy) * 0.1))
    const a = Math.min(w, Math.round(w * r) + pad) - Math.max(0, Math.round(w * l) - pad)
    const z = Math.min(h, Math.round(h * b) + pad) - Math.max(0, Math.round(h * t) - pad)
    const side = Math.min(Math.max(96, 2 * Math.max(a, z)), w, h)
    if (a * z >= 16 && a * z <= 0.15 * w * h && Math.max(a, z) <= side && side ** 2 < 0.85 * w * h) return box
  }
  return null
}

// The remote half has no access to the original File. One pre-screen,
// at most one repair round, then exactly one final attack if bytes changed.
export async function loop(
  initial: Copy,
  options: Checks,
  remote: Remote,
  clean: (copy: Copy, hits: Hit[]) => Promise<Copy>,
  progress: (stage: number) => void,
): Promise<Result> {
  let fallback = localResult(initial, 'unknown')
  try {
    progress(5)
    const first = verdict(await remote.check(initial, { ...options, geo: false }), options.deep)
    if (first.state === 'unknown') return localResult(initial, 'unknown')
    if (first.state === 'failed' && first.hits.length) {
      fallback = { ...fallback, hits: first.hits, crop: cropFor([...initial.remaining, ...first.hits]) }
    }
    progress(6)
    const hits = first.state === 'failed' ? first.hits.filter((h) => !scene(h.kind)) : []
    let copy = hits.length ? await clean(initial, hits) : initial
    const filled = copy.changes.filter((c) => c.action === 'filled')
    const target = options.nano
      ? nanoTarget(
          [...hits, ...filled].map((c) => c.box),
          copy.image,
        )
      : null
    const nano = options.nano && !!target
    if (options.geo || nano) copy = await remote.edit(copy, { ...options, nano }, nano ? target : null)
    progress(7)
    const last = copy.jpeg === initial.jpeg ? first : verdict(await remote.check(copy, options), options.deep)
    if (last.state === 'unknown') return fallback
    if (copy.jpeg !== initial.jpeg && first.state === 'failed') {
      // The second reader may miss an address it caught on the first pass.
      // A perturbation or a different edit is no evidence of removal.
      const untouched = uncovered(
        hits.filter((h) => hard(h.kind)),
        copy.changes.slice(initial.changes.length),
      )
      if (untouched.length)
        return result(
          copy,
          { ...last, state: 'failed', band: 'unknown', hits: [...untouched, ...last.hits] },
          remote.fake,
        )
    }
    return result(copy, last, remote.fake)
  } catch (error) {
    const reason = error instanceof Error ? error.message : ''
    return {
      ...fallback,
      state: reason === 'limited' ? 'limited' : reason === 'ineligible' ? 'ineligible' : 'unknown',
    }
  }
}
