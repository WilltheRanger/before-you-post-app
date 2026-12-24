import * as React from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { usePrefs } from '@/lib/preferences'
import { cn } from '@/lib/utils'

/*
  Screen security, the web's version of a screenshot and recording block. A browser can't stop a
  screenshot or a screen recording, or tell a page that one has started, so with the setting on the
  original simply isn't on screen: the fixed copy stands in for it once there is one (before that the
  frame stays empty), and the original shows only while the person presses and holds. Letting go, switching
  away or leaving the page hides it again. Nothing is blurred or covered: it is either the original
  or the fixed copy, whole.

  The phone apps can do more (planned): Android keeps the app's screens out of screenshots and
  recordings (FLAG_SECURE), and iPhone, which can't block a screenshot, swaps in the fixed copy
  while the screen is recorded or mirrored (sceneCaptureState) and offers the fixed copy after a
  screenshot (userDidTakeScreenshotNotification).
*/
/** locked: nothing can show the original (the planned phone app, while the screen is recorded) */
export type Guard = { on: boolean; shown: boolean; setShown: (shown: boolean, after?: number) => void; locked?: boolean }

const noop = () => {}
export const GuardContext = React.createContext<Guard>({ on: false, shown: true, setShown: noop })

export const useGuard = () => React.useContext(GuardContext)

export function GuardProvider({ children }: { children: React.ReactNode }) {
  const { screenSecurity } = usePrefs()
  const [held, setHeld] = React.useState(false)
  const wait = React.useRef<number | undefined>(undefined)
  // the wait before it shows (`after`, in ms) is kept here, so whatever hides the original ends it too
  const setShown = React.useCallback((shown: boolean, after = 0) => {
    window.clearTimeout(wait.current)
    if (after) wait.current = window.setTimeout(setHeld, after, shown)
    else setHeld(shown)
  }, [])
  React.useEffect(() => {
    const hide = () => setShown(false)
    const onVisibility = () => document.visibilityState !== 'visible' && hide()
    addEventListener('blur', hide)
    addEventListener('pagehide', hide)
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      removeEventListener('blur', hide)
      removeEventListener('pagehide', hide)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [setShown])
  const value = React.useMemo<Guard>(
    () => ({ on: screenSecurity, shown: !screenSecurity || held, setShown }),
    [screenSecurity, held, setShown],
  )
  return <GuardContext.Provider value={value}>{children}</GuardContext.Provider>
}

const CORNER = {
  xl: 'rounded-tl-xl rounded-br-[10px]',
  none: 'rounded-br-[10px]',
}

/* A thumb drifts while it holds, and the browser would take that for a scroll and let go. After a fifth of a second it
   is no scroll any more. (The page's own listeners, because React's can't stop a scroll.) */
function keepHold(button: HTMLButtonElement) {
  let since = 0
  const down = (e: TouchEvent) => void (since = e.timeStamp)
  const drift = (e: TouchEvent) => void (e.timeStamp - since > 200 && e.cancelable && e.preventDefault())
  button.addEventListener('touchstart', down, { passive: true })
  button.addEventListener('touchmove', drift, { passive: false })
  return () => {
    button.removeEventListener('touchstart', down)
    button.removeEventListener('touchmove', drift)
  }
}

/*
  Press and hold to see the original. Over the fixed copy it sits flush in the photo's top left
  corner, like the verdict label sits in the bottom one, in ink: a control, not an answer. Over an
  empty frame (before the fix, or when the check couldn't run) it is the frame's one thing: the
  whole frame is the button, with an eye and its words in the middle, which step away while held so
  the original shows whole. A pointer holds it with pointer capture, so sliding a finger off
  doesn't leave the original up; a finger waits a beat first, so a scroll that starts there
  lets go before anything shows. The keyboard holds it with Space or Enter. No long-press menu, so
  the original can't be saved from here. While the planned phone app sees a recording (locked),
  the empty frame says why it stays empty instead.
*/
export function HoldToSee({
  radius = 'xl',
  place = 'corner',
  className,
}: {
  radius?: keyof typeof CORNER
  /** corner: over the fixed copy; center: over an empty frame, which it fills */
  place?: 'corner' | 'center'
  className?: string
}) {
  const g = useGuard()
  const { setShown } = g
  const holder = React.useRef(0)
  // taken away while held (the answer came), the button never hears the release: leaving is one, before the next paint
  React.useLayoutEffect(() => () => setShown(false), [setShown])
  if (!g.on) return null
  if (g.locked)
    return place === 'center' ? (
      <div className={cn('pointer-events-none absolute inset-0 flex flex-col items-center justify-center gap-2 p-3', className)}>
        <EyeOff aria-hidden className="size-6 text-ink-2" strokeWidth={1.75} />
        <span className="text-balance text-center text-small text-ink-2">Hidden while recording</span>
      </div>
    ) : null
  const release = () => setShown(false)
  // a second finger that comes and goes doesn't end the first one's hold
  const letGo = (e: React.PointerEvent) => void (e.pointerId === holder.current && release())
  const hold = {
    ref: keepHold,
    onPointerDown: (e: React.PointerEvent<HTMLButtonElement>) => {
      if (e.button !== 0 || g.shown) return
      holder.current = e.pointerId
      e.currentTarget.setPointerCapture(e.pointerId)
      // a finger may be starting a scroll, which cancels the pointer: wait a beat
      setShown(true, e.pointerType === 'mouse' ? 0 : 120)
    },
    onPointerUp: letGo,
    onPointerCancel: letGo,
    onLostPointerCapture: letGo,
    onKeyDown: (e: React.KeyboardEvent) => {
      if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) {
        e.preventDefault()
        setShown(true)
      }
    },
    onKeyUp: (e: React.KeyboardEvent) => {
      if (e.key === ' ' || e.key === 'Enter') release()
    },
    onBlur: release,
    onContextMenu: (e: React.MouseEvent) => e.preventDefault(),
  }
  if (place === 'center')
    return (
      <button
        type="button"
        aria-pressed={g.shown}
        {...hold}
        className={cn(
          // a vertical swipe still scrolls the page (and lets go); a still press holds
          'absolute inset-0 z-10 flex touch-pan-y select-none items-center justify-center p-3 outline-none [-webkit-touch-callout:none]',
          'focus-visible:shadow-[inset_0_0_0_2px_var(--focus)]',
          radius === 'xl' ? 'rounded-xl' : undefined,
          className,
        )}
      >
        <span
          className={cn(
            'flex flex-col items-center gap-2.5 transition-opacity duration-[var(--dur-press)]',
            g.shown && 'opacity-0',
          )}
        >
          <span className="grid size-12 place-items-center rounded-full bg-ink-1 text-page">
            <Eye aria-hidden className="size-5" strokeWidth={1.75} />
          </span>
          <span className="text-balance text-center text-small font-medium text-ink-1">Hold to see original</span>
        </span>
      </button>
    )
  return (
    <button
      type="button"
      aria-pressed={g.shown}
      {...hold}
      className={cn(
        'absolute left-0 top-0 z-10 inline-flex min-h-9 touch-pan-y select-none items-center gap-1.5 px-3 text-[13px] font-semibold leading-[18px] tracking-[-0.005em] [-webkit-touch-callout:none]',
        'bg-ink-1 text-page outline-none transition-colors duration-[var(--dur-press)] focus-visible:shadow-[inset_0_0_0_2px_currentColor]',
        // a finger-sized target without a bigger label: the hit area runs on past the label's edges
        'after:absolute after:-bottom-2 after:-right-2 after:left-0 after:top-0',
        CORNER[radius],
        className,
      )}
    >
      <Eye aria-hidden className="size-[15px]" strokeWidth={2} />
      <span>{g.shown ? 'Showing original' : 'Hold to see original'}</span>
    </button>
  )
}
