import type { Rect } from './samples'

/* A window onto one clue, a third larger each way, kept inside the picture and always in the frame's own shape:
   a clue too large for that, such as a whole house, shows its middle. */
export function crop(r: Rect, [W, H]: [number, number], aspect: number) {
  const cx = ((r.x + r.w / 2) / 100) * W
  const cy = ((r.y + r.h / 2) / 100) * H
  const room = 1.35 / 100
  const w = Math.min(W, H * aspect, Math.max(r.w * W * room, r.h * H * room * aspect))
  const h = w / aspect
  return { x: Math.max(0, Math.min(W - w, cx - w / 2)), y: Math.max(0, Math.min(H - h, cy - h / 2)), w, h, W, H }
}
