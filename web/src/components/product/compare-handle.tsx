import * as React from 'react'
import { Slider } from 'radix-ui'
import { ChevronsLeftRight } from 'lucide-react'
import { isIPhone } from '@/lib/tap'
import { cn } from '@/lib/utils'

// The other presses are the browser's: a second finger zooms, the right button (on a Mac also the left one with
// Ctrl) opens its menu, and the wheel pressed down scrolls
const ours = (e: React.PointerEvent) => e.isPrimary && !e.button && !e.ctrlKey
// Radix passes over an event marked like this, while the browser and the rest of the page still have it
const leave = (e: React.PointerEvent) => void (e.defaultPrevented = true)

const SLIP = 8 // px, as far as a finger rolls in a tap, or to the side before it scrolls
const EDGE = 24 // px, where Safari on an iPhone takes a finger for its swipe back

/*
  What the divider of compare-slider.tsx is dragged by: a Radix Slider over the whole photo, so arrows, Home/End and
  screen readers work. `take` hears that somebody has hold of it, and where the divider should go.
*/
export function CompareHandle({ pos, wait, take }: { pos: number; wait: boolean; take: (to?: number) => void }) {
  // a finger that has just come down, and where the divider would go for it: it may be about to scroll the page
  const finger = React.useRef<{ x: number; y: number; at: number; slip: number; to?: number } | null>(null)
  const tap = React.useRef<typeof finger.current>(null)
  const busy = React.useRef(0) // when the page last moved, or a second finger came down on it
  const [zoomed, setZoomed] = React.useState(false)
  React.useEffect(() => {
    const view = window.visualViewport // what a finger moves on a zoomed page
    const zoom = () => setZoomed(!!view && view.scale > 1.01)
    const scroll = (e: Event) => (busy.current = e.timeStamp)
    const second = (e: PointerEvent) => {
      if (e.isPrimary) return
      busy.current = e.timeStamp
      if (finger.current) finger.current.slip = Infinity // the first one is there to zoom as well
    }
    zoom()
    view?.addEventListener('resize', zoom)
    view?.addEventListener('scroll', scroll)
    window.addEventListener('scroll', scroll, { passive: true })
    window.addEventListener('pointerdown', second, true)
    return () => {
      view?.removeEventListener('resize', zoom)
      view?.removeEventListener('scroll', scroll)
      window.removeEventListener('scroll', scroll)
      window.removeEventListener('pointerdown', second, true)
    }
  }, [])
  const tapped = () => {
    if (tap.current) take(tap.current.to)
    tap.current = null
  }
  const [held, setHeld] = React.useState(false)
  // pulled all the way to the edge of an iPhone's screen, the divider can be pulled back from there
  const root = React.useRef<HTMLSpanElement>(null)
  const now = React.useRef(pos)
  now.current = pos
  React.useEffect(() => {
    const el = root.current
    if (!el || !isIPhone()) return
    const keep = (e: TouchEvent) => {
      const { clientX: x } = e.touches[0]
      if (x < EDGE ? now.current < 6 : x > window.innerWidth - EDGE && now.current > 94) e.preventDefault()
    }
    el.addEventListener('touchstart', keep, { passive: false })
    return () => el.removeEventListener('touchstart', keep)
  }, [])
  return (
    <Slider.Root
      ref={root}
      value={[pos]}
      onValueChange={([v]) => {
        if (!finger.current) return take(v)
        finger.current.to = v
        // Radix has just focused the handle, and a browser that doesn't know its `focusVisible` would show it
        if (wait) (document.activeElement as HTMLElement | null)?.blur()
      }}
      /*
        On a phone the photo is most of the screen, so a finger moving up or down on it scrolls the page, and two
        zoom it (Radix keeps every drag for itself unless told otherwise). The divider goes to a finger once that
        moves sideways, or has tapped. On a zoomed page a finger looks around, and only the handle can be pulled.
      */
      style={{ touchAction: zoomed ? 'auto' : 'pan-y pinch-zoom' }}
      onPointerDownCapture={(e) => {
        if (ours(e)) setHeld(true) // before Radix hears the press, so that it lands under the hand too
      }}
      onLostPointerCapture={(e) => {
        if (!e.isPrimary) return leave(e)
        setHeld(false)
      }}
      onPointerDown={(e) => {
        if (!ours(e)) return leave(e)
        // the handle goes along at once; elsewhere the divider would leap to the finger, so that has to mean it
        const slip = (e.target as Element).closest('[role=slider]') ? 0 : zoomed ? Infinity : SLIP
        finger.current = e.pointerType === 'mouse' ? null : { x: e.clientX, y: e.clientY, at: e.timeStamp, slip }
        if (!finger.current) take()
      }}
      onPointerMove={(e) => {
        if (!e.isPrimary) return leave(e)
        const f = finger.current
        if (f && Math.abs(e.clientX - f.x) > Math.max(f.slip, Math.abs(e.clientY - f.y))) finger.current = null
      }}
      onPointerUp={(e) => {
        if (!e.isPrimary) return leave(e)
        tap.current = finger.current
        finger.current = null
        if (!tap.current) busy.current = 0 // it has pulled, and the page stands still
        // Chrome makes no click for a while after a quick pull, so on a page at rest for half a second the lift will do
        else if (tap.current.at - busy.current > 500) tapped()
      }}
      onPointerCancel={(e) => {
        if (e.isPrimary) finger.current = null
      }}
      // a browser holds back the click of a finger that only stopped the gliding page
      onClick={tapped}
      min={0}
      max={100}
      step={held ? 0.1 : 1} // the keys go by whole percents
      thumbAlignment="center" // the handle stays on the line
      aria-label="Compare original and fixed photo"
      className="absolute inset-0 flex cursor-ew-resize items-center @container-size"
    >
      <Slider.Track className="relative h-full grow">
        <Slider.Range className="absolute h-full" />
      </Slider.Track>
      <Slider.Thumb
        aria-label="Divider between original and fixed"
        aria-valuenow={Math.round(pos)}
        className={cn(
          'relative grid size-10 touch-pan-y touch-pinch-zoom place-items-center rounded-full bg-white text-[#0a2540] outline-none',
          // a finger can take the line above and below it as well
          !zoomed && 'after:absolute after:inset-x-0 after:top-1/2 after:h-[100cqh] after:-translate-y-1/2 pointer-fine:after:hidden',
          wait && 'pointer-events-none opacity-0 focus-visible:opacity-100',
          'shadow-[0_0_0_1px_rgb(10_37_64/0.08),0_2px_4px_rgb(10_37_64/0.12),0_8px_20px_-4px_rgb(10_37_64/0.28)] transition-[box-shadow,opacity] duration-[var(--dur-press)] ease-[var(--ease)]',
          'focus-visible:shadow-[0_0_0_3px_var(--brand),0_8px_20px_-4px_rgb(10_37_64/0.28)]',
        )}
      >
        <ChevronsLeftRight aria-hidden className="size-[18px]" strokeWidth={1.75} />
      </Slider.Thumb>
    </Slider.Root>
  )
}
