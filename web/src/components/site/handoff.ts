import * as React from 'react'

/*
  The hand-off from the hero into the curved row (the owner's ask, Dec 20: the jump from the header
  to the carousel looked weird). The row starts still, with an empty slot at its centre. As the page
  scrolls, the hero's photo lifts off, stays with the reader while the row comes up, shrinks from
  portrait to the row's 16:9 and drops into the slot. Then the row starts to stream, carrying it away.

  Scroll-linked and reversible until it lands: scroll back up and the photo goes back to the hero.
  It lands once per visit; after that the hero's photo is back in its place (by then off-screen) and
  the row keeps streaming. Under reduced motion none of this runs: the row holds still, its slot filled.

  The path is drawn in the viewport. A is the photo where it sits when the flight starts (s0, its top
  just under the nav); B is the slot where it will be when the flight ends (s1, the slot near the
  middle of the screen and the hero photo's own place scrolled out of sight). With t = (scroll − s0) /
  (s1 − s0), the photo's size, crop and left-right place follow a fast-out curve, and its height on
  screen a slow in-out one: it gets small and centred while it is still above the row, then settles
  into the slot, so it never sweeps across the tiles either side. Everything is measured each frame,
  so a resize or a late font mid-flight can't leave it stranded.
*/

type Box = { cx: number; cy: number; w: number; h: number }

const clamp01 = (x: number) => Math.min(1, Math.max(0, x))
const ease = (t: number) => (1 - Math.cos(Math.PI * t)) / 2 // in and out: the height on screen
const early = (t: number) => 1 - (1 - t) ** 3 // fast out: size, crop and left-right
const mix = (a: number, b: number, t: number) => a + (b - a) * t

export function useHandoff({
  hero,
  row,
  enabled,
  onLift,
  onLand,
}: {
  hero: React.RefObject<HTMLElement | null>
  row: React.RefObject<HTMLElement | null>
  enabled: boolean
  onLift: (lifted: boolean) => void
  onLand: () => void
}) {
  const lift = React.useRef(onLift)
  const land = React.useRef(onLand)
  lift.current = onLift
  land.current = onLand

  React.useLayoutEffect(() => {
    const heroEl = hero.current
    const rowEl = row.current
    if (!enabled || !heroEl || !rowEl) return
    const part = (name: string) => heroEl.querySelector<HTMLElement>(`[data-flight="${name}"]`)
    const mover = part('mover')
    const shade = part('shade')
    const frame = part('frame')
    const picture = part('picture')
    const layout = mover?.parentElement
    if (!mover || !shade || !frame || !picture || !layout) return

    let raf = 0
    let lifted = false
    let done = false

    const rest = () => {
      for (const el of [mover, shade, frame, picture]) el.removeAttribute('style')
    }

    const measure = () => {
      const slot = rowEl.querySelector<HTMLElement>('[data-hold]')
      if (!slot) return null
      const sy = window.scrollY
      const c = layout.getBoundingClientRect()
      const t = slot.getBoundingClientRect()
      const nav = document.querySelector('header')?.firstElementChild?.getBoundingClientRect().bottom ?? 0
      const card: Box & { top: number; bottom: number } = {
        cx: c.left + c.width / 2,
        cy: c.top + sy + c.height / 2,
        w: c.width,
        h: c.height,
        top: c.top + sy,
        bottom: c.bottom + sy,
      }
      const target: Box = { cx: t.left + t.width / 2, cy: t.top + sy + t.height / 2, w: t.width, h: t.height }
      const s0 = Math.max(0, card.top - nav - 16)
      const s1 = Math.max(target.cy - window.innerHeight / 2, card.bottom + 8, s0 + 240)
      return { card, target, s0, s1 }
    }

    const update = () => {
      raf = 0
      if (done) return
      const m = measure()
      if (!m) return
      const { card, target, s0, s1 } = m
      const s = window.scrollY
      const t = clamp01((s - s0) / (s1 - s0))
      if (t >= 1) {
        done = true
        window.removeEventListener('scroll', schedule)
        window.removeEventListener('resize', schedule)
        land.current() // the row shows its slot and starts; the layout effect below puts the photo back
        return
      }
      if (t > 0 !== lifted) {
        lifted = t > 0
        lift.current(lifted)
      }
      if (t === 0) {
        rest()
        return
      }
      const e = early(t)
      const A: Box = { cx: card.cx, cy: card.cy - s0, w: card.w, h: card.h }
      const B: Box = { cx: target.cx, cy: target.cy - s1, w: target.w, h: target.h }
      const w = mix(A.w, B.w, e)
      const h = mix(A.h, B.h, e)
      const k = w / card.w // one scale for the whole photo
      const crop = (card.h - h / k) / 2 // cut from the top and the bottom, before scaling
      const dx = mix(A.cx, B.cx, e) - card.cx
      const dy = mix(A.cy, B.cy, ease(t)) - (card.cy - s)
      const radius = `${(mix(16, 8, e) / k).toFixed(2)}px` // 16 px on the card, 8 px on a tile
      mover.style.transform = `translate3d(${dx.toFixed(2)}px, ${dy.toFixed(2)}px, 0) scale(${k.toFixed(4)})`
      mover.style.setProperty('--overlay', (1 - clamp01(t / 0.25)).toFixed(3))
      for (const el of [shade, frame]) {
        el.style.top = `${crop.toFixed(2)}px`
        el.style.bottom = `${crop.toFixed(2)}px`
        el.style.borderRadius = radius
      }
      shade.style.opacity = (1 - clamp01((t - 0.4) / 0.6)).toFixed(3) // a tile has no shadow
      picture.style.top = `${(-crop).toFixed(2)}px`
      picture.style.height = `${card.h.toFixed(2)}px`
    }

    const schedule = () => {
      if (!raf) raf = requestAnimationFrame(update)
    }

    update() // on load the page may already be part way down, or past the row
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule)
    return () => {
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      rest()
    }
  }, [enabled, hero, row])
}
