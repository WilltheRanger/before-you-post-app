/*
  The short messages (ui/toaster.tsx). Hardly anybody gets one on the first page, so what shows them isn't part of it:
  it comes with another page or with the first message, which waits for it. If it can't be had, messages.tsx shows
  the words by itself.
*/
type Code = typeof import('@/components/ui/toaster')
export type News = { Toaster: Code['Toaster'] } | { words: string }

let code: Promise<Code> | undefined
let tell: (news: News) => void = () => {}

export function listen(hear: (news: News) => void) {
  tell = hear
}

export function ready() {
  if (!code) {
    code = import('@/components/ui/toaster')
    code.then(
      ({ Toaster }) => tell({ Toaster }),
      () => (code = undefined), // the next message tries again
    )
  }
  return code
}

/* The `ref` of a phone's button bar, and of the small print right above it: messages stay clear of both, however many
   rows their buttons take. */
const foot = new Set<HTMLElement>()
export function barRef(part: HTMLElement | null) {
  if (!part) return
  const ro = new ResizeObserver(clearFoot)
  foot.add(part)
  ro.observe(part)
  addEventListener('scroll', scrolled)
  window.visualViewport?.addEventListener('resize', clearFoot)
  return () => {
    ro.disconnect()
    foot.delete(part)
    if (foot.size) return clearFoot()
    removeEventListener('scroll', scrolled)
    window.visualViewport?.removeEventListener('resize', clearFoot)
    document.documentElement.style.removeProperty('--toast-bottom')
    document.documentElement.style.removeProperty('--above-label')
    queueMicrotask(clearLabel) // a tablet that was turned has a computer's page now
  }
}

/* An ending's answer stands between its photo and its quiet buttons (`data-keep`). They scroll with the page, and a
   phone's keyboard moves that too. So a message looks where they are when it's drawn, and again whenever the page has
   come to rest. If all of it isn't clear above the message, that goes on the photo, above the labels in its corners. */
export function clearFoot() {
  if (!foot.size) return
  const { style } = document.documentElement
  // the small print may still be below the window
  const end = Math.min(innerHeight, ...[...foot].map((part) => part.getBoundingClientRect().top)) - 16
  style.setProperty('--toast-bottom', `${innerHeight - end}px`)
  const tall = document.querySelector<HTMLElement>('[data-sonner-toast][data-front=true]')?.offsetHeight
  const quiet = document.querySelector('[data-keep]') // not there where the server has no accounts: then it's the words
  const keep = (quiet ?? document.querySelector('.vt-stage + .vt-panel h1')?.parentElement)?.getBoundingClientRect()
  const wide = innerWidth > 600 // there a message ends 304 px from the left (ui/toaster.tsx)
  let at: number | undefined
  if (tall && keep && keep.bottom > end - tall) {
    const label = document.querySelector('.vt-stage [data-corner]')?.getBoundingClientRect().top ?? 0
    const lies = quiet && keep.top < end && (!wide || keep.left < 304)
    // a flat photo has no room for it, and a low window none at all: it stays in that, and off "Close"
    at = [label < end && label - 12, lies && keep.top - 16].find((bottom) => bottom && bottom - tall > (wide ? 8 : 64)) || undefined
  }
  if (at) style.setProperty('--above-label', `${innerHeight - at}px`)
  else style.removeProperty('--above-label')
}

let rest: ReturnType<typeof setTimeout> | undefined
function scrolled() {
  clearTimeout(rest)
  rest = setTimeout(clearFoot, 150)
}

/* On a computer a message lies on the photo, above the label in its corner. How far up that is depends on the photo's
   shape. */
function clearLabel() {
  if (foot.size) return // a phone's page, which looks for itself
  const { style } = document.documentElement
  const label = matchMedia('(min-width: 1024px)').matches && document.querySelector('.vt-stage [data-corner]')
  if (label) style.setProperty('--above-label', `${innerHeight - label.getBoundingClientRect().top + 12}px`)
  else style.removeProperty('--above-label')
}

const say = (show: (code: Code) => void, words?: string) => {
  if (words) clearLabel()
  void ready().then(show, () => words && tell({ words }))
}

export const toast = Object.assign(
  (words: string, options?: { duration: number; id?: string; onDismiss?: () => void }) =>
    say((c) => c.toast(c.said(words), options), words),
  {
    loading: (words: string, options: { id: string }) => say((c) => c.toast.loading(c.said(words), options), words),
    /** without an id: every one that is there */
    dismiss: (id?: string) => code && say((c) => c.toast.dismiss(id)),
  },
)
