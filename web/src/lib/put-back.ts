import type { Rect } from './samples'

/*
  "Keep original": one clue put back as it was, in the copy the server fixed. The server paints a little past a
  clue's box, so what goes back is what changed there, followed from the box outwards. Every other clue keeps its fix,
  also where it touches this one. Nothing is painted here, and nothing is sent.
*/

type Pixels = { data: Uint8ClampedArray; width: number; height: number }

const CELLS = 512 // on the long edge: finer than any clue, and quick on a phone
const CHANGED = 14 // of 255, on average in a cell: above what saving a JPEG again does to it

/* How much of box `a` lies in box `b`. */
function within(a: Rect, b: Rect) {
  const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)
  const h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y)
  return w > 0 && h > 0 ? (w * h) / (a.w * a.h) : 0
}

/** The cells of the photo that go back to the original: 1 for those. `boxes` are all the changed clues', in percent. */
export function cellsToPutBack(original: Pixels, fixed: Pixels, boxes: Rect[], back: boolean[]) {
  const { width, height } = fixed
  const cell = Math.max(1, Math.round(Math.max(width, height) / CELLS))
  const cols = Math.ceil(width / cell)
  const rows = Math.ceil(height / cell)
  const sum = new Float32Array(cols * rows)
  const count = new Uint16Array(cols * rows)
  for (let y = 0, i = 0; y < height; y++)
    for (let x = 0; x < width; x++, i += 4) {
      const at = Math.floor(y / cell) * cols + Math.floor(x / cell)
      const [a, b] = [original.data, fixed.data]
      sum[at] += Math.max(Math.abs(a[i] - b[i]), Math.abs(a[i + 1] - b[i + 1]), Math.abs(a[i + 2] - b[i + 2]))
      count[at]++
    }
  // Whose each cell is. A small box in a larger one has all of its own, such as the number on a house. Two that overlap
  // at their edges, such as the signs on one post, share that part in the middle.
  const middle = ({ x, y, w, h }: Rect, col: number, row: number) =>
    Math.max(Math.abs(((col + 0.5) * cell * 100) / width - x - w / 2) / w, Math.abs(((row + 0.5) * cell * 100) / height - y - h / 2) / h)
  const owner = new Int16Array(cols * rows).fill(-1)
  const order = boxes.map((_, i) => i).sort((a, b) => boxes[b].w * boxes[b].h - boxes[a].w * boxes[a].h)
  for (const i of order) {
    const { x, y, w, h } = boxes[i]
    const right = Math.min(cols, Math.ceil(((x + w) / 100) * (width / cell)))
    const bottom = Math.min(rows, Math.ceil(((y + h) / 100) * (height / cell)))
    for (let r = Math.floor((y / 100) * (height / cell)); r < bottom; r++)
      for (let c = Math.floor((x / 100) * (width / cell)); c < right; c++) {
        const has = owner[r * cols + c]
        if (has < 0 || within(boxes[i], boxes[has]) > 0.6 || middle(boxes[i], c, r) < middle(boxes[has], c, r)) owner[r * cols + c] = i
      }
  }
  // from all the boxes at once, so that a change between two clues goes to the nearer one
  const spread = (from: number[], into: (at: number) => boolean) => {
    const next: number[] = []
    for (const at of from) {
      const [r, c] = [Math.floor(at / cols), at % cols]
      for (let y = Math.max(0, r - 1); y <= Math.min(rows - 1, r + 1); y++)
        for (let x = Math.max(0, c - 1); x <= Math.min(cols - 1, c + 1); x++) {
          const to = y * cols + x
          if (owner[to] >= 0 || !into(to)) continue
          owner[to] = owner[at]
          next.push(to)
        }
    }
    return next
  }
  let edge = [...owner.keys()].filter((at) => owner[at] >= 0)
  while (edge.length) edge = spread(edge, (at) => sum[at] / count[at] > CHANGED)
  spread([...owner.keys()].filter((at) => back[owner[at]]), () => true) // one more all round, where it fades over
  return { cells: Uint8Array.from(owner, (i) => (back[i] ? 1 : 0)), cols, rows, cell }
}

function open(url: string) {
  return new Promise<HTMLImageElement>((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => reject(new Error('photo'))
    img.src = url
  })
}

function canvas(width: number, height: number) {
  const el = document.createElement('canvas')
  el.width = width
  el.height = height
  const ctx = el.getContext('2d', { willReadFrequently: true })
  if (!ctx) throw new Error('canvas')
  ctx.imageSmoothingQuality = 'high'
  return { el, ctx }
}

/** The fixed photo with some of its clues as they were, as a JPEG's data URL. Drawn anew, so it holds no file data. */
export async function putBack(original: string | Blob, fixed: string, boxes: Rect[], back: boolean[]): Promise<string> {
  // a photo of their own comes as its file: see copyToSend in photo.ts about Safari
  const url = typeof original === 'string' ? original : URL.createObjectURL(original)
  try {
    const [was, is] = await Promise.all([open(url), open(fixed)])
    const { naturalWidth: w, naturalHeight: h } = is
    const out = canvas(w, h)
    const old = canvas(w, h)
    out.ctx.drawImage(is, 0, 0)
    old.ctx.drawImage(was, 0, 0, w, h)
    const before = old.ctx.getImageData(0, 0, w, h)
    if (!before.data.some((v, i) => i % 4 === 3 && v > 0)) throw new Error('empty')
    // see-through parts are white, as in the copy that was sent
    old.ctx.globalCompositeOperation = 'destination-over'
    old.ctx.fillStyle = '#fff'
    old.ctx.fillRect(0, 0, w, h)
    const { cells, cols, rows, cell } = cellsToPutBack(old.ctx.getImageData(0, 0, w, h), out.ctx.getImageData(0, 0, w, h), boxes, back)
    const small = canvas(cols, rows)
    const mask = small.ctx.createImageData(cols, rows)
    cells.forEach((on, i) => (mask.data[i * 4 + 3] = on * 255))
    small.ctx.putImageData(mask, 0, 0)
    old.ctx.globalCompositeOperation = 'destination-in'
    old.ctx.drawImage(small.el, 0, 0, cols * cell, rows * cell) // drawn larger, its edge is soft
    out.ctx.drawImage(old.el, 0, 0)
    return out.el.toDataURL('image/jpeg', 0.95)
  } finally {
    if (typeof original !== 'string') URL.revokeObjectURL(url)
  }
}
