import * as React from 'react'
import { flushSync } from 'react-dom'

/* The page opens light, whatever the device says. Dark is a choice in the footer (no "System" option). */
export const THEMES = ['light', 'dark'] as const
export type Theme = (typeof THEMES)[number]

const KEY = 'byp-theme'

let held: Theme | undefined // the choice, while storage won't keep it

function read(): Theme {
  if (held) return held
  try {
    const v = localStorage.getItem(KEY)
    return v === 'dark' ? 'dark' : 'light' // an old "system" choice opens light
  } catch {
    return 'light' // storage can be blocked in an embedded preview
  }
}

/* The browser's bar colour follows the page colour of each theme (--page). */
const BAR: Record<Theme, string> = { light: '#F6F9FC', dark: '#0A2540' }

/* Puts the choice on <html data-theme>; light is the default and needs no attribute. */
export function applyTheme(theme: Theme = read()) {
  const root = document.documentElement
  if (theme === 'light') delete root.dataset.theme
  else root.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', BAR[theme])
  try {
    if (theme === 'light') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, theme)
    held = undefined
  } catch {
    held = theme // the choice still holds for this visit
  }
}

let circle: ViewTransition | undefined // the newest one
let pressed: { x: number; y: number } | undefined // while it opened

/* While a circle opens the browser gives every press to <html>: it ends the circle and goes on to what it was meant for. */
function pass(e: MouseEvent) {
  if (e.detail !== 1) return // a key, or the second half of a double press, which changes nothing
  pressed = { x: e.clientX, y: e.clientY }
  if (e.target !== document.documentElement) return
  circle?.skipTransition()
  const meant = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('a, button, label')
  meant?.focus({ preventScroll: true }) // as a press does
  if (meant?.ariaHasPopup === 'menu') meant.dispatchEvent(new PointerEvent('pointerdown', e)) // a menu opens on the way down
  meant?.dispatchEvent(new MouseEvent('click', e)) // with the keys that are held
}

/*
  A new theme opens as a circle from the point pressed (a View Transition). Without one, or under
  reduced motion, it switches at once.
*/
export function useTheme() {
  const [theme, setTheme] = React.useState<Theme>(read)
  React.useEffect(() => applyTheme(theme), [theme])
  const swap = React.useCallback((next: Theme, from?: { x: number; y: number }) => {
    if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return setTheme(next)
    const root = document.documentElement
    const { x, y } = pressed ?? from ?? { x: innerWidth / 2, y: innerHeight }
    root.style.setProperty('--swap-x', `${x}px`)
    root.style.setProperty('--swap-y', `${y}px`)
    root.style.setProperty('--swap-r', `${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px`)
    root.classList.add('theme-swap')
    const t = document.startViewTransition(() => {
      applyTheme(next)
      flushSync(() => setTheme(next))
    })
    circle = t
    root.addEventListener('click', pass, true)
    t.ready.catch(() => {}) // ended before it began
    t.finished.finally(() => {
      if (circle !== t) return // the next one is on
      root.classList.remove('theme-swap')
      setTimeout(() => {
        if (circle !== t) return
        root.removeEventListener('click', pass, true)
        pressed = undefined
      }, 300) // a press may begin on the circle and end after it
    })
  }, [])
  return [theme, swap] as const
}
