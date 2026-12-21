import { writeBarcode } from 'zxing-wasm'
import { area, expand, intersect, scene, standIn, type Box, type Change, type Hit, type Point } from './regions.ts'
import { canvas, draw, read } from './canvas.ts'
import { fill, topUp, textured } from './pixels.ts'
import { dummyCode } from './vision.ts'
import { inpaint } from './neural.ts'
import { paper, restore, margin } from './surface.ts'
import { symbolFormat } from './codes.ts'
import { finishPage } from './document.ts'
import { quietBackground, recolour, silhouette, townAction } from './town.ts'

export type Preferences = {
  standIns: boolean
  town: boolean
  neural: boolean
  notice: boolean
  zoomFirst?: boolean
  erase?: boolean
}
const corners = ([l, t, r, b]: Box): Point[] => [
  [l, t],
  [r, t],
  [r, b],
  [l, b],
]
const isCode = (hit: Hit) => hit.kind === 'qr_code' || hit.kind === 'boarding_pass'

// Grow the actual text polygon, not its axis-aligned envelope. Keep the
// area bounded even if one detector returns a whole page as a single clue.
function paint(ctx: OffscreenCanvasRenderingContext2D, hit: Hit, strong: boolean) {
  const { width: w, height: h } = ctx.canvas
  ctx.lineJoin = 'round'
  ctx.lineWidth = margin(hit, w, h, strong)
  ctx.beginPath()
  for (const [x, y] of hit.quad ?? corners(hit.box)) ctx.lineTo(x * w, y * h)
  ctx.closePath()
  ctx.fill()
  ctx.stroke()
}

// Find likely ink by comparison to the reconstructed substrate. Preserve
// both light-on-dark and dark-on-light lettering, including coloured signs.
function ink(original: ImageData, fixed: ImageData, box: Box) {
  const { width: w, height: h } = original
  const [l, t, r, b] = box,
    rgb = [0, 0, 0]
  let weight = 0
  for (let v = Math.floor(t * h); v < Math.ceil(b * h); v++)
    for (let u = Math.floor(l * w); u < Math.ceil(r * w); u++) {
      const i = 4 * (v * w + u)
      let distance = 0
      for (let k = 0; k < 3; k++) distance += (original.data[i + k] - fixed.data[i + k]) ** 2
      const alpha = distance ** 2
      for (let k = 0; k < 3; k++) rgb[k] += alpha * original.data[i + k]
      weight += alpha
    }
  return 'rgb(' + rgb.map((n) => Math.round(n / (weight || 1))).join(',') + ')'
}

async function replace(
  ctx: OffscreenCanvasRenderingContext2D,
  original: ImageData,
  fixed: ImageData,
  hit: Hit,
  used: Set<string>,
) {
  const { width: w, height: h } = ctx.canvas
  const [a, b, , d] = (hit.quad ?? corners(hit.box)).map(([x, y]) => [x * w, y * h])
  const width = Math.hypot(b[0] - a[0], b[1] - a[1]),
    height = Math.hypot(d[0] - a[0], d[1] - a[1])
  if (Math.min(width, height) < 11 || height > width * 1.5) return
  const code = isCode(hit)
  const text = code ? dummyCode : standIn(hit.kind, hit.text ?? '', used)
  if (!text) return
  ctx.save()
  try {
    ctx.setTransform(
      (b[0] - a[0]) / width,
      (b[1] - a[1]) / width,
      (d[0] - a[0]) / height,
      (d[1] - a[1]) / height,
      a[0],
      a[1],
    )
    if (code) {
      const { image } = await writeBarcode(dummyCode, { format: symbolFormat(hit.kind, width, height), scale: 4 })
      if (!image) return
      const stamp = await createImageBitmap(image)
      const s = Math.min(width / stamp.width, height / stamp.height)
      ctx.imageSmoothingEnabled = false
      ctx.globalCompositeOperation = 'multiply'
      ctx.drawImage(
        stamp,
        (width - stamp.width * s) / 2,
        (height - stamp.height * s) / 2,
        stamp.width * s,
        stamp.height * s,
      )
      stamp.close()
    } else {
      ctx.font = '600 ' + height + 'px sans-serif'
      const measure = ctx.measureText(text)
      const size = height * Math.min(0.95, (0.92 * width) / measure.width)
      if (size < 8) return
      ctx.font = '600 ' + size + 'px sans-serif'
      ctx.textAlign = 'center'
      const letters = ctx.measureText(text)
      ctx.fillStyle = ink(original, fixed, hit.box)
      ctx.fillText(
        text,
        width / 2,
        (height + letters.actualBoundingBoxAscent - letters.actualBoundingBoxDescent) / 2,
        width * 0.95,
      )
    }
    return { kind: hit.kind, box: hit.box, text }
  } finally {
    ctx.restore()
  }
}

export function maskFor(w: number, h: number, hits: Hit[], strong: boolean) {
  const ctx = canvas(w, h)
  for (const hit of hits) paint(ctx, hit, strong)
  const raster = read(ctx).data
  const mask = new Uint8Array(w * h)
  for (let j = 0; j < mask.length; j++) mask[j] = +(raster[j * 4 + 3] > 0)
  return mask
}

export function combine(a: Uint8Array, b: Uint8Array) {
  const out = a.slice()
  for (let j = 0; j < a.length; j++) out[j] |= b[j]
  return out
}

export async function repair(
  source: ImageData,
  hits: Hit[],
  town: Hit[],
  options: Preferences,
  base: string,
  strong = false,
  prior: Change[] = [],
) {
  const { width: w, height: h } = source
  const image = new ImageData(source.data.slice(), w, h)
  const changes: Change[] = [],
    replacements: Hit[] = [],
    skipped: Hit[] = [],
    patches: Hit[] = []
  const edited = new Uint8Array(w * h),
    inkMask = new Uint8Array(w * h)
  const restored: Hit[] = []
  const grain = hits.length && !strong ? new Uint8Array(w * h) : undefined
  const document = hits.length + prior.length >= 6 || hits.some(isCode) || prior.some(isCode)
  let budget = 0.25
  for (const hit of hits) {
    const cost = area(expand(hit.box, 0.005))
    if (scene(hit.kind) || patches.length + restored.length === 40) {
      skipped.push(hit)
      continue
    }
    const count = !strong && restore(image.data, w, h, hit, inkMask, budget * w * h, grain)
    if (count) {
      restored.push(hit)
      budget -= count / (w * h)
      continue
    }
    if (cost > 0.16 || cost > budget) {
      skipped.push(hit)
      continue
    }
    patches.push(hit)
    budget -= cost
  }
  for (const hit of town) {
    if (document || !hit.mask) continue
    // A tiny predicted part of a much larger sign is often a logo or a
    // glyph. The OCR pass will already rebuild that area.
    if (hits.some((r) => intersect(r.box, hit.box) > 0.28 * area(hit.box))) continue
    const action = townAction(hit, !!options.erase, budget)
    if (action === 'remaining') {
      skipped.push(hit)
      continue
    }
    if (action === 'filled' && quietBackground(source.data, w, h, hit)) {
      patches.push(hit)
    } else if (recolour(image.data, w, h, hit, edited)) {
      changes.push({ kind: hit.kind, box: hit.box, action: 'recoloured' })
    } else {
      skipped.push(hit)
      continue
    }
    budget -= area(hit.box)
  }
  let mask = maskFor(
    w,
    h,
    patches.filter((p) => !p.mask),
    strong,
  )
  for (const patch of patches) if (patch.mask) mask = combine(mask, silhouette(w, h, patch))
  let neural = false
  if (patches.length) {
    fill(image.data, w, h, mask)
    if (options.neural) {
      // Expensive work is limited to two crops, regardless of OCR density.
      for (const hit of patches
        .filter(
          (p) =>
            p.mask ||
            p.kind === 'selection' ||
            (!isCode(p) && area(p.box) > 0.0005 && textured(image.data, w, h, mask, p.box)),
        )
        .slice(0, 2)) {
        try {
          await inpaint(image, mask, hit.box, base)
          neural = true
        } catch {
          break
        } // Keep the analytic reconstruction if neural fill is unavailable.
      }
    }
    if (document) for (const hit of patches) paper(image.data, w, h, hit.box, mask)
  }
  if (patches.length || restored.length) {
    mask = combine(mask, inkMask)
    if (document && !strong) {
      const box = finishPage(source.data, image.data, w, h, patches.concat(restored), mask)
      if (box) changes.push({ kind: 'paper_mark', box, action: 'filled' })
    }
    if (grain) for (let j = 0; j < mask.length; j++) grain[j] |= mask[j]
    topUp(image.data, w, h, grain ?? mask)
    const ctx = draw(image)
    const used = new Set<string>()
    for (const hit of [...patches, ...restored]) {
      const substitute =
        options.standIns && !strong && (!document || isCode(hit))
          ? await replace(ctx, source, image, hit, used).catch(() => undefined)
          : undefined
      if (substitute) {
        replacements.push(substitute)
        used.add(substitute.text)
      }
      changes.push({ kind: hit.kind, box: hit.box, action: substitute ? 'swapped' : 'filled' })
    }
    if (replacements.length) {
      const stamped = read(ctx).data
      const allowed = maskFor(
        w,
        h,
        patches.concat(restored).filter((hit) => !hit.mask),
        false,
      )
      for (let j = 0; j < mask.length; j++)
        if (allowed[j])
          for (let c = 0; c < 3; c++) {
            const i = 4 * j + c
            if (image.data[i] !== stamped[i]) {
              image.data[i] = stamped[i]
              mask[j] = 1
            }
          }
    }
  }
  return { image, changes, replacements, skipped, mask: combine(edited, mask), neural }
}
