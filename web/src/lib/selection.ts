import { area, clamp, validBox, type Point, type Box } from '../worker/regions.ts'

export function canFill(box: unknown): box is Box {
  return validBox(box) && box[2] - box[0] >= 0.01 && box[3] - box[1] >= 0.01 && area(box) <= 0.08
}

export function selection([x, y]: Point, [u, v]: Point): Box {
  if (Math.abs(x - u) < 0.01 && Math.abs(y - v) < 0.01) {
    const l = clamp(x - 0.07, 0, 0.86),
      t = clamp(y - 0.04, 0, 0.92)
    return [l, t, l + 0.14, t + 0.08]
  }
  return [clamp(Math.min(x, u)), clamp(Math.min(y, v)), clamp(Math.max(x, u)), clamp(Math.max(y, v))]
}

export function nudge(box: Box, key: string, resize: boolean): Box {
  if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(key)) return box
  const axis = key === 'ArrowLeft' || key === 'ArrowRight' ? 0 : 1
  const delta = key === 'ArrowLeft' || key === 'ArrowUp' ? -0.01 : 0.01
  const copy: Box = [...box]
  if (resize) {
    copy[axis + 2] = clamp(box[axis + 2] + delta, box[axis] + 0.015, 1)
  } else {
    const move = clamp(delta, -box[axis], 1 - box[axis + 2])
    copy[axis] += move
    copy[axis + 2] += move
  }
  return copy
}
