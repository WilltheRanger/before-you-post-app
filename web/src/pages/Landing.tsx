import * as React from 'react'
import { Link } from 'wouter'
import { ArrowRight, EyeOff, Send, Smartphone } from 'lucide-react'
import { Reveal } from '@/components/site/reveal'
import { SiteFooter, SiteNav } from '@/components/site/nav'
import { Hero } from '@/components/site/hero'
import { ScanLoop } from '@/components/site/scan-loop'
import { RideScreen } from '@/components/product/ride-screen'
import { BODY_H, BODY_W, Phone3D, Stage3D, project, type Pose } from '@/components/product/phone-3d'
import { VerdictChip } from '@/components/product/verdict-chip'
import { PhotoSlot } from '@/components/product/photo-slot'
import { ScanSweep } from '@/components/product/scan-sweep'
import { Button } from '@/components/ui/button'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import { TiltedGridHero } from '@/components/ui/tilted-grid-hero'
import { MagnifierLens } from '@/components/ui/magnifier-lens'
import { PrivacyLevel, type Level } from '@/components/product/privacy-level'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import signBefore from '@/assets/photos/sign-before.webp'
import signAfter from '@/assets/photos/sign-after.webp'
import numberBefore from '@/assets/photos/number-before.webp'
import numberAfter from '@/assets/photos/number-after.webp'
import rowStreetSign from '@/assets/photos/row/street-sign.webp'
import rowBoardingPass from '@/assets/photos/row/boarding-pass.webp'
import rowFountain from '@/assets/photos/row/fountain.webp'
import rowCarPlate from '@/assets/photos/row/car-plate.webp'
import rowCitySelfie from '@/assets/photos/row/city-selfie.webp'
import rowHouseNumber from '@/assets/photos/row/house-number.webp'
import rowSubway from '@/assets/photos/row/subway.webp'
import rowFerryTickets from '@/assets/photos/row/ferry-tickets.webp'
import rowStreetCorner from '@/assets/photos/row/street-corner.webp'
import rowWindowSkyline from '@/assets/photos/row/window-skyline.webp'

export default function Landing() {
  // The hero and the curved row are two plain sections: they scroll with the page, nothing pins,
  // dims or slides over anything (the owner, Dec 20, after the slide-over looked broken mid-scroll).
  return (
    <div className="min-h-dvh overflow-x-clip bg-page">
      <SiteNav />
      <main>
        <Hero />
        <WhyRow />

        <Split
          id="how"
          title="Believable stand-ins"
          body="Each clue is swapped for a believable stand-in, like another house number or a street that isn’t near you. Only the pixels inside each clue change."
          panel="raised"
        >
          <FixCrops />
        </Split>

        <SwapBand />

        <Split
          title="Every clue, found"
          body="Before the fix, an AI reads your photo and marks every clue it could use to place you. You get one plain answer: your block, your town, or far off."
          panel="raised"
        >
          <ScanLoop className="w-full px-6 py-10 md:px-12 md:py-14" />
        </Split>

        <Split
          title="Checked again after the fix"
          body="After the fix, the same AI tries again. The photo is ready only when its guess lands far off. If we can’t get there quietly, we tell you."
          panel="tint"
          flip
        >
          <SecondCheck />
        </Split>

        <Privacy />
        <Limits />
        <Closing />
      </main>
      <SiteFooter />
    </div>
  )
}

/*
  Why it matters: a curved row of everyday photos streaming past (the owner's pick from 21st.dev),
  each with a clue an AI can read: a street sign, a house number, a plate, a landmark. They are the
  owner's picks from Unsplash, credited in the footer; the names on the boarding pass and the ferry
  tickets (and the tickets' QR codes) are swapped for stand-ins. The row is decoration
  (aria-hidden); the heading and the line carry the meaning.
*/
const ROW = [
  { src: rowStreetSign, alt: 'Two green street signs on a pole at dusk' },
  { src: rowBoardingPass, alt: 'A boarding pass tucked into a passport' },
  { src: rowFountain, alt: 'A tourist photographing a fountain in front of old towers' },
  { src: rowCarPlate, alt: 'The front of a car with its number plate showing' },
  { src: rowCitySelfie, alt: 'Someone photographing a mirrored sculpture and the skyline at dusk' },
  { src: rowHouseNumber, alt: 'A front door with the house number beside it' },
  { src: rowSubway, alt: 'A subway entrance and its sign' },
  { src: rowFerryTickets, alt: 'Two ferry tickets held up at a pier' },
  { src: rowStreetCorner, alt: 'A street name sign on a brick corner' },
  { src: rowWindowSkyline, alt: 'A city skyline through a window' },
]
/*
  The curved row, a plain section under the hero. The heading and its line come first, so the
  photos read as examples of what gives a place away rather than a gallery, and the words fill the
  gap under the hero (the owner's call, Dec 20). Nothing pins or slides: it scrolls with the page.
*/
function WhyRow() {
  return (
    <section aria-labelledby="why-title" className="relative isolate pt-10 md:pt-14">
      <Reveal data-stagger className="mx-auto flex max-w-[44rem] flex-col items-center gap-4 px-6 text-center">
        <h2 id="why-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          A photo can say where you live
        </h2>
        <p className="text-lead text-ink-2">
          A free AI can place a photo from a house number, a street sign or the skyline. Turning off location on your phone
          doesn’t stop it.
        </p>
      </Reveal>
      <TiltedGridHero
        images={ROW}
        tileHeight={40}
        axis={50}
        curve={70}
        fade={10}
        // the row's box is taller than its middle tiles (the ends curve out), so it tucks up under the
        // words and down into the next section's top space
        className="mt-8 h-[300px] w-full md:-mb-16 md:-mt-6 md:h-[420px]"
      />
    </section>
  )
}

/*
  Signal's information section: text in a third, a rounded flat panel in two thirds, sides alternate.
  Panels use the neutral ramp (white, the raised grey) and one blue tint, so neighbours never blur.
*/
function Split({
  id,
  title,
  body,
  panel,
  flip = false,
  children,
}: {
  id?: string
  title: string
  body: string
  panel: 'surface' | 'raised' | 'tint'
  flip?: boolean
  children: React.ReactNode
}) {
  const panelBg = { surface: 'bg-surface', raised: 'bg-raised', tint: 'bg-panel-blue' }[panel]
  return (
    <section id={id} aria-label={title} className="mx-auto max-w-[1344px] scroll-mt-24 px-6 py-12 md:px-12 md:py-16">
      <div className="grid items-center gap-8 lg:grid-cols-3 lg:gap-12">
        <Reveal data-stagger className={cn('flex flex-col gap-4 lg:col-span-1', flip && 'lg:order-2')}>
          <h2 className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">{title}</h2>
          <p className="max-w-[28rem] text-lead text-ink-2">{body}</p>
        </Reveal>
        <Reveal
          delay={80}
          data-settle
          className={cn(
            'flex min-h-[420px] items-center justify-center overflow-hidden rounded-2xl ring-1 ring-hairline lg:col-span-2 lg:min-h-[600px]',
            panelBg,
            flip && 'lg:order-1',
          )}
        >
          {children}
        </Reveal>
      </div>
    </section>
  )
}

/* The fix, up close: each swapped clue cropped from the same photo, original beside fixed. */
const CROPS = [
  { label: 'Street sign', before: signBefore, after: signAfter, w: 704, h: 216 },
  { label: 'House number', before: numberBefore, after: numberAfter, w: 504, h: 300 },
]

function FixCrops() {
  return (
    <div className="flex w-full max-w-[640px] flex-col gap-8 px-6 py-10 md:px-10 md:py-14">
      <div aria-hidden className="grid grid-cols-[minmax(0,1fr)_20px_minmax(0,1fr)] gap-x-3 text-small text-ink-3 md:gap-x-4">
        <span>Original</span>
        <span />
        <span>Fixed</span>
      </div>
      {CROPS.map((c) => (
        <figure key={c.label} className="flex flex-col gap-3">
          <div className="grid grid-cols-[minmax(0,1fr)_20px_minmax(0,1fr)] items-center gap-x-3 md:gap-x-4">
            {/* a lens follows the mouse over either crop, so anyone can look for seams (magnifier-lens.tsx) */}
            <MagnifierLens
              src={c.before}
              width={c.w}
              height={c.h}
              alt={`${c.label}, original`}
              imgClassName="h-auto w-full rounded-xl shadow-[var(--shadow-card)] ring-1 ring-hairline"
            />
            <ArrowRight className="size-5 text-ink-3" strokeWidth={1.75} aria-hidden />
            <MagnifierLens
              src={c.after}
              width={c.w}
              height={c.h}
              alt={`${c.label}, fixed`}
              imgClassName="h-auto w-full rounded-xl shadow-[var(--shadow-card)] ring-1 ring-hairline"
            />
          </div>
          <figcaption className="text-body font-medium text-ink-1">{c.label}</figcaption>
        </figure>
      ))}
    </div>
  )
}

/*
  The second check, on the boarding pass from "See it the way an AI does", now fixed. Once it is on
  screen the same AI reads the fixed photo again (one ink sweep) and its answer lands under the
  first one: the two answers sit side by side on the panel, with no card around them. Under reduced
  motion it shows the outcome at once.
*/
const pass = getSample('pass')

function SecondCheck() {
  const reduced = useReducedMotion()
  const ref = React.useRef<HTMLDivElement>(null)
  // once, when half in view: the fix wipes in (1400ms), then one ink sweep (1900ms, its own length), then the answer
  const [phase, setPhase] = React.useState<'wait' | 'fixing' | 'checking' | 'done'>('wait')
  React.useEffect(() => {
    const el = ref.current
    if (!el || reduced) return
    const timers: number[] = []
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return
        io.disconnect()
        // wait for the panel's reveal first
        timers.push(window.setTimeout(() => setPhase('fixing'), 500))
        timers.push(window.setTimeout(() => setPhase('checking'), 2200))
        timers.push(window.setTimeout(() => setPhase('done'), 4100))
      },
      { threshold: 0.5 },
    )
    io.observe(el)
    return () => {
      io.disconnect()
      timers.forEach((t) => window.clearTimeout(t))
    }
  }, [reduced])
  const done = reduced || phase === 'done'
  const wiped = reduced || phase !== 'wait'
  return (
    <div
      ref={ref}
      className="flex w-full flex-col items-center gap-8 px-6 py-10 sm:flex-row sm:justify-center sm:gap-12 md:px-12 md:py-14 xl:gap-16"
    >
      <PhotoSlot
        aspect="928 / 1152"
        slot="The boarding pass, then the same pass after the fix, with a stand-in name, route, booking code and barcode"
        photo={pass.photo}
        tone="original"
        radius="rounded-2xl"
        className="w-[min(100%,380px)] shrink-0 shadow-[var(--shadow-card)] ring-1 ring-hairline sm:w-[min(52%,380px)]"
      >
        {/* the fix wipes in from the left, as in the hero, and only the clues' pixels change under it */}
        <div
          className="absolute inset-0"
          style={{
            clipPath: `inset(0 ${wiped ? 0 : 100}% 0 0)`,
            transition: phase === 'fixing' ? 'clip-path 1400ms var(--ease-sweep)' : 'none',
          }}
        >
          <img src={pass.photo!.fixed} alt="" draggable={false} className="absolute inset-0 size-full select-none object-cover" />
        </div>
        <div
          aria-hidden
          className="absolute inset-0"
          style={{
            transform: `translateX(${wiped ? 100 : 0}%)`,
            opacity: phase === 'fixing' ? 1 : 0,
            transition: phase === 'fixing' ? 'transform 1400ms var(--ease-sweep), opacity 160ms var(--ease)' : 'opacity 240ms var(--ease)',
          }}
        >
          <span className="absolute inset-y-0 left-0 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.18)]" />
        </div>
        {phase === 'checking' ? <ScanSweep tone="ink" /> : null}
      </PhotoSlot>
      <div className="flex flex-col items-center gap-7 sm:items-start">
        <dl className="flex flex-col items-center gap-6 sm:items-start">
          <div className="flex flex-col items-center gap-2.5 sm:items-start">
            <dt className="text-small text-ink-2">Before the fix</dt>
            <dd>
              <VerdictChip state={pass.before} size="hero" />
            </dd>
          </div>
          <div className="flex flex-col items-center gap-2.5 sm:items-start">
            <dt className="text-small text-ink-2">After the fix, same AI</dt>
            <dd>
              <VerdictChip state={done ? pass.after : phase === 'checking' ? 'checking' : 'fixing'} size="hero" />
            </dd>
          </div>
        </dl>
        <p className="text-small text-ink-2">Tested against Gemini 3.8 Flash</p>
      </div>
    </div>
  )
}

/*
  Screenshots, on the grain band (the "Big stage" draft): the original and the fixed ride screenshot
  as two phones in real 3D (phone-3d.tsx; the owner asked for phones that look 3D, Dec 20). Words
  on the left, the phones on the right.
*/
function SwapBand() {
  return (
    <section
      id="screenshots"
      aria-labelledby="screenshots-title"
      data-nav-dark
      className="grain relative isolate overflow-hidden py-20 [--grain:0.4] md:py-24"
      style={{ backgroundImage: 'var(--start-gradient)' }}
    >
      <div className="relative z-[1] mx-auto grid max-w-[1344px] items-center gap-x-8 gap-y-8 px-6 md:px-12 lg:grid-cols-12">
        <Reveal data-stagger className="flex flex-col gap-4 lg:col-span-4">
          <h2
            id="screenshots-title"
            className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-white md:text-section md:leading-[44px]"
          >
            Swapped, not blurred
          </h2>
          <p className="max-w-[28rem] text-lead text-[#c9d6ff]">
            In screenshots, the map, the address, names and photos are replaced with ones from a single decoy town, so
            everything still lines up and nothing is blacked out.
          </p>
        </Reveal>
        <Reveal delay={80} data-settle className="lg:col-span-8">
          <PhonePair />
        </Reveal>
      </div>
    </section>
  )
}

/*
  The pair faces each other, like a before and after held up side by side (the owner's pick, Dec 20,
  over both turning the same way): each turns 24 degrees toward the other, so both screenshots stay
  in full view. Sized from the stage's width; on a phone they are a little larger for the width and
  sit closer to the edges so they don't overlap.
*/
function PhonePair() {
  const ref = React.useRef<HTMLDivElement>(null)
  const [w, setW] = React.useState(0)
  React.useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    setW(el.clientWidth)
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const narrow = w < 600
  const s = Math.min(0.76, Math.max(0.36, w / (narrow ? 820 : 1000)))
  const ph = BODY_H * s
  const h = Math.round(ph * 1.06 + 44)
  const cy = (h - 36) / 2
  // mirror images: the original turns right and the fixed one left, toward each other, both in full view
  const orig: Pose = { x: w * (narrow ? 0.26 : 0.3), y: cy + 4, z: -30 * s, rx: -5, ry: 24, rz: -2, s }
  const fixed: Pose = { x: w * (narrow ? 0.74 : 0.7), y: cy, z: -30 * s, rx: -5, ry: -24, rz: 2, s }
  const cam = { cx: w / 2, cy: h / 2, d: ph * 3.4 }
  const under = (p: Pose) => project(p, cam, BODY_W / 2, BODY_H, 0)
  return (
    <div ref={ref} className="w-full">
      {w ? (
        <Stage3D width={w} height={h} depth={cam.d}>
          <Phone3D pose={orig} label="Ride app screenshot, original">
            <RideScreen version="original" />
          </Phone3D>
          <Phone3D pose={fixed} label="Ride app screenshot, fixed">
            <RideScreen version="fixed" />
          </Phone3D>
          <p aria-hidden className="absolute -translate-x-1/2 text-small text-[#c9d6ff]" style={{ left: under(orig).x, top: under(orig).y + 20 }}>
            Original
          </p>
          <p aria-hidden className="absolute -translate-x-1/2 text-small font-medium text-white" style={{ left: under(fixed).x, top: under(fixed).y + 20 }}>
            Fixed
          </p>
        </Stage3D>
      ) : null}
    </div>
  )
}

function Privacy() {
  const facts = [
    {
      icon: Smartphone,
      title: 'The scan runs on your phone',
      body: 'Text, barcodes and hidden data are found and fixed first. Nothing is sent until that’s done.',
    },
    {
      icon: Send,
      title: 'Only a test copy goes out',
      body: 'With your OK, a shrunk copy of the fixed photo goes to the AI. It isn’t stored.',
    },
    {
      icon: EyeOff,
      title: 'The guess stays hidden',
      body: 'You see a band, never a spot on a map. We keep counts, not photos or places.',
    },
  ]
  return (
    <section id="privacy" data-nav-dark="slant" aria-labelledby="privacy-title" className="scheme-night relative isolate my-8 scroll-mt-16">
      {/* navy band; its edges rise 10.5vw across the page, the same 6 degree angle as the hero's band */}
      <div
        aria-hidden
        className="absolute inset-0 -z-10 bg-page [clip-path:polygon(0_10.5vw,100%_0,100%_calc(100%_-_10.5vw),0_100%)]"
      />
      <div className="mx-auto grid max-w-[1344px] gap-10 px-6 pb-[calc(10.5vw+72px)] pt-[calc(10.5vw+72px)] md:px-12 lg:grid-cols-3 lg:gap-12 lg:pb-[calc(10.5vw+72px)] lg:pt-[calc(10.5vw+64px)]">
        <Reveal className="flex flex-col gap-4">
          <h2 id="privacy-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
            Checked on your phone, never stored
          </h2>
        </Reveal>
        <ul className="border-t border-hairline lg:col-span-2">
          {facts.map((f, i) => (
            <Reveal
              as="li"
              key={f.title}
              delay={i * 80}
              className="grid grid-cols-[20px_1fr] gap-x-4 gap-y-1 border-b border-hairline py-6 md:grid-cols-[20px_minmax(0,18rem)_1fr] md:gap-x-6"
            >
              <f.icon className="row-span-2 mt-1 size-5 text-ink-2 md:row-span-1 md:mt-0 md:self-center" strokeWidth={1.5} aria-hidden />
              <h3 className="self-center text-lead font-medium text-ink-1">{f.title}</h3>
              <p className="col-start-2 text-body text-ink-2 md:col-start-3 md:self-center">{f.body}</p>
            </Reveal>
          ))}
        </ul>
      </div>
    </section>
  )
}

function Limits() {
  const items = [
    [
      'A place given away by the whole scene',
      'A famous view or a one-of-a-kind house can’t be fixed quietly. The deep fix tries, and if it fails too, the app says so instead of blurring.',
    ],
    [
      'The in-app AI isn’t the strongest',
      'Some photos it passes could still be placed by a stronger model. We publish that rate.',
    ],
    [
      'Future models, and many posts together',
      'Tomorrow’s models may see through today’s fixes. A series of posts can also add up to a place.',
    ],
    ['Tested in California only', 'All our test photos are from California. Accuracy elsewhere is untested.'],
  ]
  return (
    <section id="limits" aria-labelledby="limits-title" className="mx-auto max-w-[1344px] scroll-mt-24 px-6 py-20 md:px-12 md:py-28">
      <div className="grid gap-10 lg:grid-cols-3 lg:gap-12">
        <Reveal className="flex flex-col gap-4">
          <h2 id="limits-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
            What it can’t do
          </h2>
          <p className="max-w-[24rem] text-lead text-ink-2">Said plainly, before you rely on it</p>
        </Reveal>
        <Accordion type="single" collapsible defaultValue="0" className="border-t border-hairline lg:col-span-2">
          {items.map(([q, a], i) => (
            <AccordionItem key={q} value={String(i)}>
              <AccordionTrigger>{q}</AccordionTrigger>
              <AccordionContent>{a}</AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
      </div>
    </section>
  )
}

/*
  The last ask, set like a prompt box: pick how hard the fix works, then go. The level rides along
  on the link, so the app opens on it.
*/
function Closing() {
  const [level, setLevel] = React.useState<Level>('normal')
  return (
    <section className="mx-auto max-w-[1344px] px-6 pb-24 md:px-12">
      <Reveal className="flex flex-col items-start justify-between gap-8 rounded-2xl bg-raised px-8 py-12 ring-1 ring-hairline lg:flex-row lg:items-center lg:px-12 lg:py-14">
        <h2 className="max-w-[36rem] text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          Fix your next photo before it goes out
        </h2>
        <div className="flex w-full flex-col gap-3 sm:w-auto sm:flex-row sm:items-center">
          <PrivacyLevel value={level} onChange={setLevel} className="w-full sm:w-[264px]" />
          <Button asChild size="lg">
            <Link href={level === 'normal' ? '/check' : `/check?level=${level}`}>Fix a photo</Link>
          </Button>
        </div>
      </Reveal>
    </section>
  )
}
