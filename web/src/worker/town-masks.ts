import type { Box, Hit } from './regions.ts'

// The segmenter emits six 64x64 planes. Only a connected, high-confidence
// component may drive a colour change, never its entire bounding rectangle.
export const inputSide = 256,
  side = 64,
  count = side * side
export const kinds = ['bin', 'mailbox', 'meter', 'sign', 'signal'] as const
export const maxEdit = 0.12
export const confidence = 0.84

// Max fills one cell beyond the core. At the next cell, include a narrow
// protrusion only where the original view or both views still support it.
// Growing the whole silhouette twice takes too much background with it.
export function fringe(hit: Hit, whole: Float32Array, zoom: Float32Array) {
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

export function classify(probabilities: Float32Array, threshold: number) {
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

export type Region = { k: number; cells: number[]; box: Box }

export function outline({ k, cells, box }: Region, reviewOnly: boolean, canErase: boolean): Hit {
  const mask = new Uint8Array(count)
  for (const i of cells) mask[i] = 1
  return { kind: kinds[k - 1], box, mask, reviewOnly, canErase }
}

// Consume each cell once, using four-connected neighbours. A second pass
// may be restricted to just the cells of one component.
export function islands(labels: Uint8Array, subset?: number[]) {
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
