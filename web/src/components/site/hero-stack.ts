import * as React from 'react'

/*
  The hand-over from the hero to the curved row (the owner, Dec 20: the jump between them looked
  odd, and the first fix, the hero's photo flying into the row, didn't land). The hero holds still
  and the row's section slides up over it like a sheet, its top edge cut at 6 degrees, the angle of
  the hero band and the navy band. As the sheet covers it, the hero sinks back a little: it shrinks
  by up to 4% and fades to 30%, and a soft shadow shows along the sheet's edge.

  Layout does the moving: the hero is position: sticky, so it stops once all of it is on screen
  (just under the nav when it fits, its bottom on the screen's bottom when it is taller), and the
  sheet simply scrolls over it. This hook sets the pin, the slant (--slant, the sheet's rise across
  its width) and, once a frame while the page scrolls, the hero's sink and the edge's shadow, both
  from how much of the hero the sheet covers. Transform and opacity only.

  The sheet's paper fades in over its first 40 px of overlap. At rest it is clear, because the
  hero photo's long shadow reaches a little past the hero, and an opaque sheet would cut it off
  along the slanted edge before anything moves.

  Off (reduced motion), nothing pins or sinks: the sheet keeps its slanted edge and follows the hero.
*/

const SLOPE = Math.tan((6 * Math.PI) / 180)
const SHRINK = 0.04
const FADE = 0.7

export function useHeroStack({
  stack,
  pin,
  sheet,
  enabled,
}: {
  stack: React.RefObject<HTMLElement | null>
  pin: React.RefObject<HTMLElement | null>
  sheet: React.RefObject<HTMLElement | null>
  enabled: boolean
}) {
  React.useLayoutEffect(() => {
    const st = stack.current
    const pn = pin.current
    const sh = sheet.current
    if (!st || !pn || !sh) return
    const hero = pn.firstElementChild as HTMLElement | null
    const edge = sh.querySelector<HTMLElement>('[data-sheet-edge]')
    const fill = sh.querySelector<HTMLElement>('[data-sheet-fill]')

    let slant = 0
    let width = -1
    let raf = 0

    const frame = () => {
      raf = 0
      if (!hero) return
      const p = pn.getBoundingClientRect()
      const s = sh.getBoundingClientRect()
      // The part of the hero on screen, and how far up it the sheet's edge has come (its middle).
      const top = Math.max(p.top, 0)
      const span = Math.max(p.bottom - top, 1)
      const covered = Math.min(1, Math.max(0, (p.bottom - (s.top + slant / 2)) / span))
      if (covered === 0) {
        hero.style.transform = ''
        hero.style.opacity = ''
      } else {
        hero.style.transform = `scale(${(1 - SHRINK * covered).toFixed(4)})`
        hero.style.opacity = (1 - FADE * covered).toFixed(3)
      }
      if (edge) edge.style.opacity = Math.min(1, covered * 4).toFixed(3)
      if (fill) fill.style.opacity = Math.min(1, Math.max(0, (p.bottom - s.top) / 40)).toFixed(3)
    }
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(frame)
    }

    const measure = () => {
      const w = sh.offsetWidth
      slant = w * SLOPE
      st.style.setProperty('--slant', `${slant.toFixed(1)}px`)
      if (!enabled) return
      // Phones resize the window as the address bar comes and goes: keep the pin where it was
      // unless the width changed, so the hero doesn't jump mid-scroll.
      if (w === width) return frame()
      width = w
      const natural = st.getBoundingClientRect().top + window.scrollY // where the hero sits in the page
      pn.style.top = `${Math.min(natural, window.innerHeight - pn.offsetHeight)}px`
      frame()
    }

    measure()
    const ro = new ResizeObserver(() => {
      width = -1
      measure()
    })
    ro.observe(pn)
    ro.observe(sh)
    window.addEventListener('resize', measure)
    if (enabled) window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', measure)
      window.removeEventListener('scroll', onScroll)
      cancelAnimationFrame(raf)
      pn.style.top = ''
      if (hero) {
        hero.style.transform = ''
        hero.style.opacity = ''
      }
      if (edge) edge.style.opacity = ''
      if (fill) fill.style.opacity = ''
    }
  }, [stack, pin, sheet, enabled])
}
