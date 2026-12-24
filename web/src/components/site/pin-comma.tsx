import * as React from 'react'
import { useReducedMotion } from '@/lib/use-media'

/*
  The headline's comma is the logo: a map pin bent into a comma. On load the pin drops in, stands on
  the line, and its point swings round into the comma's tail. Drawn from the logo's own outline
  (logo.tsx), so where it comes to rest is the mark itself.

  Both shapes are the same four pieces, the ball and two curves to the point, so every number moves
  in a straight line from one to the other: angles where the curves leave the ball, then the curves.

  Under 24px the mark has no hole (the logo's own rule), and on a phone the comma is smaller than that.
  The pin still needs its hole to read as a pin, so there the hole closes up as the tail bends.
*/
const PIN = { from: 21.89, to: 158.11, a: [34.4, 54.1, 41.2, 71.1, 48, 88], b: [54.8, 71.1, 61.6, 54.1] }
const COMMA = { from: 0, to: 140.285, a: [42.32, 56.6, 40.53, 76.67, 27.053, 88], b: [52.65, 79.73, 70, 55.9] }

/** t: 0 is the pin and 1 the comma. r: the hole's radius, 8 in the mark. */
function bend(t: number, r = 8) {
  const mix = (a: number, b: number) => +(a + (b - a) * t).toFixed(2)
  const on = (deg: number) => {
    const r = (deg * Math.PI) / 180
    return `${(48 + 22 * Math.cos(r)).toFixed(2)} ${(29 + 22 * Math.sin(r)).toFixed(2)}`
  }
  const start = on(mix(PIN.from, COMMA.from))
  const a = PIN.a.map((v, i) => mix(v, COMMA.a[i])).join(' ')
  const b = PIN.b.map((v, i) => mix(v, COMMA.b[i])).join(' ')
  const hole = `M${48 + r} 29A${r} ${r} 0 0 0 ${48 - r} 29A${r} ${r} 0 0 0 ${48 + r} 29Z`
  return `M${start}A22 22 0 1 0 ${on(mix(PIN.to, COMMA.to))}C${a}C${b} ${start}Z${hole}`
}

const LANDS = 980 // ms after it appears: the drop's delay and length (.pin-drop in globals.css)
const SWING = 620
const SMALL = '(max-width: 47.99rem)' // the headline's own step, Tailwind's md

export function PinComma({ still }: { still: boolean }) {
  const reduced = useReducedMotion() || still
  const path = React.useRef<SVGPathElement>(null)
  React.useEffect(() => {
    const el = path.current
    if (!el || reduced) return
    const small = window.matchMedia(SMALL).matches
    let raf = 0
    const t0 = performance.now() + LANDS
    const tick = (now: number) => {
      const p = Math.min(1, Math.max(0, (now - t0) / SWING))
      // swings past the comma once and settles, like something springy that was let go
      const t = 1 - Math.exp(-5.2 * p) * Math.cos(7.4 * p)
      if (p < 1) {
        el.setAttribute('d', bend(t, small ? Math.max(0.01, 8 * (1 - t)) : 8))
        raf = requestAnimationFrame(tick)
      } else {
        el.setAttribute('d', bend(1))
        el.setAttribute('data-landed', '')
      }
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [reduced])
  return (
    <span className="relative inline-block h-0 w-[0.27em]">
      <span className="sr-only">,</span>
      {/* the ball stands on the baseline and the tail hangs under it, where a comma's would */}
      <svg aria-hidden viewBox="26 7 44 81" fill="currentColor" className="pin-drop absolute left-[0.045em] top-[-0.26em] h-[0.48em] w-auto overflow-visible">
        <path ref={path} d={bend(reduced ? 1 : 0)} data-landed={reduced ? '' : undefined} className="[fill-rule:evenodd] max-md:data-landed:[fill-rule:nonzero]" />
      </svg>
    </span>
  )
}
