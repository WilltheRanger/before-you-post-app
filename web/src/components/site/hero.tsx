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
  seconds. The clues get outlined, then a wipe swaps in the fixed photo and the chip lands on
  "Far off". Behind the photo, the signature gradient sits in one hard-edged diagonal band: its
  left edge leans like a slash and its bottom edge rises 6 degrees, the angle of the navy band
  further down. The band never reaches the copy, and it runs up behind the frosted nav.
*/
export function Hero({ lifted = false }: { lifted?: boolean }) {
  const heroRef = React.useRef<HTMLElement>(null)
  const cardRef = React.useRef<HTMLDivElement>(null)
  const bandRef = React.useRef<HTMLDivElement>(null)
  useBandShape(heroRef, cardRef, bandRef)
  return (
    // z-10: when the photo leaves for the row below (see handoff.ts) it flies over the next section.
    <section ref={heroRef} aria-labelledby="hero-title" className="relative isolate z-10">
      <div ref={bandRef} aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 -z-10 overflow-hidden opacity-0">
        <div
          className="absolute -inset-x-[14%] -inset-y-[6%] animate-[band-drift_22s_ease-in-out_infinite_alternate] motion-reduce:animate-none"
          style={{ backgroundImage: 'var(--band-gradient)' }}
        />
      </div>
      <div className="mx-auto grid max-w-[1344px] items-center gap-12 px-6 pb-14 pt-6 md:px-12 md:pb-16 md:pt-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,420px)] lg:gap-16 lg:pb-12 lg:pt-8 xl:grid-cols-[minmax(0,1fr)_minmax(0,472px)] xl:gap-28">
        <div className="flex flex-col items-start gap-6">
          <h1
            id="hero-title"
            className="text-[40px] font-semibold leading-[44px] tracking-[-0.03em] text-ink-1 md:text-display md:leading-[62px] md:tracking-[-0.035em] xl:text-[72px] xl:leading-[74px] xl:tracking-[-0.04em]"
          >
            Post the photo, not your address
          </h1>
          <p className="max-w-[31rem] text-lead text-ink-2">
            Before You Post quietly swaps out what gives your place away, like a house number or a street sign, so the photo is
            ready to post
          </p>
          <div className="flex flex-wrap items-center gap-x-7 gap-y-4 pt-2">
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
        <HeroPhoto ref={cardRef} lifted={lifted} />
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
      const h = hero.getBoundingClientRect()
      const c = card.getBoundingClientRect()
      const top = h.top + window.scrollY // the hero's distance from the top of the page
      const w = h.width
      const x0 = c.left - h.left
      const y0 = c.top - h.top + top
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

  Once the page scrolls and the photo lifts off toward the row (handoff.ts), the loop runs the fix
  if it hasn't yet and holds on the fixed photo, so the photo that joins the row is the fixed one.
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
const FIXING = BEATS.findIndex(([p]) => p === 'fixing')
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

/*
  The photo is built for the flight to the row. The outer box keeps the photo's place and size in the
  layout (the band above is measured from it); everything that moves is inside it, marked with
  data-flight for handoff.ts: the mover (one transform), its shadow, the frame that crops the photo
  from portrait to the row's 16:9, and the picture at full size inside the frame. The outlines, the
  chip and the wipe's edge fade out as it lifts (--overlay).
*/
const HeroPhoto = React.forwardRef<HTMLDivElement, { lifted: boolean }>(function HeroPhoto({ lifted }, ref) {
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
    if (reduced) return
    const now = BEATS[beat][0]
    if (lifted) {
      if (now !== 'fixing' && now !== 'far') {
        setBeat(FIXING)
        return
      }
      if (now === 'far') return
    } else if (!inView) return
    const t = window.setTimeout(() => setBeat((b) => (b + 1) % BEATS.length), BEATS[beat][1])
    return () => window.clearTimeout(t)
  }, [beat, inView, reduced, lifted])

  const phase: Phase = reduced ? 'far' : BEATS[beat][0]
  const wiped = phase === 'fixing' || phase === 'far'
  const shown = SHOWN[phase]
  const overlay = { opacity: 'var(--overlay, 1)' } as React.CSSProperties

  return (
    <div ref={ref} className="relative mx-auto w-full max-w-[472px] lg:mx-0 lg:ml-auto" style={{ aspectRatio: '928 / 1152' }}>
      <div data-flight="mover" className="absolute inset-0 origin-center">
        <div data-flight="shade" aria-hidden className="absolute inset-0 rounded-2xl shadow-[var(--shadow-deep)]" />
        <div
          ref={boxRef}
          data-flight="frame"
          role="img"
          aria-label="A sample photo of a front porch. The street sign, the house number and the skyline are outlined, then the sign and the number are swapped for stand-ins, and the check lands far off."
          className="on-photo absolute inset-0 overflow-hidden rounded-2xl bg-slot ring-1 ring-[rgb(10_37_64/0.08)]"
        >
          <div data-flight="picture" aria-hidden className="absolute inset-x-0 top-0 h-full">
            <img
              src={porch.photo!.original}
              alt=""
              draggable={false}
              fetchPriority="high"
              className="absolute inset-0 size-full select-none object-cover"
            />
            <div className="absolute inset-0" style={overlay}>
              {marked.slice(0, shown).map((c) => (
                <ClueOutline
                  key={c.n}
                  rect={c.rect!}
                  label={c.type}
                  labelBelow={c.type === 'Skyline'}
                  tone="clue"
                  animate={phase.startsWith('scan')}
                />
              ))}
            </div>
            {/* the fixed photo wipes in from the left, then fades away when the loop starts again */}
            <div
              className="absolute inset-0"
              style={{
                clipPath: `inset(0 ${wiped ? 0 : 100}% 0 0)`,
                opacity: phase === 'reset' ? 0 : 1,
                transition: phase === 'fixing' ? 'clip-path 1400ms var(--ease-sweep)' : phase === 'reset' ? 'opacity 600ms var(--ease)' : 'none',
              }}
            >
              <img src={porch.photo!.fixed} alt="" draggable={false} className="absolute inset-0 size-full select-none object-cover" />
              <div className="absolute inset-0" style={overlay}>
                {swapped.map((c) => (
                  <ClueOutline key={`s${c.n}`} rect={c.rect!} label="Swapped" tone="change" />
                ))}
              </div>
            </div>
            {/* the wipe's edge */}
            <div
              className="absolute inset-0"
              style={{
                transform: `translateX(${wiped ? 100 : 0}%)`,
                opacity: phase === 'fixing' ? 'var(--overlay, 1)' : 0,
                transition:
                  phase === 'fixing'
                    ? 'transform 1400ms var(--ease-sweep), opacity 160ms var(--ease)'
                    : 'opacity 240ms var(--ease)',
              }}
            >
              <span className="absolute inset-y-0 left-0 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.18)]" />
            </div>
          </div>
          <div className="pointer-events-none absolute bottom-4 left-4" style={overlay}>
            <VerdictChip state={CHIP[phase]} size="md" />
          </div>
        </div>
      </div>
    </div>
  )
})
