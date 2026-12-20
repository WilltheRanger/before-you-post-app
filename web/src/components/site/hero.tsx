import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { HoverArrow } from '@/components/ui/hover-arrow'
import { ClueOutline } from '@/components/product/photo-slot'
import { VerdictChip, type ChipState } from '@/components/product/verdict-chip'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'

const porch = getSample('porch')
const ORDER = ['Street sign', 'House number', 'Skyline']
const marked = porch.clues.filter((c) => c.rect).sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type))
const swapped = marked.filter((c) => !c.fix.startsWith('Kept'))

/*
  Hero: the copy on paper, and one real photo on the right that shows the whole idea in a few
  seconds. The clues get outlined, then a wipe swaps in the fixed photo and the label in its
  corner lands on "Far off". Behind the photo, the signature gradient sits in one hard-edged diagonal band: its
  left edge leans like a slash and its bottom edge rises 6 degrees, the angle of the navy band
  further down. The band never reaches the copy, and it runs up behind the frosted nav.
*/
export function Hero() {
  const heroRef = React.useRef<HTMLElement>(null)
  const cardRef = React.useRef<HTMLDivElement>(null)
  const bandRef = React.useRef<HTMLDivElement>(null)
  useBandShape(heroRef, cardRef, bandRef)
  return (
    <section ref={heroRef} aria-labelledby="hero-title" className="relative isolate">
      <div ref={bandRef} aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 -z-10 overflow-hidden opacity-0">
        <div
          className="absolute -inset-x-[14%] -inset-y-[6%] animate-[band-drift_22s_ease-in-out_infinite_alternate] motion-reduce:animate-none"
          style={{ backgroundImage: 'var(--band-gradient)' }}
        />
      </div>
      <div className="mx-auto grid max-w-[1344px] items-center gap-12 px-6 pb-14 pt-6 md:px-12 md:pb-16 md:pt-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)] lg:gap-16 lg:pb-12 lg:pt-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,472px)] xl:gap-28">
        <div className="flex flex-col items-start gap-6">
          {/* data-hero-copy: these keep scrolling while the hero holds still for the row's sheet (hero-stack.ts). */}
          <h1
            data-hero-copy
            id="hero-title"
            className="text-[40px] font-semibold leading-[44px] tracking-[-0.03em] text-ink-1 md:text-display md:leading-[62px] md:tracking-[-0.035em] xl:text-[72px] xl:leading-[74px] xl:tracking-[-0.04em]"
          >
            Post the photo, not your address
          </h1>
          <p data-hero-copy className="max-w-[31rem] text-lead text-ink-2">
            Before You Post quietly swaps out what gives your place away, like a house number or a street sign, so the photo is
            ready to post
          </p>
          {/* data-hero-cta: on phones the hero holds still only once these have scrolled away (hero-stack.ts). */}
          <div data-hero-cta data-hero-copy className="flex flex-wrap items-center gap-x-7 gap-y-4 pt-2">
            <Button asChild size="lg">
              <Link href="/check">Fix a photo</Link>
            </Button>
            <Link
              href="/check?sample=porch"
              className="group inline-flex items-center gap-2 rounded-sm text-lead font-medium text-ink-1 transition-colors duration-[var(--dur-press)] hover:text-ink-2"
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
  The band's shape follows the photo, so it is drawn from measurements: a slash-edged band behind
  the photo when the photo sits beside the copy, a full-width band under the copy when they stack.
  It starts at the top of the page, so the nav's frosted glass has colour behind it.
*/
function useBandShape(
  heroRef: React.RefObject<HTMLElement | null>,
  cardRef: React.RefObject<HTMLDivElement | null>,
  bandRef: React.RefObject<HTMLDivElement | null>,
) {
  React.useLayoutEffect(() => {
    const hero = heroRef.current
    const card = cardRef.current
    const band = bandRef.current
    if (!hero || !card || !band) return
    const k = Math.tan((6 * Math.PI) / 180)
    const place = () => {
      // Layout sizes, not boxes on screen: the hero can be pinned or shrunk a little while the row's
      // sheet slides over it (hero-stack.ts), and the band is drawn in the hero's own, unshrunk space.
      const w = hero.offsetWidth
      const c = { width: card.offsetWidth, height: card.offsetHeight }
      let x0 = 0
      let y = 0
      for (let el: HTMLElement | null = card; el && el !== hero; el = el.offsetParent as HTMLElement | null) {
        x0 += el.offsetLeft
        y += el.offsetTop
      }
      // The hero's distance from the top of the page, read off the stack it sits in, which never pins.
      const anchor = hero.closest<HTMLElement>('[data-hero-stack]') ?? hero
      const top = anchor.getBoundingClientRect().top + window.scrollY
      const y0 = y + top
      const beside = x0 > w * 0.4
      let pts: [number, number][]
      if (beside) {
        const bottom = (x: number) => y0 + c.height * 0.8 - (x - x0) * k
        const xa = x0 + c.width * 0.3
        const xd = x0 - 56
        pts = [
          [xa, 0],
          [w, 0],
          [w, bottom(w)],
          [xd, bottom(xd)],
        ]
      } else {
        const upper = (x: number) => y0 + c.height * 0.34 - x * k
        const lower = (x: number) => y0 + c.height + 44 - x * k
        pts = [
          [0, upper(0)],
          [w, upper(w)],
          [w, lower(w)],
          [0, lower(0)],
        ]
      }
      band.style.top = `${-top}px`
      band.style.clipPath = `polygon(${pts.map(([x, y]) => `${x.toFixed(1)}px ${y.toFixed(1)}px`).join(', ')})`
      band.style.opacity = '1'
    }
    place()
    const ro = new ResizeObserver(place)
    ro.observe(hero)
    ro.observe(card)
    return () => ro.disconnect()
  }, [heroRef, cardRef, bandRef])
}

/*
  One loop, about 11 seconds, only while on screen. Beats in ms: found 2600 · the fix wipes in
  1500 · far off, hold 3400 · back to the original 700 · checking 700 · the three clues 550, 550, 650.
  It opens on "found" so the first look already shows the clues. Under reduced motion it holds the
  outcome: the fixed photo, the swapped clues outlined, "Far off".
*/
type Phase = 'found' | 'fixing' | 'far' | 'reset' | 'checking' | 'scan1' | 'scan2' | 'scan3'
const BEATS: [Phase, number][] = [
  ['found', 2600],
  ['fixing', 1500],
  ['far', 3400],
  ['reset', 700],
  ['checking', 700],
  ['scan1', 550],
  ['scan2', 550],
  ['scan3', 650],
]
const SHOWN: Record<Phase, number> = { found: 3, fixing: 3, far: 3, reset: 0, checking: 0, scan1: 1, scan2: 2, scan3: 3 }
const CHIP: Record<Phase, ChipState> = {
  found: porch.before,
  fixing: 'fixing',
  far: porch.after,
  reset: 'checking',
  checking: 'checking',
  scan1: 'checking',
  scan2: 'checking',
  scan3: 'checking',
}

const HeroPhoto = React.forwardRef<HTMLDivElement>(function HeroPhoto(_, ref) {
  const reduced = useReducedMotion()
  const boxRef = React.useRef<HTMLDivElement>(null)
  const [beat, setBeat] = React.useState(0)
  const [inView, setInView] = React.useState(false)

  React.useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.3 })
    io.observe(el)
    return () => io.disconnect()
  }, [])

  React.useEffect(() => {
    if (reduced || !inView) return
    const t = window.setTimeout(() => setBeat((b) => (b + 1) % BEATS.length), BEATS[beat][1])
    return () => window.clearTimeout(t)
  }, [beat, inView, reduced])

  const phase: Phase = reduced ? 'far' : BEATS[beat][0]
  const wiped = phase === 'fixing' || phase === 'far'
  // The fixed photo stays uncovered through the reset, so it fades away instead of cutting out.
  const fixedOpen = wiped || phase === 'reset'
  const shown = SHOWN[phase]
  // The labels never ride the wipe, or one half-cut against the other reads "Swumber" (the
  // reviewer, Dec 20): the clue names fade out as the fix starts, before the edge reaches them,
  // and "Swapped" fades in once the edge has passed every box.
  const nameStyle: React.CSSProperties = { opacity: wiped ? 0 : 1, transition: wiped ? 'opacity 150ms var(--ease)' : 'none' }
  const swappedStyle: React.CSSProperties = {
    opacity: fixedOpen ? 1 : 0,
    transition: phase === 'fixing' ? 'opacity 200ms var(--ease) 1150ms' : 'none',
  }

  return (
    <div ref={ref} data-hero-photo className="relative mx-auto w-full max-w-[472px] lg:mx-0 lg:ml-auto">
      <div
        ref={boxRef}
        role="img"
        aria-label="A sample photo of a front porch. The street sign, the house number and the skyline are outlined, then the sign and the number are swapped for stand-ins, and the check lands far off."
        className="on-photo relative overflow-hidden rounded-2xl bg-slot shadow-[var(--shadow-deep)] ring-1 ring-[rgb(10_37_64/0.08)]"
        style={{ aspectRatio: '928 / 1152' }}
      >
        <div aria-hidden className="absolute inset-0">
          <img
            src={porch.photo!.original}
            alt=""
            draggable={false}
            fetchPriority="high"
            className="absolute inset-0 size-full select-none object-cover"
          />
          {marked.slice(0, shown).map((c) => (
            <ClueOutline
              key={c.n}
              rect={c.rect!}
              label={c.type}
              labelBelow={c.type === 'Skyline'}
              tone="clue"
              animate={phase.startsWith('scan')}
              labelStyle={nameStyle}
            />
          ))}
          {/* the fixed photo wipes in from the left, then fades away when the loop starts again */}
          <div
            className="absolute inset-0"
            style={{
              clipPath: `inset(0 ${fixedOpen ? 0 : 100}% 0 0)`,
              opacity: phase === 'reset' ? 0 : 1,
              transition: phase === 'fixing' ? 'clip-path 1400ms var(--ease-sweep)' : phase === 'reset' ? 'opacity 600ms var(--ease)' : 'none',
            }}
          >
            <img src={porch.photo!.fixed} alt="" draggable={false} className="absolute inset-0 size-full select-none object-cover" />
            {swapped.map((c) => (
              <ClueOutline key={`s${c.n}`} rect={c.rect!} label="Swapped" tone="change" labelStyle={swappedStyle} />
            ))}
          </div>
          {/* the wipe's edge */}
          <div
            className="absolute inset-0"
            style={{
              transform: `translateX(${wiped ? 100 : 0}%)`,
              opacity: phase === 'fixing' ? 1 : 0,
              transition:
                phase === 'fixing'
                  ? 'transform 1400ms var(--ease-sweep), opacity 160ms var(--ease)'
                  : 'opacity 240ms var(--ease)',
            }}
          >
            <span className="absolute inset-y-0 left-0 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.18)]" />
          </div>
          <VerdictChip state={CHIP[phase]} size="hero" corner="bl" className="pointer-events-none absolute bottom-0 left-0" />
        </div>
      </div>
    </div>
  )
})
