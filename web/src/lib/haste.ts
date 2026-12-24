/*
  Some people press everything twice. By then the first press may have put something else in the same place: the
  check page's "Close" where the site's "Fix a photo" was, or "Delete photo" under the finger that only asked for it.
  So the hasty second press counts on what was there for the first one, and never on what has just come.
*/
export const HASTE_MS = 700 // a double click may take 500 on most computers, and some people need longer
export const PATIENCE_MS = 1200 // who goes on pressing for longer than this means it
const NEAR = 24

type Press = Pick<PointerEvent, 'timeStamp' | 'clientX' | 'clientY' | 'target'>

/** Tells of each press whether it is one of those. `page` lists what is there now. */
export function hasty(page: () => Iterable<object>) {
  let first: { start: number; time: number; x: number; y: number; there: WeakSet<object> } | undefined
  return ({ timeStamp, clientX, clientY, target }: Press) => {
    if (
      first &&
      timeStamp - first.time < HASTE_MS &&
      timeStamp - first.start < PATIENCE_MS &&
      Math.hypot(clientX - first.x, clientY - first.y) < NEAR
    ) {
      first.time = timeStamp
      return !first.there.has(target!)
    }
    first = { start: timeStamp, time: timeStamp, x: clientX, y: clientY, there: new WeakSet(page()) }
    return false
  }
}

export function ignoreHaste() {
  // what an open dialog covers, marked by Radix, isn't there to be pressed
  const isHasty = hasty(() => [...document.querySelectorAll('*')].filter((e) => !e.closest('[data-aria-hidden]')))
  let ignoring = false
  const hear = (e: Event) => {
    if (e.type === 'pointerdown') ignoring = isHasty(e as PointerEvent)
    // a key that presses a button makes a click too, one that counts no presses
    if (!ignoring || (e.type === 'click' && !(e as MouseEvent).detail)) return
    e.stopImmediatePropagation()
    e.preventDefault()
  }
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) addEventListener(type, hear, true)
}
