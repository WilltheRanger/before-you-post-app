// Upright, normalized [left, top, right, bottom] boxes, and what the detector says about one.
export type Box = [number, number, number, number]
export type Hit = {
  // The detector's own five kinds, or text that a reader found near one of them.
  kind: 'bin' | 'mailbox' | 'meter' | 'sign' | 'signal' | 'house_number' | 'business_name'
  box: Box
  text?: string
  quad?: [number, number][]
  mask?: Uint8Array // 64 x 64 over the whole photo
  fringe?: number[]
  canErase?: boolean
  reviewOnly?: boolean
}

export const clamp = (n: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, n))
export const area = ([l, t, r, b]: Box) => (r - l) * (b - t)
export function intersect(a: Box, b: Box) {
  return (
    Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) *
    Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]))
  )
}
