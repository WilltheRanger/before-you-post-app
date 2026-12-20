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
  "Far off". The photo sits on the page's one gradient shape: a crisp panel with an even margin
  all round, like the panels further down but in the signature gradient. Only the colour inside
  it drifts; its edges never move, and it stays clear of the copy and the nav.
*/
export function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative">
      <div className="mx-auto grid max-w-[1344px] items-center gap-10 px-6 pb-12 pt-6 md:px-12 md:pb-14 md:pt-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,452px)] lg:gap-14 lg:pb-10 lg:pt-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,512px)] xl:gap-20">
        <div className="flex flex-col items-start gap-6">
          <h1
            id="hero-title"
            className="text-[40px] font-semibold leading-[44px] tracking-[-0.03em] text-ink-1 md:text-display md:leading-[62px] md:tracking-[-0.035em] xl:text-[72px] xl:leading-[74px] xl:tracking-[-0.04em]"
          >
            Post the photo, not your address
          </h1>
          <p className="max-w-[31rem] text-lead text-ink-2">
            Before You Post checks your photo the way a stalker’s AI would, quietly fixes what gives your place away, then
            checks again
          </p>
          <div className="flex flex-wrap items-center gap-x-7 gap-y-4 pt-2">
            <Button asChild size="lg">
              <Link href="/check">Check a photo</Link>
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
        {/* the gradient panel: the photo's 12px corners plus the margin make its corners concentric */}
        <div className="relative isolate mx-auto w-full max-w-[512px] overflow-hidden rounded-[28px] p-4 sm:rounded-[32px] sm:p-5 lg:mx-0 lg:ml-auto xl:rounded-[40px] xl:p-7">
          <div
            aria-hidden
            className="absolute -inset-x-[12%] -inset-y-[6%] -z-10 animate-[band-drift_22s_ease-in-out_infinite_alternate] motion-reduce:animate-none"
            style={{ backgroundImage: 'var(--band-gradient)' }}
          />
          <HeroPhoto />
        </div>
      </div>
    </section>
  )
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

function HeroPhoto() {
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
  const shown = SHOWN[phase]

  return (
    <div className="relative w-full">
      <div
        ref={boxRef}
        role="img"
        aria-label="A sample photo of a front porch. The street sign, the house number and the skyline are outlined, then the sign and the number are swapped for stand-ins, and the check lands far off."
        className="on-photo relative overflow-hidden rounded-xl bg-slot shadow-[var(--shadow-deep)]"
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
            />
          ))}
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
            {swapped.map((c) => (
              <ClueOutline key={`s${c.n}`} rect={c.rect!} label="Swapped" tone="change" />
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
          <VerdictChip state={CHIP[phase]} size="md" className="pointer-events-none absolute bottom-4 left-4" />
        </div>
      </div>
    </div>
  )
}
