import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { HoverArrow } from '@/components/ui/hover-arrow'
import { ClueOutline } from '@/components/product/photo-slot'
import { VerdictChip, type ChipState } from '@/components/product/verdict-chip'
import { PinComma } from '@/components/site/pin-comma'
import { useRunInSight } from '@/lib/in-sight'
import { opening } from '@/lib/place'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'

const porch = getSample('porch')
const ORDER = ['Street sign', 'Cross street', 'House number', 'Skyline']
const marked = porch.clues.filter((c) => c.rect).sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type))
const BELOW = ['Cross street', 'Skyline'] // their names hang under their boxes
// set apart, or these two run into each other on a small phone; from 360 px on, the first one's step is enough
const APART: Record<string, React.CSSProperties> = {
  'Cross street': { marginLeft: -24 },
  'House number': { marginRight: 'min(0px, 62.5vw - 225px)' },
}

/*
  Hero (option A "Dusk horizon", the owner's pick, Dec 20): a dusk sky fills the whole top of the
  page, from behind the frosted nav down to one hard edge that rises 6 degrees, the angle of the
  slants further down. The words sit on the sky in white; the one real photo on the right breaks out
  over the edge onto the paper and shows the whole idea in a few seconds: the clues get outlined, then
  a wipe swaps in the photo as our server fixed it and the label in its corner, which says how close an AI
  gets, lands on "Far off". The sky runs from
  navy through indigo to an orange horizon along the edge (warmed toward orange at the owner's ask),
  with light film grain; the grain stays still while the sky drifts. Nothing pins: it scrolls away
  with the page.
*/
export function Hero() {
  const heroRef = React.useRef<HTMLElement>(null)
  const cardRef = React.useRef<HTMLDivElement>(null)
  const bandRef = React.useRef<HTMLDivElement>(null)
  const markRef = React.useRef<HTMLDivElement>(null)
  const [first] = React.useState(opening) // on the way back the night would rise out of a white page once more
  useSky(heroRef, cardRef, bandRef, markRef)
  useRunInSight(bandRef)
  return (
    <section ref={heroRef} aria-labelledby="hero-title" data-seen={first ? undefined : ''} className="relative isolate">
      {/* the nav keeps its dark glass while the sky is behind it, until the edge passes it halfway across */}
      <div ref={markRef} aria-hidden data-nav-dark className="pointer-events-none absolute inset-x-0" />
      <div ref={bandRef} aria-hidden className="grain intro-band pointer-events-none absolute inset-x-0 -z-10 overflow-hidden opacity-0 [--grain:0.16]">
        <div className="absolute -inset-x-[14%] -inset-y-[6%] animate-[band-drift_22s_ease-in-out_infinite_alternate_var(--run,running)] motion-reduce:animate-none" />
      </div>
      <div className="mx-auto grid max-w-[1344px] items-center gap-12 px-6 pb-14 pt-10 max-[375px]:pb-24 md:px-12 md:pb-16 md:pt-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)] lg:gap-16 lg:pb-12 lg:pt-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,472px)] xl:gap-28">
        <div data-copy className="scheme-night flex flex-col items-start gap-6">
          <h1
            id="hero-title"
            className="intro text-[40px] font-semibold leading-[44px] tracking-[-0.03em] text-white md:text-display md:leading-[62px] md:tracking-[-0.035em] lg:text-[54px] lg:leading-[58px] min-[68.75rem]:text-display min-[68.75rem]:leading-[62px] xl:text-[72px] xl:leading-[74px] xl:tracking-[-0.04em]"
          >
            Post the{' '}
            <span className="whitespace-nowrap">
              photo
              <PinComma still={!first} />
            </span>{' '}
            hide the address
          </h1>
          <p className="intro max-w-[31rem] text-lead text-dusk-ink [--i:1]">
            Before You Post swaps the house number, the street sign and other clues for{' '}
            <span className="whitespace-nowrap">stand-ins.</span> Then an AI tries to find the place again.
          </p>
          <div data-links className="intro flex flex-wrap items-center gap-x-7 gap-y-4 pt-2 [--i:2]">
            <Button asChild size="lg">
              <Link href="/check">Fix a photo</Link>
            </Button>
            <Link
              href="/check?sample=porch"
              draggable={false} // or the browser starts to drag it when the hand slips
              className="group -my-2.5 inline-flex select-none items-center gap-2 rounded-sm py-2.5 text-lead font-medium text-white transition-colors duration-[var(--dur-press)] hover:text-dusk-ink"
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
      band.style.clipPath = `polygon(0 0, 100% 0, 100% ${(yb - w * K).toFixed(1)}px, 0 ${yb.toFixed(1)}px)` // w is rounded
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
  One loop, about 11 seconds, only while on screen. Beats in ms: found 2600 · the fix wipes in
  1500 · far off, hold 3400 · back to the original 700 · checking 700 · the clues 550 (both signs at
  once), 550, 650.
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
const SHOWN: Record<Phase, number> = { found: 4, fixing: 4, far: 4, reset: 0, checking: 0, scan1: 2, scan2: 3, scan3: 4 }
const LOOKS: [ChipState, string] = ['checking', 'How close an AI gets']
const CHIP: Record<Phase, [ChipState, string]> = {
  found: [porch.before, 'How close an AI gets'],
  fixing: ['fixing', 'Four clues found'],
  far: [porch.after, 'After the fix'],
  reset: LOOKS,
  checking: LOOKS,
  scan1: LOOKS,
  scan2: LOOKS,
  scan3: LOOKS,
}

const HeroPhoto = React.forwardRef<HTMLDivElement>(function HeroPhoto(_, ref) {
  const reduced = useReducedMotion()
  const boxRef = React.useRef<HTMLDivElement>(null)
  const [beat, setBeat] = React.useState(0)
  const [inView, setInView] = React.useState(false)
  const [here, setHere] = React.useState(false) // the photo, or word that it won't come: on a slow line nothing is found in an empty card

  React.useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.3 })
    io.observe(el)
    return () => io.disconnect()
  }, [])

  React.useEffect(() => {
    if (reduced || !inView || !here) return
    const t = window.setTimeout(() => setBeat((b) => (b + 1) % BEATS.length), BEATS[beat][1])
    return () => window.clearTimeout(t)
  }, [beat, inView, here, reduced])

  const phase: Phase = reduced ? 'far' : BEATS[beat][0]
  const wiped = phase === 'fixing' || phase === 'far'
  // The fixed photo stays uncovered through the reset, so it fades away instead of cutting out.
  const fixedOpen = wiped || phase === 'reset'
  const shown = here ? SHOWN[phase] : 0
  // The labels never ride the wipe, or one half-cut against the other reads "Swumber" (the
  // reviewer, Dec 20): the clue names fade out as the fix starts, before the edge reaches them,
  // and "Swapped" fades in once the edge has passed every box.
  const nameStyle: React.CSSProperties = { opacity: wiped ? 0 : 1, transition: wiped ? 'opacity 150ms var(--ease)' : 'none' }
  const swappedStyle: React.CSSProperties = {
    opacity: fixedOpen ? 1 : 0,
    transition: phase === 'fixing' ? 'opacity 200ms var(--ease) 1150ms' : 'none',
  }

  return (
    <div ref={ref} data-hero-photo className="intro-photo relative mx-auto w-full max-w-[472px] lg:mx-0 lg:ml-auto">
      <div
        ref={boxRef}
        role="img"
        aria-label="A sample photo of a front porch. The two street signs, the house number and the skyline are outlined, and an AI gets as close as the town. Then all four are swapped for stand-ins, and it lands far off."
        className="on-photo relative overflow-hidden rounded-2xl bg-slot shadow-[var(--shadow-deep)] ring-1 ring-[rgb(10_37_64/0.08)]"
        style={{ aspectRatio: '928 / 1152' }}
      >
        <div aria-hidden className="absolute inset-0">
          <img
            src={porch.photo!.original}
            alt=""
            draggable={false}
            fetchPriority="high"
            onLoad={() => setHere(true)}
            onError={() => setHere(true)}
            className="absolute inset-0 size-full select-none object-cover"
          />
          {marked.slice(0, shown).map((c) => (
            <ClueOutline
              key={c.n}
              rect={c.rect!}
              label={c.type}
              labelBelow={BELOW.includes(c.type)}
              tone="clue"
              animate={phase.startsWith('scan')}
              labelStyle={{ ...nameStyle, ...APART[c.type] }}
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
            {marked.map((c) => (
              <ClueOutline key={`s${c.n}`} rect={c.rect!} label="Swapped" labelBelow={BELOW.includes(c.type)} tone="change" labelStyle={swappedStyle} />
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
          {/* under the words the photo runs past the first screen, so there the label sits in its top corner */}
          <VerdictChip
            state={CHIP[phase][0]}
            over={CHIP[phase][1]}
            className="pointer-events-none absolute right-0 top-0 rounded-none rounded-bl-[10px] rounded-tr-2xl lg:bottom-0 lg:left-0 lg:right-auto lg:top-auto lg:rounded-none lg:rounded-bl-2xl lg:rounded-tr-[10px]"
          />
        </div>
      </div>
      <p className="absolute inset-x-0 top-full mt-3 text-small text-ink-2">
        <span className="block">A made-up house, fixed by our server on {porch.recording!.on}.</span>
        <span className="block">Before the fix, a real one would say “Your block”.</span>
      </p>
    </div>
  )
})
