import * as React from 'react'
import { beforeLeaving } from './hash-location.ts'
import { HASTE_MS } from './haste.ts'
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
    if (lose && !second()) page.history.pushState({ second: true }, '')
    was = second()
  }
  // what leaving would lose from now on. Whoever went back once already is told about this too.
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
    const again = now - last < HASTE_MS // a double press is one press
    last = now
    if (!words || (!again && words === told.words && now - told.at < STAYS_MS)) return true
    if (!again) {
      const it = (told = { words, at: now })
      tell(words, () => (it.words = ''))
    }
    return false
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
    return () => {
      guard.current?.stop()
      beforeLeaving()
    }
  }, [])
  React.useEffect(() => {
    guard.current?.now(words)
    if (!words) return
    // closing the tab or loading the page again: the browser asks in its own words
    const ask = (e: Event) => e.preventDefault()
    addEventListener('beforeunload', ask)
    return () => removeEventListener('beforeunload', ask)
  }, [words])
  return drop
}
