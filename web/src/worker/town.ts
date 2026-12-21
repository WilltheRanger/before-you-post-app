import { area, intersect, type Box, type Hit } from './regions.ts'
import { quietBackground, recolour } from './town-paint.ts'

// The segmenter emits six 64x64 planes. Only a connected, high-confidence
// component may drive a colour change, never its entire bounding rectangle.
const side = 64,
  count = side * side
const kinds = ['bin', 'mailbox', 'meter', 'sign', 'signal'] as const
const confidence = 0.84
export const townWindows: Box[] = [
  [0, 0, 0.75, 0.75],
  [0.25, 0, 1, 0.75],
  [0, 0.25, 0.75, 1],
  [0.25, 0.25, 1, 1],
]

// Check a second scale before thresholding. Anchor each class to the
// full-frame context, so a crop cannot introduce a new object on its own.
// Project scores onto one grid before extracting connected components.
function zoomScores(windows: Float32Array[]) {
  const out = new Float32Array(count * 6)
  for (const [i, tile] of windows.entries()) {
    const [l, t, r, b] = townWindows[i]
    for (let y = t * side; y < b * side; y++)
      for (let x = l * side; x < r * side; x++) {
        const u = Math.floor((x + 0.5 - l * side) / (r - l)),
          v = Math.floor((y + 0.5 - t * side) / (b - t))
        for (let k = 1; k <= 5; k++) {
          const j = k * count + y * side + x
          const zoom = tile[k * count + v * side + u]
          out[j] = Math.max(out[j], zoom)
        }
      }
  }
  return out
}

// Max fills one cell beyond the core. At the next cell, include a narrow
// protrusion only where the original view or both views still support it.
// Growing the whole silhouette twice takes too much background with it.
function fringe(hit: Hit, whole: Float32Array, zoom: Float32Array) {
  const plane = (1 + kinds.findIndex((kind) => kind === hit.kind)) * count
  const mask = hit.mask!
  const [l, t, r, b] = hit.box.map((v) => v * side)
  const extra = new Set<number>()
  for (let y = Math.max(0, t - 2); y < Math.min(side, b + 2); y++) {
    for (let x = Math.max(0, l - 2); x < Math.min(side, r + 2); x++) {
      const i = y * side + x,
        j = plane + i
      if (mask[i] || !(whole[j] >= 0.35 || (whole[j] > 0.025 && zoom[j] >= 0.6))) continue
      let distance = 3,
        connected = false
      for (let v = Math.max(0, y - 2); v <= Math.min(side - 1, y + 2); v++)
        for (let u = Math.max(0, x - 2); u <= Math.min(side - 1, x + 2); u++) {
          const cell = v * side + u
          const d = Math.max(Math.abs(u - x), Math.abs(v - y))
          if (mask[cell]) distance = Math.min(distance, d)
          if (d === 1 && (mask[cell] || (whole[plane + cell] >= 0.35 && zoom[plane + cell] >= 0.6)))
            connected = true
        }
      if (distance === 2) extra.add(i)
      // A narrow lid or tip needs the same margin as the body. Require
      // support in a neighbouring cell before trusting a close view alone.
      if (distance <= 2 && (whole[j] > confidence || (connected && zoom[j] > 0.8))) {
        for (let v = Math.max(0, y - 1); v <= Math.min(side - 1, y + 1); v++)
          for (let u = Math.max(0, x - 1); u <= Math.min(side - 1, x + 1); u++) extra.add(v * side + u)
      }
    }
  }
  return [...extra]
}

function classify(probabilities: Float32Array, threshold: number) {
  if (probabilities.length !== count * 6) throw new Error('Invalid town model')
  const labels = new Uint8Array(count)
  for (let i = 0; i < count; i++) {
    let best = threshold
    for (let k = 1; k <= 5; k++) {
      const p = probabilities[k * count + i]
      if (p > best) {
        labels[i] = k
        best = p
      }
    }
  }
  return labels
}

type Region = { k: number; cells: number[]; box: Box }

function outline({ k, cells, box }: Region, reviewOnly: boolean, canErase: boolean): Hit {
  const mask = new Uint8Array(count)
  for (const i of cells) mask[i] = 1
  return { kind: kinds[k - 1], box, mask, reviewOnly, canErase }
}

// Consume each cell once, using four-connected neighbours. A second pass
// may be restricted to just the cells of one component.
function islands(labels: Uint8Array, subset?: number[]) {
  const regions: Region[] = []
  for (let f0 = 0; f0 < (subset?.length ?? count); f0++) {
    const i = subset ? subset[f0] : f0
    const k = labels[i]
    if (!k) continue
    const cells = [i]
    labels[i] = 0
    let l = side,
      t = side,
      r = 0,
      b = 0
    for (let f = 0; f < cells.length; f++) {
      const j = cells[f],
        x = j % side,
        y = Math.floor(j / side)
      l = Math.min(l, x)
      r = Math.max(r, x + 1)
      t = Math.min(t, y)
      b = Math.max(b, y + 1)
      for (const n of [x ? j - 1 : -1, x < side - 1 ? j + 1 : -1, j - side, j + side]) {
        if (labels[n] === k) {
          labels[n] = 0
          cells.push(n)
        }
      }
    }
    if (Math.min(r - l, b - t) >= 2) regions.push({ k, cells, box: [l / side, t / side, r / side, b / side] })
  }
  return regions
}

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
const maxEdit = 0.12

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

// A second roadside object can be much smaller than the one that set the
// scene score. For these borderline cases, require agreement across its
// entire outline, not a single hot spot from the classifier.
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
  if ((k !== 4 && k !== 5) || cells.length < 11 || cells.length > maxMask) return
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
  if (!standalone && !companion && !distant) return
  const scores = kinds.map((_, channel) => evidence({ k: channel, cells }, maps).mean)
  const score = scores[k - 1]
  const alone =
    score >= 0.35 && ((standalone && leads(scores, k - 1, 0.075)) || (distant && leads(scores, k - 1, 0)))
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

// One pass produces fused, context-only and local-only maps, plus class
// presence in the wider scene. An object can anchor its kind only after
// passing the area and shape checks itself.
export function contextual(
  whole: Float32Array,
  patch: Float32Array,
  local: Float32Array,
  scene: Float32Array,
  recognition?: Float32Array,
) {
  for (const view of [whole, patch, local]) check(view, count * 6)
  check(scene, kinds.length)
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
  if (recognition) recognise(hits, merged, recognition)
  return hits.sort((a, b) => a.box[1] - b.box[1] || a.box[0] - b.box[0])
}

// Retain the five-view path for cached single-output models and comparisons.
export function components(whole: Float32Array, windows: Float32Array[] = []) {
  const zoom = windows.length ? zoomScores(windows) : null
  // A street detail can be easier to recognise close up. Retain very strong
  // zooms, otherwise use the geometric mean to penalise disagreement.
  const probabilities = zoom
    ? whole.map((p, j) => (p > 0.1 && zoom[j] > 0.94 ? Math.max(p, zoom[j]) : Math.sqrt(p * zoom[j])))
    : whole
  const labels = classify(probabilities, zoom ? 0.5 : confidence)
  // Augment the full-frame detections. A cropped view can join two objects
  // or run off the edge, neither of which should discard a good first mask.
  const result: Hit[] = windows.length ? components(whole) : []
  for (const { k, cells, box } of islands(labels)) {
    let peak = 0
    for (const j of cells) peak = Math.max(peak, probabilities[k * count + j])
    if (peak < (zoom ? 0.82 : 0.97) || cells.length < 11 || cells.length > count * 0.14) continue
    // Confirm zoom-only components against the original frame. This drops
    // isolated texture on façades and windows.
    if (zoom) {
      let core = 0,
        agreement = 0
      for (const c of cells) {
        const j = k * count + c
        if (whole[j] > 0.6) {
          core++
          if (zoom[j] > 0.8) agreement++
        }
      }
      if (core < 18 || agreement < Math.max(5, 0.3 * cells.length)) continue
      if (result.some((hit) => cells.some((c) => hit.mask![c]))) continue
    }
    const mask = new Uint8Array(count)
    for (const c of cells) mask[c] = 1
    result.push({ kind: kinds[k - 1], box, mask, canErase: !zoom })
  }
  if (zoom) for (const hit of result) hit.fringe = fringe(hit, whole, zoom)
  return result.sort((a, b) => a.box[1] - b.box[1] || a.box[0] - b.box[0])
}

// Max can only remove small, well supported objects. Keep a larger or
// ambiguous detection in the review list even if its core looks compact.
export function townAction(hit: Hit, erase: boolean, budget: number) {
  const size = area(hit.box)
  if (hit.reviewOnly || size > budget || size > maxEdit) return 'remaining'
  return erase && hit.canErase && size < 0.065 && hit.kind !== 'signal' ? 'filled' : 'recoloured'
}

export function silhouette(w: number, h: number, hit: Hit) {
  const out = new Uint8Array(w * h)
  if (!hit.mask) return out
  function paint(i: number, pad: number, margin = 0) {
    const x = i % side,
      y = Math.floor(i / side)
    const l = Math.max(0, Math.floor(((x - pad) * w) / side) - margin),
      r = Math.min(w, Math.ceil(((x + 1 + pad) * w) / side) + margin)
    const top = Math.max(0, Math.floor(((y - pad) * h) / side) - margin)
    const bottom = Math.min(h, Math.ceil(((y + 1 + pad) * h) / side) + margin)
    for (let v = top; v < bottom; v++) out.fill(1, v * w + l, v * w + r)
  }
  for (let i = 0; i < count; i++) if (hit.mask[i]) paint(i, 1)
  // The last predicted cell can end partway through a curved edge in
  // the original. Pad just these supported tips by less than one cell.
  const margin = Math.min(10, Math.floor((0.75 * Math.min(w, h)) / side))
  for (const i of hit.fringe ?? []) paint(i, 0, margin)
  return out
}

// A zoomed row of lamps can be read as a short word. Require a matching
// signal and lit pixels against a dark housing. Retain the OCR evidence
// for review and rechecking, but don't reconstruct the lamps as lettering.
export function protectLamps(
  source: Pick<ImageData, 'width' | 'height' | 'data'>,
  readings: Hit[],
  objects: Pick<Hit, 'kind' | 'box'>[],
) {
  const signals = objects.filter((hit) => hit.kind === 'signal')
  if (!signals.length) return readings
  const { data, width, height } = source
  return readings.map((hit) => {
    if (hit.kind !== 'business_name' || !hit.quad || !hit.text || hit.text.trim().length > 4) return hit
    const [l, t, r, b] = hit.box
    const w = (r - l) * width,
      h = (b - t) * height
    if (Math.max(w, h) < 1.5 * Math.min(w, h)) return hit
    if (!signals.some((s) => intersect(s.box, hit.box) >= Math.max(0.65 * area(hit.box), 0.4 * area(s.box))))
      return hit
    let lit = 0,
      dark = 0
    for (let i = 0; i < 24; i++)
      for (let j = 0; j < 24; j++) {
        const x = Math.floor(l * width + ((j + 0.5) * w) / 24)
        const y = Math.floor(t * height + ((i + 0.5) * h) / 24)
        const p = 4 * (y * width + x)
        const high = Math.max(data[p], data[p + 1])
        if (high >= 135 && high - Math.min(data[p], data[p + 1], data[p + 2]) > 65) lit++
        if (Math.max(high, data[p + 2]) < 100) dark++
      }
    return lit >= 0.04 * 24 ** 2 && dark >= 0.2 * 24 ** 2 ? { ...hit, reviewOnly: true } : hit
  })
}

// Select actions and paint on the actual photo. Fills are queued for a
// single reconstruction alongside any other removals in the same pass.
export function applyTown(
  source: Pick<ImageData, 'width' | 'height' | 'data'>,
  output: Uint8ClampedArray,
  town: Hit[],
  erase: boolean,
  budget: number,
  text: Hit[] = [],
) {
  const { width: w, height: h } = source
  const edited = new Uint8Array(w * h)
  const skipped: Hit[] = [],
    filled: Hit[] = [],
    recoloured: Hit[] = []
  for (const hit of town) {
    // An apparent part of a larger sign can be a logo or glyph. The
    // text pass already handles it. Never paint it a second time.
    if (!hit.mask || text.some((r) => !r.reviewOnly && intersect(r.box, hit.box) > 0.28 * area(hit.box))) continue
    const action = townAction(hit, erase, budget)
    if (action === 'remaining') {
      skipped.push(hit)
      continue
    }
    if (action === 'filled' && quietBackground(source.data, w, h, hit)) filled.push(hit)
    else if (recolour(output, w, h, hit, edited)) recoloured.push(hit)
    else {
      skipped.push(hit)
      continue
    }
    budget -= area(hit.box)
  }
  return { edited, skipped, filled, recoloured }
}

export { quietBackground, recolour }
