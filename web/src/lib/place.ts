import { toHeading } from './heading.ts'

/*
  Back returns to where a page was left, and loading the site again stays where it was. The browser looks for the place
  too early for that: before the other page has come, or its height. So the place is kept in the entry of the history
  that is left, and gone to once the page is there.
*/
export function keepPlace() {
  history.scrollRestoration = 'manual'
  history.replaceState({ ...history.state, y: place() }, '')
}

const page = () => location.hash.split('?')[0]
let shown: string | undefined // the address changes a moment before the page does
const place = () => (page() === shown ? scrollY : 0)

/* To the place kept for the page that has just come, or to its top. */
export function toPlace() {
  shown = page()
  const top: number = history.state?.y ?? 0
  const go = () => scrollTo({ top, behavior: 'instant' })
  go()
  if (top) queueMicrotask(go) // what measures itself first has its height only now, still before anything is painted
}

/* An entry takes nothing more once the site is on its way out, so over a load the place is kept in here. */
const KEY = 'byp-place'

export function keepPlaceOverLoads() {
  history.scrollRestoration = 'manual'
  const leaving = () => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify([page(), place()]))
    } catch {
      // storage is blocked: it will open at its top
    }
  }
  for (const type of ['pagehide', 'visibilitychange']) addEventListener(type, leaving)
  try {
    const [opened] = performance.getEntriesByType('navigation') as PerformanceNavigationTiming[]
    const [left, y] = JSON.parse(sessionStorage.getItem(KEY) ?? '[]')
    if (left === page() && opened?.type !== 'navigate') history.replaceState({ ...history.state, y }, '')
  } catch {}
}

/* To a part of the page that is open. Back returns to where the link was pressed. */
export function goTo(part: Element) {
  const { scrollHeight, clientHeight } = document.documentElement
  const top = part.getBoundingClientRect().top + scrollY - parseFloat(getComputedStyle(part).scrollMarginTop)
  const y = Math.round(Math.min(top, scrollHeight - clientHeight))
  if (Math.abs(y - scrollY) < 1) return
  // a second press on the way there is the same one, and while another page is coming the entry is that page's
  if (history.state?.y !== y && page() === shown) {
    keepPlace()
    history.pushState({ ...history.state, y }, '')
  }
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches
  scrollTo({ top: y, behavior: still ? 'instant' : 'smooth' })
}

/* The keyboard goes on from a part of the page, and a screen reader says its name. */
export function takeKeyboard(part: HTMLElement) {
  part.tabIndex = -1
  part.style.outline = 'none' // there is nothing to press here
  part.focus({ preventScroll: true })
}

/* After Back it goes on from what is in the window: from the page's heading the next Tab would throw the page up. */
export function toView() {
  const middle = history.state?.y ? document.elementFromPoint(innerWidth / 2, innerHeight / 2) : null
  const part = middle?.closest<HTMLElement>('li, section, footer')
  if (part && document.activeElement === document.body) takeKeyboard(part)
  else toHeading()
}

/* Back from one part of a page to another: the address stays the same, so nothing else hears of it. */
export function hearBack() {
  const here = location.hash
  const back = () => {
    if (location.hash !== here || history.state?.y === undefined) return
    toPlace()
    ;(document.activeElement as HTMLElement | null)?.blur() // on the part that was left
    toView()
  }
  addEventListener('popstate', back)
  return () => removeEventListener('popstate', back)
}
