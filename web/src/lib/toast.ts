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

/* The `ref` of a phone's button bar: messages stay clear of it, however many rows its buttons take. */
export function barRef(bar: HTMLElement | null) {
  if (!bar) return
  const { style } = document.documentElement
  const ro = new ResizeObserver(() => style.setProperty('--toast-bottom', `${bar.offsetHeight + 16}px`))
  ro.observe(bar)
  return () => {
    ro.disconnect()
    style.removeProperty('--toast-bottom')
  }
}

/* On a computer a message lies on the photo, above the label in its corner. How far up that is depends on the photo's
   shape. */
function clearLabel() {
  const { style } = document.documentElement
  const label = matchMedia('(min-width: 1024px)').matches && document.querySelector('.vt-stage [data-corner]')
  if (label) style.setProperty('--above-label', `${innerHeight - label.getBoundingClientRect().top + 12}px`)
  else style.removeProperty('--above-label')
}

const say = (show: (toast: Code['toast']) => void, words?: string) => {
  if (words) clearLabel()
  void ready().then(
    (c) => show(c.toast),
    () => words && tell({ words }),
  )
}

export const toast = Object.assign(
  (words: string, options?: { duration: number; id?: string }) => say((show) => show(words, options), words),
  {
    loading: (words: string, options: { id: string }) => say((show) => show.loading(words, options), words),
    dismiss: (id: string) => say((show) => show.dismiss(id)),
  },
)
