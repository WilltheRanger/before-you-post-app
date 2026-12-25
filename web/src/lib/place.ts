import { toHeading } from './heading.ts'

/*
  Back returns to where a page was left, and loading the site again stays where it was. The browser looks for the place
  too early for that: before the other page has come, or its height. So each entry of the history keeps the place of its
  page, and it is gone to once the page is there.
*/
export function keepPlace() {
  history.scrollRestoration = 'manual'
  history.replaceState({ ...history.state, y: place() }, '')
}

const page = () => location.hash.split('?')[0] || '#/'
const startsOver = () => /^#\/(check|login|signup)$/.test(page()) // it comes back as its first step
let shown: string | undefined // the address changes a moment before the page does
const place = () => (page() === shown && !startsOver() ? scrollY : 0)

/** No page has been shown yet: the site is just being opened. */
export const opening = () => shown === undefined

/* To the place kept for the page that has just come, or to its top. A section's link can also be opened in another tab. */
export function toPlace() {
  shown = page()
  const top: number = history.state?.y ?? 0
  const part = history.state?.y === undefined ? document.getElementById(location.hash.slice(1)) : null
  const go = () => (part ? part.scrollIntoView() : scrollTo({ top, behavior: 'instant' }))
  go()
  if (top || part) queueMicrotask(go) // what measures itself first has its height only now, still before anything is painted
  if (moving) hold(top, go)
}

/* A glide or a flick that isn't over would take the page along. So for a moment it is put back in each frame. */
let held = 0
function hold(top: number, go: () => void) {
  const { style, clientWidth } = document.documentElement
  if (clientWidth === innerWidth) style.overflow = 'hidden' // a flick stops at nothing else. A scrollbar would go with it
  let frames = 0
  let until = 0
  const again = (now: number) => {
    if (frames++ < 2) until = now + 100 // drawing the page for the first time may take a slow phone longer than that
    const stays = (history.state?.y ?? 0) === top // no link has been pressed since
    if (stays) go()
    if (stays && now < until) held = requestAnimationFrame(again)
    else style.overflow = ''
  }
  cancelAnimationFrame(held)
  held = requestAnimationFrame(again)
}

/* The browser's own Back, a typed address and a load say nothing before they leave a page. So its place is also kept
   whenever it has come to rest. */
let moving: ReturnType<typeof setTimeout> | undefined
export function keepPlaceOverLoads() {
  history.scrollRestoration = 'manual'
  const rest = () => {
    moving = undefined
    if (page() === shown && history.state?.y !== place()) keepPlace()
  }
  addEventListener('scroll', () => {
    clearTimeout(moving) // Safari takes 100 of these in 30 seconds
    // the second wait is for a slow phone, which may only hear now that it is still moving
    moving = setTimeout(() => (moving = setTimeout(rest, 50)), 250)
  })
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
  const at = (x: number, y: number) =>
    document.elementFromPoint(innerWidth * x, innerHeight * y)?.closest<HTMLElement>('li, section, footer')
  // the middle can lie between two of them, or between two columns
  const part = history.state?.y ? (at(0.5, 0.5) ?? at(0.5, 0.6) ?? at(0.25, 0.5) ?? at(0.25, 0.6)) : null
  if (part && document.activeElement === document.body) takeKeyboard(part)
  else toHeading()
}

/* Back from one part of a page to another: the address stays the same, so nothing else hears of it. */
export function hearBack() {
  const back = () => {
    if (page() !== shown || history.state?.y === undefined) return
    toPlace()
    ;(document.activeElement as HTMLElement | null)?.blur() // on the part that was left
    toView()
  }
  addEventListener('popstate', back)
  return () => removeEventListener('popstate', back)
}
