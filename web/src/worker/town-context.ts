import { litLamp } from './town-lenses.ts'
import { area, intersect, type Hit } from './regions.ts'
import { classify, count, fringe, inputSide, islands, kinds, maxEdit, outline, type Region } from './town-masks.ts'

function evidence({ k, cells }: Pick<Region, 'k' | 'cells'>, scores: Float32Array) {
  let first = 0,
    second = 0,
    third = 0,
    sum = 0
  for (const i of cells) {
    const v = scores[k * count + i]
    sum += v
    if (v > first) {
      third = second
      second = first
      first = v
    } else if (v > second) {
      third = second
      second = v
    } else if (v > third) third = v
  }
  return { peak: (first + second + third) / 3, mean: sum / cells.length }
}

function check(view: Float32Array, length: number) {
  if (!(view instanceof Float32Array) || view.length !== length || view.some((p) => !(p >= 0 && p <= 1)))
    throw new Error('Invalid town probabilities')
}

const floor = 0.35
const maxMask = count * 0.14

// Keep distinct objects in the same group. For a large group, require
// agreement with both underlying maps at each cell. Removing a weak bridge
// can separate the shapes, but never makes either shape eligible to edit.
function contours(
  parent: Region,
  merged: Float32Array,
  patch: Float32Array,
  local: Float32Array,
  certain: boolean,
  labels: Uint8Array,
) {
  const { k, cells } = parent
  const n = cells.length
  if (n > maxMask) {
    for (const i of cells) {
      const j = k * count + i
      if (0.6 * merged[j] + 0.13 * patch[j] + 0.27 * local[j] >= 0.75) labels[i] = k
    }
  } else {
    let cut: number
    if (certain) cut = 0.68
    else if (n < 160) {
      // Keep narrow shapes together even with a faint tip. Only cells
      // above the original floor can enter this contour.
      const keep = Math.min(n, Math.max(6, Math.ceil(n * 0.82)))
      const sorted = cells.map((i) => merged[k * count + i]).sort((a, b) => b - a)
      cut = Math.min(0.75, sorted[keep - 1])
    } else {
      const { peak } = evidence(parent, merged)
      // Retain cells within 2.4 log odds of the best-supported part.
      cut = Math.max(floor, Math.min(0.95, peak / (peak + (1 - peak) * Math.exp(2.4))))
    }
    for (const i of cells) if (merged[k * count + i] >= cut) labels[i] = k
  }
  return islands(labels, cells).filter((c) => c.cells.length >= 5)
}

const grid = Array.from({ length: count }, (_, i) => i)

function leads(scores: number[], k: number, gap: number) {
  return scores.every((v, j) => j === k || scores[k] - v >= gap)
}

// The front of a crossing button or phone can look like a parking meter.
// Without a local outline require a distinct meter response *on this object*.
const meterGap = 0.125
function meterIdentity(cells: number[], maps: Float32Array) {
  const scores = kinds.map((_, k) => evidence({ k, cells }, maps).peak)
  return scores[2] >= 0.5 && leads(scores, 2, meterGap)
}

// The classifier reuses the scene encoder. Its five activation maps have
// no background channel. They can identify a familiar shape but they do
// not describe its boundary. Only the segmentation supplies that outline.
function recognise(hits: Hit[], merged: Float32Array, maps: Float32Array) {
  const peaks = kinds.map((_, k) => evidence({ k, cells: grid }, maps).peak)
  const peak = Math.max(...peaks)
  const kind = peaks.indexOf(peak)
  if (kind !== 1 && kind !== 2) return
  if (peak < (kind === 1 ? 0.5 : 0.6) || !leads(peaks, kind, kind === 1 ? 0.05 : meterGap)) return
  if (hits.some((hit) => hit.kind === kinds[kind])) return

  const occupied = new Uint8Array(count)
  const support = (cell: number) => maps[kind * count + cell] >= peak - 0.05
  let overlap = 4
  let match: Hit | undefined
  for (const hit of hits) {
    let votes = 0
    for (let i = 0; i < count; i++) {
      if (!hit.mask![i]) continue
      occupied[i] = 1
      if (support(i)) votes++
    }
    if (votes > overlap && (hit.kind === 'bin' || hit.kind === 'meter' || hit.kind === 'mailbox')) {
      overlap = votes
      match = hit
    }
  }
  if (match) {
    // Require stronger evidence to override an existing label. These
    // three objects share a tint, but disagreement rules out a fill.
    if (peak >= 0.6) {
      match.kind = kinds[kind]
      match.canErase = false
      delete match.fringe
    }
    return
  }

  const labels = new Uint8Array(count)
  for (let i = 0; i < count; i++) {
    if (occupied[i] || maps[kind * count + i] < peak - 0.1) continue
    if (Math.max(merged[count + i], merged[2 * count + i], merged[3 * count + i]) > floor) labels[i] = kind + 1
  }
  let best: Region | undefined
  for (const region of islands(labels)) {
    if (region.cells.length < 8 || region.cells.length > 0.4 * count) continue
    const votes = region.cells.filter(support).length
    if (votes > overlap) {
      best = region
      overlap = votes
    }
  }
  if (!best) return
  hits.push(outline(best, true, false))
}

type Candidate = {
  region: Region
  anchor: boolean
  strength: number
  rank: number
  agreement: boolean
  independent: boolean
  reviewOnly: boolean
  canErase: boolean
}

type Evidence = ReturnType<typeof evidence>

// For borderline objects require class support across the whole
// outline. An uncertain bin or tiny sign can only appear on its own.
function roadside(
  region: Region,
  main: Evidence,
  patch: Evidence,
  local: Evidence,
  support: number,
  scene: number,
  maps: Float32Array,
) {
  const { cells, k } = region
  if (cells.length < 11 || cells.length > maxMask) return
  if (k === 1) {
    if (main.peak < 0.5 || patch.peak < 0.9 || patch.mean < 0.7 || local.peak < 0.1) return
    const scores = kinds.map((_, channel) => evidence({ k: channel, cells }, maps).mean)
    if (scores[0] >= 0.25 && leads(scores, 0, 0.075))
      return { region, alone: true, alongside: false, score: scores[0] }
    return
  }
  if (k !== 4 && k !== 5) return
  const standalone =
    support >= 0.83 &&
    Math.min(main.peak, patch.peak) >= 0.9 &&
    Math.min(main.mean, patch.mean) >= 0.7 &&
    local.peak >= 0.5
  const companion =
    cells.length >= 24 && main.mean >= 0.5 && main.peak >= 0.6 && Math.min(patch.peak, local.peak) >= floor
  const distant =
    cells.length <= 160 &&
    scene >= 0.8 &&
    patch.peak >= 0.9 &&
    main.peak >= 0.7 &&
    Math.min(main.mean, patch.mean) >= 0.5
  const tinySign =
    k === 4 &&
    cells.length <= 32 &&
    scene >= 0.5 &&
    Math.min(main.peak, patch.peak) >= 0.6 &&
    local.peak >= 0.4 &&
    Math.min(main.mean, patch.mean) >= 0.4
  if (!standalone && !companion && !distant && !tinySign) return
  const scores = kinds.map((_, channel) => evidence({ k: channel, cells }, maps).mean)
  const score = scores[k - 1]
  const alone =
    (tinySign && score >= 0.4 && leads(scores, k - 1, 0.125)) ||
    (score >= 0.35 && ((standalone && leads(scores, k - 1, 0.075)) || (distant && leads(scores, k - 1, 0))))
  const alongside = companion && score >= 0.5 && leads(scores, k - 1, 0.15)
  if (alone || alongside) return { region, alone, alongside, score }
}

// The optional last plane marks patches where another container wins
// both locally and in the scene. Ignore incidental overlaps at the rim.
function competingContainer({ k, cells }: Region, recognition?: Float32Array) {
  return (
    k === 1 &&
    recognition?.length === (kinds.length + 1) * count &&
    evidence({ k: kinds.length, cells }, recognition).mean >= 0.35
  )
}

// A tight group can lose its smaller members when the local shape model
// recognises only the closest one. Check the space left beyond that core.
function separate(
  parent: Region,
  hits: Hit[],
  whole: Float32Array,
  patch: Float32Array,
  scene: Float32Array,
  merged: Float32Array,
  recognition?: Float32Array,
) {
  const { k, cells } = parent
  if (cells.length <= maxMask || (k !== 1 && k !== 4 && k !== 5) || scene[k - 1] < 0.7) return
  const known = hits.filter((hit) => hit.kind === kinds[k - 1] && cells.some((i) => hit.mask![i]))
  if (!known.length) return
  const labels = new Uint8Array(count)
  // Keep existing cores connected. Cutting them out first can turn an
  // otherwise continuous surface into spurious objects around its rim.
  for (const i of cells) if (merged[k * count + i] >= 0.65) labels[i] = k
  let best: Region | undefined
  let highest = 0.9
  for (const part of islands(labels, cells)) {
    if (part.cells.length < 11 || part.cells.length > maxMask) continue
    if (competingContainer(part, recognition)) continue
    if (known.some((hit) => part.cells.some((i) => hit.mask![i]))) continue
    if (known.some(({ box }) => intersect(part.box, box) > 0.25 * Math.min(area(part.box), area(box)))) continue
    const main = evidence(part, whole)
    const context = evidence(part, patch)
    if (Math.min(main.mean, context.mean) < 0.65 || Math.min(main.peak, context.peak) < 0.8) continue
    const score = 0.7 * main.peak + 0.2 * context.peak + 0.1 * scene[k - 1]
    if (score >= highest) {
      highest = score
      best = part
    }
  }
  return best
}

// A distant signal can be smaller than a single encoder patch. A weak
// segmentation needs strong local structure and corroborating context.
function smallSignal(
  whole: Float32Array,
  patch: Float32Array,
  local: Float32Array,
  scene: Float32Array,
  merged: Float32Array,
  maps: Float32Array,
  rgb: Float32Array,
) {
  if (scene[4] < 0.6 || !leads(Array.from(scene), 4, 0.2)) return
  const labels = classify(merged, 0.1)
  let best: Region | undefined
  let strength = 0.55
  for (const region of islands(labels)) {
    const { k, cells } = region
    if (k !== 5 || cells.length < 6 || cells.length > 48) continue
    const detail = evidence(region, local).peak
    if (detail < 0.5) continue
    const scores = kinds.map((_, k) => evidence({ k, cells }, maps).mean)
    if (scores[4] < 0.3 || !leads(scores, 4, 0.025)) continue
    const score =
      0.5 * detail + 0.2 * (evidence(region, whole).peak + evidence(region, patch).peak) + 0.1 * scene[4]
    if (score >= strength && litLamp(region, rgb)) {
      strength = score
      best = region
    }
  }
  if (best) return outline(best, true, false)
}

// One pass produces fused, context-only and local-only maps, plus class
// presence in the wider scene. An object can anchor its kind only after
// passing the area and shape checks itself.
export function contextual(
  whole: Float32Array,
  patch: Float32Array,
  local: Float32Array,
  scene: Float32Array,
  recognition?: Float32Array,
  rgb?: Float32Array,
) {
  for (const view of [whole, patch, local]) check(view, count * 6)
  check(scene, kinds.length)
  if (rgb !== undefined) check(rgb, 3 * inputSide ** 2)
  if (recognition !== undefined) {
    const hints = recognition.length === kinds.length * count ? kinds.length : kinds.length + 1
    check(recognition, hints * count)
  }
  const merged = whole.map((v, i) => 0.75 * v + 0.25 * patch[i])
  const parents = islands(classify(merged, floor)).filter((r) => r.cells.length >= 5)
  const cores = new Uint8Array(count)
  const best = new Float64Array(kinds.length + 1)
  const proposals: Candidate[] = []
  const uncertain: NonNullable<ReturnType<typeof roadside>>[] = []
  for (const parent of parents) {
    const { k } = parent
    const peak = evidence(parent, whole).peak
    const reviewOnly = parent.cells.length > maxMask
    const certain = !reviewOnly && peak >= 0.99 && evidence(parent, local).peak >= 0.99
    const children = contours(parent, merged, patch, local, certain, cores)
    for (const child of children) {
      const { cells, box } = child
      if (cells.length > 0.4 * count || competingContainer(child, recognition)) continue
      const main = evidence(child, whole)
      const context = evidence(child, patch)
      const detail = evidence(child, local)
      if (k === 3 && recognition && detail.peak < 0.4 && !meterIdentity(cells, recognition)) continue
      // Compute confidence on the component after cutting any weak bridges.
      const support = 0.7 * main.peak + 0.2 * context.peak + 0.1 * scene[k - 1]
      if (recognition) {
        const hint = roadside(child, main, context, detail, support, scene[k - 1], recognition)
        if (hint) uncertain.push(hint)
      }
      if (
        cells.length > maxMask &&
        (main.mean < 0.8 || context.mean < 0.6 || main.peak < 0.96 || scene[k - 1] < 0.6)
      )
        continue
      if (main.peak < 0.65 || main.mean < 0.4 || Math.max(context.mean, detail.mean) < 0.35) continue
      const anchor = support >= 0.87
      const independent = support >= 0.94 && Math.min(main.peak, context.peak) >= 0.9
      const strength = 0.55 * main.peak + 0.25 * context.peak + 0.1 * (main.mean + context.mean)
      const rank = strength + 0.05 * Math.log(Math.min(maxEdit * count, cells.length))
      if (anchor) best[k] = Math.max(best[k], rank)
      const agreement = Math.min(main.mean, context.mean, detail.mean) >= 0.8
      const canErase =
        anchor &&
        !reviewOnly &&
        children.length === 1 &&
        scene[k - 1] >= 0.8 &&
        cells.length >= 11 &&
        cells.length >= area(box) * count * 0.5 &&
        cells.length >= parent.cells.length * 0.72 &&
        main.peak >= 0.98 &&
        main.mean >= 0.86 &&
        context.mean >= 0.7 &&
        detail.mean >= 0.7
      proposals.push({ region: child, anchor, strength, rank, agreement, independent, reviewOnly, canErase })
    }
  }
  const hits: Hit[] = []
  const accepted = new Set<Region>()
  for (const { region, anchor, strength, rank, agreement, independent, reviewOnly, canErase } of proposals) {
    const { k, cells } = region
    if (!best[k]) continue
    // Secondary objects need their own substantial, well-supported core.
    const primary = anchor && rank === best[k]
    if (!primary && cells.length < 11) continue
    // A large nearby object has an advantage in the area-weighted ranking.
    // Let a distant object with two strong peaks through for review only.
    const distant = !primary && !agreement && (strength < 0.82 || rank < 0.9 * best[k])
    if (distant && !independent) continue
    const hit = outline(region, reviewOnly || distant, canErase && !distant)
    if (hit.canErase) hit.fringe = fringe(hit, whole, local)
    hits.push(hit)
    accepted.add(region)
  }
  // At most one extra outline per class. A review hint never anchors
  // another proposal or authorises either kind of automatic edit.
  const added = new Set<number>()
  for (const { region, alone, alongside } of uncertain.sort((a, b) => b.score - a.score)) {
    const { k } = region
    if (accepted.has(region) || added.has(k) || !(best[k] ? alongside : alone)) continue
    hits.push(outline(region, true, false))
    added.add(k)
  }
  for (const parent of parents) {
    if (!best[parent.k] || added.has(parent.k)) continue
    const extra = separate(parent, hits, whole, patch, scene, merged, recognition)
    if (extra) {
      hits.push(outline(extra, true, false))
      added.add(parent.k)
    }
  }
  if (recognition) {
    recognise(hits, merged, recognition)
    // Only recover an unresolved light. A signal outline that already
    // failed the ordinary checks must not get a second, weaker route in.
    if (rgb && !hits.length && !parents.some((r) => r.k === 5)) {
      const hint = smallSignal(whole, patch, local, scene, merged, recognition, rgb)
      if (hint) hits.push(hint)
    }
  }
  return hits.sort((a, b) => a.box[1] - b.box[1] || a.box[0] - b.box[0])
}
