import * as React from 'react'
import { ArrowRight } from 'lucide-react'
import { Reveal } from '@/components/site/reveal'
import { SiteFooter, SiteNav } from '@/components/site/nav'
import { Hero } from '@/components/site/hero'
import { ScanLoop } from '@/components/site/scan-loop'
import { YouBeTheAI } from '@/components/site/you-be-the-ai'
import { RideScreen } from '@/components/product/ride-screen'
import { BODY_H, BODY_W, Phone3D, Stage3D, project, type Pose } from '@/components/product/phone-3d'
import { VerdictChip } from '@/components/product/verdict-chip'
import { CompareSlider } from '@/components/product/compare-slider'
import { TiltedGridHero } from '@/components/ui/tilted-grid-hero'
import { MagnifierLens } from '@/components/ui/magnifier-lens'
import { getSample } from '@/lib/samples'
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
        <YouBeTheAI />

        <Split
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

        <SecondCheck />
        <Privacy />
        <Limits />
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
        // words; the night section below starts at a hard edge, so it keeps clear of that
        className="mb-8 mt-8 h-[300px] w-full md:mb-4 md:-mt-6 md:h-[420px]"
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

const pass = getSample('pass')

/*
  The second check (option B "Dusk bookend", the owner's pick, Dec 20): one before-and-after slider
  of the boarding pass, flanked by what each side means. Each answer is a label in its own photo's
  corner, like everywhere else on the page (beside the slider they read as buttons), and the divider
  starts at 30%, so the fixed pass, swapped name and route included, is what you see first. The
  lines under each side say what changed and name no AI model or provider (owner, Dec 20).
*/
function SecondCheck() {
  return (
    <section aria-labelledby="again-title" className="mx-auto max-w-[1344px] px-6 py-16 md:px-12 md:py-24">
      <Reveal data-stagger className="flex flex-col gap-4">
        <h2 id="again-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          Checked again after the fix
        </h2>
        <p className="max-w-[36rem] text-lead text-ink-2">
          The same AI tries again on the fixed photo. It’s ready only when the guess lands far off.
        </p>
      </Reveal>
      <Reveal delay={80} className="mt-12 grid items-center gap-8 md:mt-14 md:grid-cols-[1fr_minmax(0,400px)_1fr] md:gap-12">
        <div className="order-2 flex flex-col items-start gap-1 md:order-1 md:items-end md:text-right">
          <span className="text-body font-medium text-ink-1">Before the fix</span>
          <p className="max-w-[15rem] text-small text-ink-3">Name, route and barcode readable</p>
        </div>
        <CompareSlider
          sample={pass}
          initial={30}
          originalMarks={false}
          radius="rounded-2xl"
          className="order-1 shadow-[var(--shadow-card)] md:order-2"
          before={<VerdictChip state={pass.before} size="hero" corner="tl" className="pointer-events-none absolute left-0 top-0" />}
          after={<VerdictChip state={pass.after} size="hero" corner="br" className="pointer-events-none absolute bottom-0 right-0" />}
        />
        <div className="order-3 flex flex-col items-start gap-1">
          <span className="text-body font-medium text-ink-1">After the fix, same AI</span>
          <p className="max-w-[15rem] text-small text-ink-3">Name, route and barcode swapped</p>
        </div>
      </Reveal>
    </section>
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

/* Privacy as plain sentences at the lead size, the claim in ink and the detail in grey. No icons.
   20px like the limits below and every section's lead (it was 28px, a jump the audit caught).
   Saving is opt-in, so the second line no longer says we keep nothing of the photo: it keeps the
   original out, and the fourth says what an account keeps. */
function Privacy() {
  const lines: [string, string][] = [
    ['Nothing is sent until you agree.', ' Then your photo goes to our server, where it is checked and fixed.'],
    ['We delete it once the fix is ready.', ' We keep counts, never your original, your place or the AI’s guess.'],
    ['Saving is up to you.', ' Log in to keep fixed copies. Delete one, or your whole account, whenever you like.'],
    ['The guess stays hidden.', ' You see a band, never a spot on a map.'],
  ]
  return (
    <section
      id="privacy"
      aria-labelledby="privacy-title"
      className="mx-auto max-w-[1344px] scroll-mt-24 border-t border-hairline px-6 py-20 md:px-12 md:py-28"
    >
      <div className="grid gap-10 lg:grid-cols-3 lg:gap-12">
        <Reveal>
          <h2 id="privacy-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
            Fixed on our server, then deleted
          </h2>
        </Reveal>
        <div className="flex flex-col gap-8 lg:col-span-2">
          {lines.map(([claim, detail], i) => (
            <Reveal key={claim} delay={i * 80}>
              <p className="max-w-[40rem] text-lead text-ink-2">
                <span className="font-medium text-ink-1">{claim}</span>
                {detail}
              </p>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  )
}

/* Limits as four open notes in a two by two grid, each under a dark rule. */
function Limits() {
  const items: [string, string][] = [
    [
      'A place given away by the whole scene',
      'A famous view or a one-of-a-kind house can’t be fixed quietly. The deep fix tries, and if it fails too, the app says so instead of blurring.',
    ],
    ['The in-app AI isn’t the strongest', 'Some photos it passes could still be placed by a stronger model. We publish that rate.'],
    [
      'Future models, and many posts together',
      'Tomorrow’s models may see through today’s fixes. A series of posts can also add up to a place.',
    ],
    ['Tested in California only', 'All our test photos are from California. Accuracy elsewhere is untested.'],
  ]
  return (
    <section
      id="limits"
      aria-labelledby="limits-title"
      className="mx-auto max-w-[1344px] scroll-mt-24 border-t border-hairline px-6 py-20 md:px-12 md:py-28"
    >
      <div className="grid gap-10 lg:grid-cols-3 lg:gap-12">
        <Reveal data-stagger className="flex flex-col gap-4">
          <h2 id="limits-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
            What it can’t do
          </h2>
          <p className="max-w-[24rem] text-lead text-ink-2">Said plainly, before you rely on it</p>
        </Reveal>
        <div className="grid gap-x-12 gap-y-10 sm:grid-cols-2 lg:col-span-2">
          {items.map(([q, a], i) => (
            <Reveal key={q} delay={i * 60} className="flex flex-col gap-2 border-t border-ink-1 pt-5">
              <h3 className="text-lead font-medium text-ink-1">{q}</h3>
              <p className="text-lead text-ink-2">{a}</p>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  )
}
