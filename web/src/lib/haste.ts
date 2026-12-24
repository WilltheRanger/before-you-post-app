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
    if (first && timeStamp - first.time < HASTE_MS && Math.hypot(clientX - first.x, clientY - first.y) < NEAR) {
      first.time = timeStamp
      if (first.there.has(target!)) return false
      // whoever goes on reaches what a menu or a sheet brought, like its X. Elsewhere it may be "Agree and fix"
      if (timeStamp - first.start < PATIENCE_MS || !(target as Element).closest('[role=dialog]')) return true
    }
    // what is pressed is there, also the ground beside a sheet, which Radix marks like what the sheet covers
    first = { start: timeStamp, time: timeStamp, x: clientX, y: clientY, there: new WeakSet(page()).add(target!) }
    return false
  }
}

export function ignoreHaste() {
  // what an open dialog covers, marked by Radix, isn't there to be pressed
  const isHasty = hasty(() => [...document.querySelectorAll('*')].filter((e) => !e.closest('[data-aria-hidden]')))
  let ignoring = false
  let deaf: (Element | null)[] = []
  const hear = (e: Event) => {
    const at = e.target as Element
    if (e.type === 'pointerdown') {
      // a button that hears no presses yet waits anew after each of them, for a hand that goes on beside it, and is
      // never pressed by a finger that came down before it heard
      const late = document.getAnimations().filter((a) => (a as CSSAnimation).animationName === 'hear-late')
      deaf = late.map((a) => (a.effect as KeyframeEffect).target)
      late.forEach((a) => (a.currentTime = 0))
    }
    // a tap is aimed anew when the finger lifts, and by then something may have come. In a field it can do no harm
    if (e.type === 'pointerdown' || e.type === 'mousedown') ignoring = (isHasty(e as PointerEvent) || deaf.some((b) => b?.contains(at))) && !at.closest(':read-write')
    // a key that presses a button makes a click too, one that counts no presses
    if (!ignoring || (e.type === 'click' && !(e as MouseEvent).detail)) return
    e.stopImmediatePropagation()
    e.preventDefault()
  }
  for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) addEventListener(type, hear, true)
  // held down, Enter is one press
  addEventListener('keydown', (e) => e.repeat && e.key === 'Enter' && e.preventDefault(), true)
}
