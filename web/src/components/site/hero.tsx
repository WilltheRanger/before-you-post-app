import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { HoverArrow } from '@/components/ui/hover-arrow'
import { ClueOutline } from '@/components/product/photo-slot'
import { VerdictChip, type ChipState } from '@/components/product/verdict-chip'
import { PinComma } from '@/components/site/pin-comma'
import { PORCH, PorchSigns } from '@/components/site/porch-signs'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import behindSigns from '@/assets/photos/night/behind-signs.webp'
import behindNumber from '@/assets/photos/night/behind-number.webp'

const porch = getSample('porch')
// the clues that get swapped, in the order they are found (the skyline is left as it is, so it isn't outlined here)
const ORDER = ['Street sign', 'Cross street', 'House number']
const marked = porch.clues.filter((c) => c.rect && ORDER.includes(c.type)).sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type))

/*
  Hero (option A "Dusk horizon", the owner's pick, Dec 20): a dusk sky fills the whole top of the
  page, from behind the frosted nav down to one hard edge that rises 6 degrees, the angle of the
  slants further down. The words sit on the sky in white; the one real photo on the right breaks out
  over the edge onto the paper and shows the whole idea in a few seconds: the clues get outlined, come
  out of the photo, turn over and go back in as stand-ins, and the label in its corner lands on "Far off". The sky runs from
  navy through indigo to an orange horizon along the edge (warmed toward orange at the owner's ask),
  with light film grain; the grain stays still while the sky drifts. Nothing pins: it scrolls away
  with the page.
*/
export function Hero() {
  const heroRef = React.useRef<HTMLElement>(null)
  const cardRef = React.useRef<HTMLDivElement>(null)
  const bandRef = React.useRef<HTMLDivElement>(null)
  const markRef = React.useRef<HTMLDivElement>(null)
  useSky(heroRef, cardRef, bandRef, markRef)
  return (
    <section ref={heroRef} aria-labelledby="hero-title" className="relative isolate">
      {/* the nav keeps its dark glass while the sky is behind it, until the edge passes it halfway across */}
      <div ref={markRef} aria-hidden data-nav-dark className="pointer-events-none absolute inset-x-0" />
      <div ref={bandRef} aria-hidden className="grain intro-band pointer-events-none absolute inset-x-0 -z-10 overflow-hidden opacity-0 [--grain:0.16]">
        <div className="absolute -inset-x-[14%] -inset-y-[6%] animate-[band-drift_22s_ease-in-out_infinite_alternate] motion-reduce:animate-none" />
      </div>
      <div className="mx-auto grid max-w-[1344px] items-center gap-12 px-6 pb-14 pt-10 md:px-12 md:pb-16 md:pt-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)] lg:gap-16 lg:pb-12 lg:pt-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,472px)] xl:gap-28">
        <div data-copy className="scheme-night flex flex-col items-start gap-6">
          <h1
            id="hero-title"
            className="intro text-[40px] font-semibold leading-[44px] tracking-[-0.03em] text-white md:text-display md:leading-[62px] md:tracking-[-0.035em] lg:text-[54px] lg:leading-[58px] min-[68.75rem]:text-display min-[68.75rem]:leading-[62px] xl:text-[72px] xl:leading-[74px] xl:tracking-[-0.04em]"
          >
            Post the{' '}
            <span className="whitespace-nowrap">
              photo
              <PinComma />
            </span>{' '}
            not your address
          </h1>
          <p className="intro max-w-[31rem] text-lead text-[#c9d6ff] [--i:1]">
            Before You Post quietly swaps out what gives your place away, like a house number or a street sign, so the photo is
            ready to post.
          </p>
          <div data-links className="intro flex flex-wrap items-center gap-x-7 gap-y-4 pt-2 [--i:2]">
            <Button asChild size="lg">
              <Link href="/check">Fix a photo</Link>
            </Button>
            <Link
              href="/check?sample=porch"
              className="group inline-flex items-center gap-2 rounded-sm text-lead font-medium text-white transition-colors duration-[var(--dur-press)] hover:text-[#c9d6ff]"
            >
              Try this photo
              <HoverArrow />
            </Link>
          </div>
        </div>
        <HeroPhoto ref={cardRef} />
      </div>
    </section>
  )
}

/*
  The sky's shape and colours come from measurements. Its edge clears the words by at least 72px at
  the end of their column, sits at least 96px under the links, and crosses the photo below its
  middle (74% of the way down beside the words, 42% when the photo sits under them), so the photo
  always breaks out over it. The colour bands lie parallel to the edge (174 degrees), so the orange
  horizon runs along all of it, and the warm part starts only under the links: the words always sit
  on blue. The sky layer is 128% by 112% of the band, so it can drift without showing its ends.
*/
const RAD = (6 * Math.PI) / 180
const K = Math.tan(RAD)
const SIN = Math.sin(RAD)
const COS = Math.cos(RAD)

function useSky(
  heroRef: React.RefObject<HTMLElement | null>,
  cardRef: React.RefObject<HTMLDivElement | null>,
  bandRef: React.RefObject<HTMLDivElement | null>,
  markRef: React.RefObject<HTMLDivElement | null>,
) {
  React.useLayoutEffect(() => {
    const hero = heroRef.current
    const card = cardRef.current
    const band = bandRef.current
    const mark = markRef.current
    const sky = band?.firstElementChild as HTMLElement | null
    const copy = hero?.querySelector<HTMLElement>('[data-copy]')
    const link = hero?.querySelector<HTMLElement>('[data-links]')?.lastElementChild as HTMLElement | null
    if (!hero || !card || !band || !mark || !sky || !copy || !link) return
    const place = () => {
      // Layout sizes, not boxes on screen, so the entrance's transforms never bend the sky.
      const w = hero.offsetWidth
      // The hero's distance from the top of the page: the sky starts there, behind the nav.
      const top = hero.getBoundingClientRect().top + window.scrollY
      const at = (el: HTMLElement) => {
        let x = 0
        let y = top
        for (let e: HTMLElement | null = el; e && e !== hero; e = e.offsetParent as HTMLElement | null) {
          x += e.offsetLeft
          y += e.offsetTop
        }
        return { x, y }
      }
      const c = at(card)
      const t = at(copy)
      const l = at(link)
      const lx = l.x + link.offsetWidth
      const ly = l.y + link.offsetHeight
      const beside = c.x > w * 0.4
      // the edge's height at the left of the page; it rises K for every pixel to the right
      const yb = Math.max(
        t.y + copy.offsetHeight + 72 + (t.x + copy.offsetWidth) * K,
        ly + 96 + lx * K,
        c.y + card.offsetHeight * (beside ? 0.74 : 0.42) + (c.x + card.offsetWidth / 2) * K,
      )
      band.style.top = `${-top}px`
      band.style.height = `${yb}px`
      band.style.clipPath = `polygon(0 0, ${w}px 0, ${w}px ${(yb - w * K).toFixed(1)}px, 0 ${yb.toFixed(1)}px)`
      mark.style.top = `${-top}px`
      mark.style.height = `${(yb - (w * K) / 2).toFixed(1)}px`
      // how far along the sky's gradient a point of the band is
      const along = (x: number, y: number) => (x + 0.14 * w) * SIN + (y + 0.06 * yb) * COS
      const hz = along(0, yb)
      const warm = Math.max(along(lx, ly) + 6, hz - 220)
      const stop = (v: string, at: number) => `var(--dusk-${v}) ${at.toFixed(1)}px`
      sky.style.backgroundImage = `linear-gradient(174deg, ${[
        stop('navy', 0),
        stop('blue', warm * 0.55),
        stop('indigo', warm),
        stop('rose', warm + (hz - warm) * 0.45),
        stop('orange', warm + (hz - warm) * 0.8),
        stop('amber', hz),
        stop('glow', hz + 48),
      ].join(', ')})`
      band.style.opacity = '1'
    }
    place()
    const ro = new ResizeObserver(place)
    ro.observe(hero)
    ro.observe(card)
    return () => ro.disconnect()
  }, [heroRef, cardRef, bandRef, markRef])
}

/*
  One loop, about 10 seconds, only while on screen. Beats in ms: found 2600 · the clues come out of
  the photo, turn over and go back in 1900 · far off, hold 3200 · back to the original 700 ·
  checking 700 · the clues 550 (both signs at once), 650.
  It opens on "found" so the first look already shows the clues, and it rests on the fixed photo with
  nothing drawn over it. Under reduced motion it holds the outcome: the fixed photo, the swapped
  clues outlined, "Far off".
*/
type Phase = 'found' | 'fixing' | 'far' | 'reset' | 'checking' | 'scan1' | 'scan2'
const TURN = 1700
const BEATS: [Phase, number][] = [
  ['found', 2600],
  ['fixing', TURN + 200],
  ['far', 3200],
  ['reset', 700],
  ['checking', 700],
  ['scan1', 550],
  ['scan2', 650],
]
const SHOWN: Record<Phase, number> = { found: 3, fixing: 3, far: 0, reset: 0, checking: 0, scan1: 2, scan2: 3 }
const CHIP: Record<Phase, ChipState> = {
  found: porch.before,
  fixing: 'fixing',
  far: porch.after,
  reset: 'checking',
  checking: 'checking',
  scan1: 'checking',
  scan2: 'checking',
}
// what stands behind the signs and the number, in the photo's own pixels, for while they are out of it
const BEHIND = [
  { src: behindSigns, left: 8, top: 220, width: 360, height: 220 },
  { src: behindNumber, left: 655, top: 548, width: 84, height: 54 },
]

const HeroPhoto = React.forwardRef<HTMLDivElement>(function HeroPhoto(_, ref) {
  const reduced = useReducedMotion()
  const boxRef = React.useRef<HTMLDivElement>(null)
  const [beat, setBeat] = React.useState(0)
  const [inView, setInView] = React.useState(false)
  const [scale, setScale] = React.useState(0)

  React.useLayoutEffect(() => {
    const el = boxRef.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.3 })
    io.observe(el)
    const measure = () => setScale(el.offsetWidth / PORCH.w)
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => {
      io.disconnect()
      ro.disconnect()
    }
  }, [])

  React.useEffect(() => {
    if (reduced || !inView) return
    const t = window.setTimeout(() => setBeat((b) => (b + 1) % BEATS.length), BEATS[beat][1])
    return () => window.clearTimeout(t)
  }, [beat, inView, reduced])

  const phase: Phase = reduced ? 'far' : BEATS[beat][0]
  const turning = phase === 'fixing'
  // on a phone the names of the cross street and the number would touch, so the number's goes under it too
  const under = (type: string) => type === 'Cross street' || (type === 'House number' && scale < 0.42)

  return (
    <div ref={ref} data-hero-photo className="intro-photo relative mx-auto w-full max-w-[472px] lg:mx-0 lg:ml-auto">
      <div
        ref={boxRef}
        role="img"
        aria-label="A sample photo of a front porch. The two street signs and the house number are outlined, then they turn over to show stand-ins, and the check lands far off."
        className="on-photo relative overflow-hidden rounded-2xl bg-slot shadow-[var(--shadow-deep)] ring-1 ring-[rgb(10_37_64/0.08)]"
        style={{ aspectRatio: '928 / 1152' }}
      >
        <div aria-hidden className="absolute inset-0">
          <img src={porch.photo!.original} alt="" draggable={false} fetchPriority="high" className="absolute inset-0 size-full select-none object-cover" />
          {BEHIND.map((b) => (
            <img
              key={b.src}
              src={b.src}
              alt=""
              draggable={false}
              className={cn('absolute max-w-none select-none', !turning && 'invisible')}
              style={{ left: b.left * scale, top: b.top * scale, width: b.width * scale, height: b.height * scale }}
            />
          ))}
          {/* the outlines and their names go as the clues lift off */}
          <div className={cn('absolute inset-0', turning && 'opacity-0 transition-opacity duration-150')}>
            {marked.slice(0, SHOWN[phase]).map((c) => (
              <ClueOutline key={c.n} rect={c.rect!} label={c.type} labelBelow={under(c.type)} tone="clue" animate={phase.startsWith('scan')} />
            ))}
          </div>
          {/* the fixed photo takes over the moment the pieces are back in their places, then fades away when the loop starts again */}
          <img
            src={porch.photo!.fixed}
            alt=""
            draggable={false}
            className="absolute inset-0 size-full select-none object-cover"
            style={{ opacity: phase === 'far' ? 1 : 0, transition: phase === 'reset' ? 'opacity 600ms var(--ease)' : 'none' }}
          />
          {reduced ? marked.map((c) => <ClueOutline key={`s${c.n}`} rect={c.rect!} label="Swapped" labelBelow={under(c.type)} tone="change" />) : null}
          <VerdictChip state={CHIP[phase]} size="hero" corner="bl" className="pointer-events-none absolute bottom-0 left-0" />
        </div>
      </div>
      {/* the pieces themselves, over the photo and free of its frame */}
      {scale && !reduced ? (
        <div
          aria-hidden
          className={cn('pointer-events-none absolute left-0 top-0 origin-top-left', turning ? 'clue-shadow' : 'invisible')}
          style={{ width: PORCH.w, height: PORCH.h, transform: `scale(${scale})` }}
        >
          <PorchSigns turns={turning || phase === 'far' ? 1 : 0} duration={turning ? TURN : 0} lift={turning} />
        </div>
      ) : null}
    </div>
  )
})
