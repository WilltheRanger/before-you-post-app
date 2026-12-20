import * as React from 'react'
import { Link } from 'wouter'
import { RadioGroup } from 'radix-ui'
import { ArrowRight, EyeOff, Send, Smartphone } from 'lucide-react'
import { Reveal } from '@/components/site/reveal'
import { SiteFooter, SiteNav } from '@/components/site/nav'
import { Hero } from '@/components/site/hero'
import { ScanLoop } from '@/components/site/scan-loop'
import { RideScreen } from '@/components/product/ride-screen'
import { PhoneFrame } from '@/components/product/phone'
import { VerdictChip } from '@/components/product/verdict-chip'
import { Button } from '@/components/ui/button'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import type { Band } from '@/components/brand/band'
import { useMedia, useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import signBefore from '@/assets/photos/sign-before.webp'
import signAfter from '@/assets/photos/sign-after.webp'
import numberBefore from '@/assets/photos/number-before.webp'
import numberAfter from '@/assets/photos/number-after.webp'

export default function Landing() {
  return (
    <div className="min-h-dvh overflow-x-clip bg-page">
      <SiteNav />
      <main>
        <Hero />

        {/* intro, like "Why use Signal?": one line under a short heading */}
        <section className="mx-auto max-w-[1344px] px-6 pb-12 pt-12 md:px-12 md:pt-16">
          <Reveal className="mx-auto max-w-[44rem] text-center">
            <h2 className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
              Why check before you post?
            </h2>
            <p className="mt-4 text-lead text-ink-2">
              A free AI can place a photo from a house number, a street sign or the skyline. Turning off location on your phone
              doesn’t stop it.
            </p>
          </Reveal>
        </section>

        <Split
          id="how"
          title="See it the way an AI does"
          body="We run the kind of attack a stalker could, then outline every clue it used. You get one plain answer: your block, your town, or far off."
          panel="surface"
        >
          <ScanLoop className="w-full px-6 py-10 md:px-12 md:py-14" />
        </Split>

        <Split
          title="Believable stand-ins"
          body="Each clue is filled in or swapped, like another house number or a street that isn’t near you. Only the pixels inside each clue change."
          panel="raised"
          flip
        >
          <FixCrops />
        </Split>

        <Split
          title="Checked again after the fix"
          body="After the fix, the same AI attacks the photo again. It passes only when the guess lands far off. If we can’t get there quietly, we tell you."
          panel="tint"
        >
          <ProofDial />
        </Split>

        <Split
          id="screenshots"
          title="Swapped, not blurred"
          body="In screenshots, the map, the address, names and photos are replaced with ones from a single decoy town, so everything still lines up and nothing is blacked out"
          panel="surface"
          flip
        >
          <ShotDemo />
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
        <Reveal className={cn('flex flex-col gap-4 lg:col-span-1', flip && 'lg:order-2')}>
          <h2 className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">{title}</h2>
          <p className="max-w-[28rem] text-lead text-ink-2">{body}</p>
        </Reveal>
        <Reveal
          delay={80}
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
            <img
              src={c.before}
              width={c.w}
              height={c.h}
              alt={`${c.label}, original`}
              loading="lazy"
              className="h-auto w-full rounded-xl shadow-[var(--shadow-card)] ring-1 ring-hairline"
            />
            <ArrowRight className="size-5 text-ink-3" strokeWidth={1.75} aria-hidden />
            <img
              src={c.after}
              width={c.w}
              height={c.h}
              alt={`${c.label}, fixed`}
              loading="lazy"
              className="h-auto w-full rounded-xl shadow-[var(--shadow-card)] ring-1 ring-hairline"
            />
          </div>
          <figcaption className="text-body font-medium text-ink-1">{c.label}</figcaption>
        </figure>
      ))}
    </div>
  )
}

/*
  The second check, as one dial: it opens on the first attack's band and, once on screen, the
  fill moves out to the second attack's band while the chip rolls to the new answer.
*/
const RING: Record<Band, number> = { block: 22, town: 46, far: 70 }

function ProofDial() {
  const reduced = useReducedMotion()
  const ref = React.useRef<HTMLElement>(null)
  const [seen, setSeen] = React.useState(false)
  React.useEffect(() => {
    const el = ref.current
    if (!el) return
    let t = 0
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.isIntersecting) {
          t = window.setTimeout(() => setSeen(true), 700)
          io.disconnect()
        }
      },
      { threshold: 0.6 },
    )
    io.observe(el)
    return () => {
      io.disconnect()
      window.clearTimeout(t)
    }
  }, [])
  const band: Band = seen || reduced ? 'far' : 'block'
  const fade = 'transition-[opacity,stroke] duration-[700ms] ease-[var(--ease)]'
  return (
    <figure
      ref={ref}
      className="flex w-[min(100%-48px,460px)] flex-col items-center gap-8 rounded-2xl bg-surface px-8 pb-10 pt-12 shadow-[var(--shadow-card)] ring-1 ring-hairline"
    >
      <svg viewBox="0 0 160 160" className="size-56 sm:size-72" role="img" aria-label={`Second check: ${band === 'far' ? 'far off' : 'your block'}`}>
        <circle cx="80" cy="80" r={RING.block} fill="var(--band-block-tint)" className={fade} style={{ opacity: band === 'block' ? 1 : 0 }} />
        <path
          d="M10 80a70 70 0 1 0 140 0a70 70 0 1 0-140 0ZM34 80a46 46 0 1 0 92 0a46 46 0 1 0-92 0Z"
          fill="var(--band-far-tint)"
          fillRule="evenodd"
          className={fade}
          style={{ opacity: band === 'far' ? 1 : 0 }}
        />
        {(['far', 'town', 'block'] as Band[]).map((b) => (
          <circle
            key={b}
            cx="80"
            cy="80"
            r={RING[b]}
            fill="none"
            className={fade}
            style={{
              stroke: b === band ? `var(--band-${b})` : 'var(--ink-1)',
              strokeOpacity: b === band ? 1 : 0.22,
              strokeWidth: b === band ? 2.5 : 1.5,
            }}
          />
        ))}
      </svg>
      <figcaption className="flex flex-col items-center gap-3 text-center">
        <VerdictChip state={band} size="lg" />
        <span className="flex flex-col text-small text-ink-3">
          <span>Second attack, same AI</span>
          <span>Tested against Gemini 3.8 Flash</span>
        </span>
      </figcaption>
    </figure>
  )
}

/* Screenshots: one phone, flipped between the original and the fixed screenshot. */
function ShotDemo() {
  const [version, setVersion] = React.useState<'original' | 'fixed'>('fixed')
  const wide = useMedia('(min-width: 64rem)')
  return (
    <div className="flex w-full flex-col items-center gap-6 px-6 py-10 md:py-14">
      <RadioGroup.Root
        value={version}
        onValueChange={(v) => setVersion(v as 'original' | 'fixed')}
        aria-label="Which screenshot"
        className="inline-flex rounded-xl bg-raised p-1 ring-1 ring-hairline"
      >
        {(['original', 'fixed'] as const).map((v) => (
          <RadioGroup.Item
            key={v}
            value={v}
            className={cn(
              'h-9 rounded-lg px-4 text-body text-ink-2 outline-none transition-[color,background-color,box-shadow] duration-[var(--dur-press)] ease-[var(--ease)]',
              'hover:text-ink-1 focus-visible:shadow-[0_0_0_2px_var(--brand)] data-[state=checked]:bg-surface data-[state=checked]:text-ink-1 data-[state=checked]:shadow-[var(--shadow-card)]',
            )}
          >
            {v === 'original' ? 'Original' : 'Fixed'}
          </RadioGroup.Item>
        ))}
      </RadioGroup.Root>
      <PhoneFrame scale={wide ? 0.72 : 0.62} label={`Ride app screenshot, ${version}`}>
        {(['original', 'fixed'] as const).map((v) => (
          <div
            key={v}
            aria-hidden={v !== version}
            className="absolute inset-0 transition-opacity duration-[var(--dur-enter)] ease-[var(--ease)]"
            style={{ opacity: v === version ? 1 : 0 }}
          >
            <RideScreen version={v} marks={v === 'fixed'} />
          </div>
        ))}
      </PhoneFrame>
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
    <section id="privacy" aria-labelledby="privacy-title" className="scheme-night relative isolate my-8 scroll-mt-16">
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

function Closing() {
  return (
    <section className="mx-auto max-w-[1344px] px-6 pb-24 md:px-12">
      <Reveal className="flex flex-col items-start justify-between gap-8 rounded-2xl bg-raised px-8 py-12 ring-1 ring-hairline md:flex-row md:items-center md:px-12 md:py-14">
        <h2 className="max-w-[36rem] text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          Check your next photo before it goes out
        </h2>
        <Button asChild size="lg">
          <Link href="/check">Check a photo</Link>
        </Button>
      </Reveal>
    </section>
  )
}
