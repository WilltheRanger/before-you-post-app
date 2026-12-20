import * as React from 'react'

/*
  The hand-over from the hero to the curved row (the owner, Dec 20: the jump between them looked
  odd, and the first fix, the hero's photo flying into the row, didn't land; the owner picked this
  from three). The hero holds still and the row's section slides up over it like a sheet, its top
  edge cut at 6 degrees, the angle of the hero band and the navy band. As the sheet covers it the
  hero dims, down to 20%, and a soft shadow shows along the sheet's edge. Nothing shrinks or flies.

  Layout does the moving: the hero is position: sticky, so it stops and the sheet simply scrolls
  over it. Where the hero fits on screen (side by side, on wider screens) it stops where it is,
  just under the nav. Where it is taller than the screen (stacked, on phones) it stops later, once
  its bottom has reached the screen's bottom and its buttons have scrolled away under the top
  edge, so the sheet covers only the photo and a dimmed "Fix a photo" never rides up under the nav
  looking disabled (the reviewer, Dec 20). The photo fades out over the last third of it still
  showing, so as the slanted edge passes its straight top edge no sliver of it peeks out.

  This hook sets the pin, the slant (--slant, the sheet's rise across its width) and, once a frame
  while the page scrolls, the dimming, the photo's fade, the edge's shadow and the sheet's paper,
  from how far up the visible hero (below the nav) the sheet's edge has come. Opacity only.

  The sheet's paper fades in over its first 40 px of overlap. At rest it is clear, because the
  hero photo's long shadow reaches a little past the hero, and an opaque sheet would cut it off
  along the slanted edge before anything moves.

  Off (reduced motion), nothing pins or dims: the sheet keeps its slanted edge and follows the hero.
*/

const SLOPE = Math.tan((6 * Math.PI) / 180)
const DIM = 0.8
const PHOTO_FADE = 1 / 3 // the photo fades over the last third of it still showing

// An element's top within an ancestor, from layout offsets (unaffected by transforms or the pin).
function topWithin(el: HTMLElement, ancestor: HTMLElement) {
  let y = 0
  for (let e: HTMLElement | null = el; e && e !== ancestor; e = e.offsetParent as HTMLElement | null) y += e.offsetTop
  return y
}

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
    const cta = hero?.querySelector<HTMLElement>('[data-hero-cta]') ?? null
    const photo = hero?.querySelector<HTMLElement>('[data-hero-photo]') ?? null
    const header = document.querySelector('header')

    let slant = 0
    let width = -1
    let raf = 0
    let navBottom = 0

    const frame = () => {
      raf = 0
      if (!hero) return
      const p = pn.getBoundingClientRect()
      const s = sh.getBoundingClientRect()
      // The part of the hero below the nav, and how far up it the sheet's edge (its middle) has come.
      const top = Math.max(p.top, navBottom)
      const span = Math.max(p.bottom - top, 1)
      const covered = Math.min(1, Math.max(0, (p.bottom - (s.top + slant / 2)) / span))
      if (covered === 0) {
        hero.style.opacity = ''
        if (photo) photo.style.opacity = ''
      } else {
        hero.style.opacity = (1 - DIM * covered).toFixed(3)
        if (photo) {
          // How much of the photo still shows at its left side, where the edge sits lowest.
          const r = photo.getBoundingClientRect()
          const at = s.top + slant * (1 - (r.left - s.left) / Math.max(s.width, 1))
          const showing = (at - r.top) / Math.max(r.height, 1)
          photo.style.opacity = Math.min(1, Math.max(0, showing / PHOTO_FADE)).toFixed(3)
        }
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
      navBottom = header ? header.getBoundingClientRect().bottom : 0
      const natural = st.getBoundingClientRect().top + window.scrollY // where the hero sits in the page
      const h = pn.offsetHeight
      const room = window.innerHeight
      let at = natural
      if (h > room - natural) {
        // Taller than the screen: stop once the bottom is on screen and the buttons are gone.
        const gone = cta ? -(topWithin(cta, pn) + cta.offsetHeight) : room - h
        at = Math.min(room - h, gone)
      }
      pn.style.top = `${at}px`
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
      if (hero) hero.style.opacity = ''
      if (photo) photo.style.opacity = ''
      if (edge) edge.style.opacity = ''
      if (fill) fill.style.opacity = ''
    }
  }, [stack, pin, sheet, enabled])
}
