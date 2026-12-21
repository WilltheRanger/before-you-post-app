import { decode, encode } from './canvas.ts'
import { repair, combine, type Preferences } from './repair.ts'
import { consistent } from './pixels.ts'
import { residual, uncovered } from './recheck.ts'
import { protectFixtures } from './fixtures.ts'
import { alternateNotice } from './notice.ts'
import { unique, type Hit, type Change, type Box, type Point } from './regions.ts'
import type { Vision } from './vision.ts'

export type Copy = {
  image: ImageData
  jpeg: Blob
  changes: Change[]
  replacements: Hit[]
  remaining: Hit[]
  evidence: Hit[]
  mask: Uint8Array
  neural: boolean
}

export async function inspect(
  vision: Vision,
  source: ImageData,
  edited: ImageData,
  edits: Pick<Copy, 'changes' | 'replacements' | 'mask' | 'neural'>,
  options: Preferences,
  online: boolean,
  noticeAt?: Point,
) {
  const jpeg = await encode(edited, options.notice, edits.mask, noticeAt)
  const saved = await decode(jpeg)
  if (!consistent(source.data, saved.data, source.width, source.height, edits.mask)) throw new Error('scene')
  const evidence = await vision.scan(saved, true)
  const remaining = residual(evidence, edits.replacements, online, options.notice)
  return { ...edits, image: edited, jpeg, evidence, remaining }
}

// One retry, even if the second zoom sees more text. Never discard a warning
// simply because it was too large to fill quietly on the first attempt.
export async function clean(
  vision: Vision,
  source: ImageData,
  copy: Copy,
  hits: Hit[],
  options: Preferences,
  base: string,
  online: boolean,
) {
  if (!hits.length) return copy
  const retry = protectFixtures(source, hits, [...copy.changes, ...copy.remaining])
  const next = await repair(copy.image, retry, [], options, base, true, copy.changes)
  if (!next.changes.length) return copy
  const edits = {
    mask: combine(copy.mask, next.mask),
    changes: copy.changes.concat(next.changes),
    replacements: uncovered(copy.replacements, next.changes),
    neural: copy.neural || next.neural,
  }
  if (!consistent(source.data, next.image.data, source.width, source.height, edits.mask)) return copy
  const checked = await inspect(vision, source, next.image, edits, options, online)
  checked.remaining = unique([...checked.remaining, ...uncovered(copy.remaining, next.changes), ...next.skipped])
  return checked
}

export async function local(
  vision: Vision,
  source: ImageData,
  options: Preferences,
  base: string,
  progress: (n: number) => void,
) {
  const text = await vision.scan(source, !!options.zoomFirst)
  progress(2)
  const town = options.town ? await vision.town(source) : []
  progress(3)
  const repaired = await repair(source, protectFixtures(source, text, town), town, options, base)
  progress(4)
  const { changes, mask, replacements, neural } = repaired
  const checked = await inspect(
    vision,
    source,
    repaired.image,
    { changes, mask: options.notice ? mask.slice() : mask, replacements, neural },
    options,
    false,
  )
  const retry = checked.remaining
  checked.remaining = unique([...retry, ...repaired.skipped])
  if (options.notice && !repaired.skipped.length) {
    const at = alternateNotice(source.width, source.height, retry, [...text, ...town, ...changes])
    if (at) {
      // Expose the entire corner and recheck the actual export. Retain
      // every warning from that check, including any newly visible number.
      return inspect(vision, source, repaired.image, { changes, mask, replacements, neural }, options, false, at)
    }
  }
  return clean(vision, source, checked, retry, options, base, false)
}

export async function touchUp(
  vision: Vision,
  source: ImageData,
  copy: Copy,
  box: Box,
  options: Preferences,
  base: string,
  progress: (n: number) => void,
) {
  progress(3)
  const patch = await repair(copy.image, [{ kind: 'selection', box }], [], { ...options, standIns: false }, base)
  if (!patch.changes.length) throw new Error('selection')
  const edits = {
    mask: combine(copy.mask, patch.mask),
    changes: uncovered(copy.changes, patch.changes).concat(patch.changes),
    replacements: uncovered(copy.replacements, patch.changes),
    neural: copy.neural || patch.neural,
  }
  progress(4)
  const checked = await inspect(vision, source, patch.image, edits, options, false)
  checked.remaining = unique([...checked.remaining, ...uncovered(copy.remaining, patch.changes)])
  return checked
}
