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
  }
}

/* An ending's quiet buttons (`data-keep`) scroll with the page, and a phone's keyboard moves that too. So a message looks
   where they are when it's drawn, and again whenever the page has come to rest, and stands above them if it would lie on
   them. */
export function clearFoot() {
  if (!foot.size) return
  let up = [...foot].reduce((sum, { offsetHeight }) => sum + offsetHeight, 16)
  const end = innerHeight - up
  const tall = document.querySelector<HTMLElement>('[data-sonner-toast][data-front=true]')?.offsetHeight
  const keep = document.querySelector('[data-keep]')?.getBoundingClientRect()
  const wide = innerWidth > 600 // there a message ends 304 px from the left (ui/toaster.tsx)
  const lies = tall && keep && keep.top < end && keep.bottom > end - tall && (!wide || keep.left < 304)
  // a low window may have no room above them: it stays in that, and off "Close"
  if (lies && keep.top - 16 - tall > (wide ? 8 : 64)) up = innerHeight - keep.top + 16
  document.documentElement.style.setProperty('--toast-bottom', `${up}px`)
}

let rest: ReturnType<typeof setTimeout> | undefined
function scrolled() {
  clearTimeout(rest)
  rest = setTimeout(clearFoot, 150)
}

/* On a computer a message lies on the photo, above the label in its corner. How far up that is depends on the photo's
   shape. */
function clearLabel() {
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
