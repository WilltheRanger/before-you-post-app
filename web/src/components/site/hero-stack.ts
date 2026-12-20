import * as React from 'react'

/*
  The hand-over from the hero to the curved row (the owner, Dec 20: the jump between them looked
  odd, and the first fix, the hero's photo flying into the row, didn't land; the owner picked this
  from three). The hero's photo and band hold still and the row's section slides up over them like
  a sheet, its top edge cut at 6 degrees, the angle of the hero band and the navy band, with a soft
  shadow along that edge. The copy (headline, lead, buttons) keeps scrolling like the rest of the
  page, so the edge never reaches it. Nothing dims, shrinks or flies (the owner, Dec 20: a hero
  greyed out and sliced across its lead by the edge, at 1900 px wide, looked broken).

  Layout does the moving: the hero is position: sticky, so it stops and the sheet simply scrolls
  over it. Where the hero fits on screen (side by side, on wider screens) it stops where it is,
  just under the nav. Where it is taller than the screen (stacked, on phones) it stops later, once
  its bottom has reached the screen's bottom and its buttons have scrolled away under the top
  edge, so the sheet covers only the photo (the reviewer, Dec 20). The photo fades out as the sheet covers its top half,
  and is gone while a quarter of it still shows: the tag above its street sign sits a fifth of the
  way down, so the edge never cuts a white tag in two on a half-faded photo, and as the slanted
  edge passes the photo's straight top edge no sliver of it peeks out.

  The copy moves on with the page through a scroll-driven animation (hero-copy in globals.css):
  across the scroll range the hero holds still, it moves up by exactly that range, so it runs with
  the scroll itself and never lags. Where scroll timelines don't exist, each block of copy fades out
  just before the edge reaches it instead.

  This hook sets the pin, the copy's range (--copy-from, --copy-to), the slant (--slant, the
  sheet's rise across its width) and, once a frame while the page scrolls, the photo's fade, the
  edge's shadow and the sheet's paper, from how far up the hero the sheet's edge has come.

  The sheet's paper fades in over its first 40 px of overlap. At rest it is clear, because the
  hero photo's long shadow reaches a little past the hero, and an opaque sheet would cut it off
  along the slanted edge before anything moves.

  Off (reduced motion), nothing pins or moves: the sheet keeps its slanted edge and follows the hero.
*/

const SLOPE = Math.tan((6 * Math.PI) / 180)
// Where the browser can tie an animation to the page's scroll, the hero's copy keeps scrolling on
// the compositor. Elsewhere it fades out over COPY_FADE px before the sheet's edge reaches it.
const SCROLL_TIMELINE = typeof CSS !== 'undefined' && CSS.supports('animation-timeline', 'scroll()')
const COPY_FADE = 72
// The share of the photo still showing where its fade starts, and where it is gone.
const PHOTO_FADE = [0.5, 0.25] as const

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
    const copy = hero && !SCROLL_TIMELINE ? [...hero.querySelectorAll<HTMLElement>('[data-hero-copy]')] : []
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
      // The edge's height at x: it climbs from left to right.
      const edgeAt = (x: number) => s.top + slant * (1 - (x - s.left) / Math.max(s.width, 1))
      if (covered === 0) {
        if (photo) photo.style.opacity = ''
        for (const el of copy) {
          el.style.opacity = ''
          el.style.visibility = ''
        }
      } else {
        // Without scroll timelines: each block of copy (headline, lead, buttons) fades as the edge
        // nears its bottom right corner, where the edge meets it first, and is gone before it gets there.
        for (const el of copy) {
          const r = el.getBoundingClientRect()
          const o = Math.min(1, Math.max(0, (edgeAt(r.right) - r.bottom) / COPY_FADE))
          el.style.opacity = o.toFixed(3)
          el.style.visibility = o === 0 ? 'hidden' : ''
        }
        if (photo) {
          // How much of the photo still shows at its left side, where the edge sits lowest.
          const r = photo.getBoundingClientRect()
          const showing = (edgeAt(r.left) - r.top) / Math.max(r.height, 1)
          const [from, gone] = PHOTO_FADE
          photo.style.opacity = Math.min(1, Math.max(0, (showing - gone) / (from - gone))).toFixed(3)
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
      if (SCROLL_TIMELINE) {
        // The scroll range over which the hero holds still: from where it pins to where the stack's
        // end lets it go. The copy moves up by exactly that much across it (globals.css, hero-copy).
        const from = Math.max(0, natural - at)
        st.style.setProperty('--copy-from', `${from.toFixed(1)}px`)
        st.style.setProperty('--copy-to', `${(from + Math.max(0, st.offsetHeight - h)).toFixed(1)}px`)
        st.setAttribute('data-copy-scroll', '')
      }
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
      st.removeAttribute('data-copy-scroll')
      st.style.removeProperty('--copy-from')
      st.style.removeProperty('--copy-to')
      if (photo) photo.style.opacity = ''
      for (const el of copy) {
        el.style.opacity = ''
        el.style.visibility = ''
      }
      if (edge) edge.style.opacity = ''
      if (fill) fill.style.opacity = ''
    }
  }, [stack, pin, sheet, enabled])
}
