import * as React from 'react'
import { toast } from './toast.ts'

/*
  A careless swipe back would throw away a photo that is being fixed, or a fixed one that isn't saved. So while there
  is something to lose the page stands in the browser's history twice: whoever goes back is still here the first time
  and is told, and leaves the second time.
*/
export function stay(page: Window, lose: () => string | undefined, tell: (words: string) => void) {
  const here = page.location.hash
  const second = () => !!page.history.state?.second
  let was = second()
  const arm = () => {
    if (lose() && !second()) page.history.pushState({ second: true }, '')
    was = second()
  }
  const moved = () => {
    const left = was && !second() && page.location.hash === here
    was = second()
    if (!left) return
    const words = lose()
    if (words) tell(words)
    else page.history.back() // there is nothing to lose any more: one press goes all the way
  }
  page.addEventListener('popstate', moved)
  // Pressing something means staying. Not any touch: a swipe back begins with one too.
  page.addEventListener('click', arm, true)
  const stop = () => {
    page.removeEventListener('popstate', moved)
    page.removeEventListener('click', arm, true)
  }
  return { arm, stop }
}

/* `words` say what leaving this page would lose; undefined when that is nothing. */
export function useLosable(words: string | undefined) {
  const lose = React.useRef(words)
  const told = React.useRef(0) // each message has its own name: one on its way out takes the next of its name with it
  const guard = React.useRef<ReturnType<typeof stay>>(undefined)
  React.useEffect(() => {
    lose.current = words
    return () => toast.dismiss(`leaving-${told.current}`) // what it said is no longer so
  }, [words])
  React.useEffect(() => {
    const tell = (what: string) => toast(`${what} Go back again to leave.`, { id: `leaving-${++told.current}`, duration: 6000 })
    guard.current = stay(window, () => lose.current, tell)
    return () => guard.current?.stop()
  }, [])
  const some = !!words
  React.useEffect(() => {
    if (!some) return
    guard.current?.arm()
    // closing the tab or loading the page again: the browser asks in its own words
    const ask = (e: Event) => e.preventDefault()
    addEventListener('beforeunload', ask)
    return () => removeEventListener('beforeunload', ask)
  }, [some])
}
