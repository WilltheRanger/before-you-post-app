import type { FixProgress } from './api'

/*
  The server's progress, at a pace that can be seen. Its lines can come together: the swaps are painted side by
  side, and the last check starts as soon as they are all back. Each line gets its moment on the screen, in its
  order, so no step is skipped and every clue is seen to change. One that comes on its own shows at once.
*/
const MOMENT = { found: 900, fixed: 240, checking: 800, again: 800 } // ms before the next one may follow

export function paced(
  show: (p: FixProgress) => void,
  signal: AbortSignal,
  wait = (ms: number) => new Promise<unknown>((done) => setTimeout(done, ms)),
) {
  let last: Promise<unknown> = Promise.resolve()
  return {
    add(p: FixProgress) {
      last = last.then(() => {
        if (signal.aborted) return
        show(p)
        return wait(MOMENT[p.type] ?? 0) // a newer server may know more kinds of lines
      })
    },
    /** settles once every line has had its moment */
    end: () => last,
  }
}
