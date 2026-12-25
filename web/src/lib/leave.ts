import * as React from 'react'
import { beforeLeaving } from './hash-location.ts'
import { HASTE_MS, PATIENCE_MS } from './haste.ts'
import { isIPhone } from './tap.ts'
import { toast } from './toast.ts'

const STAYS_MS = 6000 // a message

/*
  A careless swipe back would throw away a photo that is being fixed, or a fixed one that isn't saved. So while there
  is something to lose the page stands in the browser's history twice: whoever goes back is still here the first time
  and is told, and leaves the second time.
*/
export function stay(page: Window, tell: (words: string) => void) {
  const here = page.location.hash
  const second = () => !!page.history.state?.second
  let lose: string | undefined
  let was = second()
  const arm = () => {
    // while the next page is coming, the address is that page's already
    if (lose && !second() && page.location.hash === here) page.history.pushState({ second: true }, '')
    was = second()
  }
  // what leaving would lose from now on. Whoever went back once already is told about this too, if they have pressed
  // something since: browsers pass over an entry that a page has made by itself.
  const now = (words?: string) => {
    lose = words
    arm()
  }
  const moved = () => {
    const left = was && !second() && page.location.hash === here
    was = second()
    if (!left) return
    if (lose) tell(lose)
    else page.history.back() // there is nothing to lose any more: one press goes all the way
  }
  page.addEventListener('popstate', moved)
  // Pressing something means staying. Not any touch: a swipe back begins with one too.
  page.addEventListener('click', arm, true)
  const stop = () => {
    page.removeEventListener('popstate', moved)
    page.removeEventListener('click', arm, true)
  }
  return { now, stop }
}

/* The same for "Close" and every other link: the first press is told, and the next one leaves while the message is there.
   `gone` is for when something takes that down early, like a sheet that opens. */
export function askOnce(lose: () => string | undefined, tell: (words: string, gone: () => void) => void) {
  let told = { words: '', at: 0 }
  let last = -Infinity
  return (now = performance.now()) => {
    const words = lose()
    const again = now - last < HASTE_MS && now - told.at < PATIENCE_MS // a double press is one press, and going on is a second
    last = now
    if (!words || (!again && words === told.words && now - told.at < STAYS_MS)) return true
    if (!again) {
      const it = (told = { words, at: now })
      tell(words, () => (it.words = ''))
    }
    return false
  }
}

/*
  Pulled down at its top, a page on an iPhone is loaded again, without a question: there is no beforeunload. So a pull
  that has nothing to scroll does nothing. Its first pixels go through, because a tap with a cancelled roll is no click
  there (tap.ts).
*/
export function holdTop(page: EventTarget = window) {
  let from: { x: number; y: number } | undefined
  const scrolled = (el: Element | null): boolean => !!el && (el.scrollTop > 0 || scrolled(el.parentElement))
  const down = ({ target, touches: [touch, second] }: TouchEvent) => {
    const moves = second || scrolled(target as Element) || (globalThis.visualViewport?.scale ?? 1) > 1
    from = moves ? undefined : { x: touch.clientX, y: touch.clientY }
  }
  const move = (e: TouchEvent) => {
    if (!from || !e.cancelable) return
    const y = e.touches[0].clientY - from.y
    if (y > 8 && y > Math.abs(e.touches[0].clientX - from.x)) e.preventDefault()
  }
  page.addEventListener('touchstart', down as EventListener, { passive: true })
  page.addEventListener('touchmove', move as EventListener, { passive: false })
  return () => {
    page.removeEventListener('touchstart', down as EventListener)
    page.removeEventListener('touchmove', move as EventListener)
  }
}

/* `words` say what leaving this page would lose; undefined when that is nothing. What drops it without leaving, like
   another photo, asks the function this gives back. */
export function useLosable(words: string | undefined) {
  const lose = React.useRef(words)
  const told = React.useRef(0) // each message has its own name: one on its way out takes the next of its name with it
  const guard = React.useRef<ReturnType<typeof stay>>(undefined)
  const drop = React.useRef<() => boolean>(() => true)
  const hush = () => toast.dismiss(`leaving-${told.current}`)
  React.useEffect(() => {
    lose.current = words
    return hush // what it said is no longer so
  }, [words])
  React.useEffect(() => {
    const tell = (next: string) => (what: string, gone?: () => void) => {
      hush() // said in the other way a moment ago
      toast(`${what} ${next}`, { id: `leaving-${++told.current}`, duration: STAYS_MS, onDismiss: gone })
    }
    guard.current = stay(window, tell('Go back again to leave.'))
    beforeLeaving(askOnce(() => lose.current, tell('Press again to leave.')))
    drop.current = askOnce(() => lose.current, tell('Press again to drop it.'))
    addEventListener('hashchange', hush) // on the way out "Opening…" may come in its place
    return () => {
      guard.current?.stop()
      beforeLeaving()
      removeEventListener('hashchange', hush)
    }
  }, [])
  React.useEffect(() => {
    guard.current?.now(words)
    if (!words) return
    // closing the tab or loading the page again: the browser asks in its own words
    const ask = (e: Event) => e.preventDefault()
    addEventListener('beforeunload', ask)
    const free = isIPhone() ? holdTop() : undefined
    return () => {
      removeEventListener('beforeunload', ask)
      free?.()
    }
  }, [words])
  return drop
}
