import * as React from 'react'
import { Link } from 'wouter'
import { Cpu, EyeOff, Send } from 'lucide-react'
import { HoverArrow } from '@/components/ui/hover-arrow'
import { Reveal } from '@/components/site/reveal'
import { SiteFooter, SiteNav } from '@/components/site/nav'
import { Hero } from '@/components/site/hero'
import { ScanLoop } from '@/components/site/scan-loop'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import { CompareSlider } from '@/components/product/compare-slider'
import { ClueOutline, PhotoSlot } from '@/components/product/photo-slot'
import { BandDial, BAND_LABEL } from '@/components/brand/band'
import { getSample } from '@/lib/samples'
import { cn } from '@/lib/utils'

const porch = getSample('porch')
const shot = getSample('screenshot')

export default function Landing() {
  return (
    <div className="min-h-dvh overflow-x-clip bg-page">
      <SiteNav overHero />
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
          eyebrow="How it works"
          title="See it the way an AI does"
          body="We run the kind of attack a stalker could, then outline every clue it used. You get one plain answer: your block, your town, or far off."
          panel="violet"
        >
          <ScanLoop className="w-full px-6 py-10 md:px-12 md:py-14" />
        </Split>

        <Split
          eyebrow="The fix"
          title="Believable stand-ins"
          body="Each clue is filled in or swapped, like another house number or a street that isn’t near you. Only the pixels inside each clue change."
          panel="cyan"
          flip
        >
          <FixDemo />
        </Split>

        <Split
          eyebrow="The proof"
          title="Checked again after the fix"
          body="After the fix, the same AI attacks the photo again. It passes only when the guess lands far off. If we can’t get there quietly, we tell you."
          panel="blue"
        >
          <ProofDials />
        </Split>

        <Split
          id="screenshots"
          eyebrow="Screenshots"
          title="Swapped, not blurred"
          body="In screenshots, maps, addresses, names and QR codes are replaced with ones from a single decoy town, so everything still lines up and nothing is blacked out"
          panel="violet"
          flip
        >
          <ShotPair />
        </Split>

        <Privacy />
        <Limits />
        <Closing />
      </main>
      <SiteFooter />
    </div>
  )
}

/* Signal's information section: text in a third, a rounded flat panel in two thirds, sides alternate. */
function Split({
  id,
  eyebrow,
  title,
  body,
  panel,
  flip = false,
  children,
}: {
  id?: string
  eyebrow: string
  title: string
  body: string
  panel: 'blue' | 'violet' | 'cyan'
  flip?: boolean
  children: React.ReactNode
}) {
  const panelBg = { blue: 'bg-panel-blue', violet: 'bg-panel-violet', cyan: 'bg-panel-cyan' }[panel]
  return (
    <section id={id} aria-label={title} className="mx-auto max-w-[1344px] scroll-mt-6 px-6 py-12 md:px-12 md:py-16">
      <div className="grid items-center gap-8 lg:grid-cols-3 lg:gap-12">
        <Reveal className={cn('flex flex-col gap-4 lg:col-span-1', flip && 'lg:order-2')}>
          <Eyebrow>{eyebrow}</Eyebrow>
          <h2 className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">{title}</h2>
          <p className="max-w-[28rem] text-lead text-ink-2">{body}</p>
        </Reveal>
        <Reveal
          delay={80}
          className={cn('flex min-h-[420px] items-center justify-center overflow-hidden rounded-2xl ring-1 ring-hairline lg:col-span-2 lg:min-h-[600px]', panelBg, flip && 'lg:order-1')}
        >
          {children}
        </Reveal>
      </div>
    </section>
  )
}

/* A short label over a section heading, in sentence case. */
function Eyebrow({ children }: { children: React.ReactNode }) {
  return <p className="text-small font-semibold text-ink-2">{children}</p>
}

function FixDemo() {
  const [show, setShow] = React.useState(true)
  return (
    <div className="flex w-full flex-col items-center gap-5 px-6 py-10 md:py-14">
      <div className="relative w-[min(100%,440px)] rounded-2xl bg-surface p-2 shadow-[var(--shadow-deep)] ring-1 ring-hairline">
        <CompareSlider sample={porch} showChanges={show} initial={48} />
      </div>
      <label className="inline-flex h-12 cursor-pointer items-center gap-4 rounded-full bg-surface pl-5 pr-3 shadow-[var(--shadow-card)] ring-1 ring-hairline">
        <span className="text-body text-ink-1">Show changes</span>
        <Switch checked={show} onCheckedChange={setShow} />
      </label>
    </div>
  )
}

function ProofDials() {
  return (
    <div className="grid w-full max-w-[760px] grid-cols-2 gap-3 px-4 py-8 sm:gap-4 sm:px-6 md:py-14">
      {(
        [
          ['Before the fix', 'block'],
          ['After the fix', 'far'],
        ] as const
      ).map(([k, b]) => (
        <figure
          key={k}
          className="flex flex-col items-center gap-4 rounded-2xl bg-surface px-3 pb-5 pt-6 shadow-[var(--shadow-deep)] ring-1 ring-hairline sm:gap-6 sm:px-6 sm:pb-8 sm:pt-10"
        >
          <BandDial band={b} className="size-28 sm:size-44 lg:size-56" label={`${k}: ${BAND_LABEL[b]}`} />
          <figcaption className="flex flex-col items-center gap-1 text-center">
            <span className="text-small text-ink-3">{k}</span>
            <span className={cn('text-lead font-medium', b === 'block' ? 'text-block' : 'text-far')}>{BAND_LABEL[b]}</span>
          </figcaption>
        </figure>
      ))}
      <p className="col-span-full text-center text-small text-ink-2">
        You see the band, never where the AI thinks you are
      </p>
    </div>
  )
}

function ShotPair() {
  return (
    <div className="grid w-full max-w-[600px] grid-cols-2 gap-4 px-6 py-10 md:gap-6 md:py-14">
      {(['Original', 'Fixed'] as const).map((side) => (
        <figure key={side} className="flex flex-col gap-3">
          <PhotoSlot
            aspect={shot.aspect}
            slot={`${side}. ${shot.slot}`}
            tone={side === 'Fixed' ? 'fixed' : 'original'}
            radius="rounded-2xl"
            className="bg-[color-mix(in_oklab,var(--slot)_80%,var(--panel-violet))] shadow-[var(--shadow-deep)] ring-1 ring-hairline"
          >
            {shot.clues.map((c) =>
              c.rect ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone={side === 'Original' ? 'clue' : 'change'} /> : null,
            )}
          </PhotoSlot>
          <figcaption className="text-small text-ink-2">{side}</figcaption>
        </figure>
      ))}
    </div>
  )
}

function Privacy() {
  const facts = [
    {
      icon: Cpu,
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
    <section id="privacy" aria-labelledby="privacy-title" className="scheme-night relative isolate my-8 scroll-mt-6">
      {/* navy band; its edges rise 10.5vw across the page, the same 6 degree cut as the hero */}
      <div
        aria-hidden
        className="absolute inset-0 -z-10 bg-page [clip-path:polygon(0_10.5vw,100%_0,100%_calc(100%_-_10.5vw),0_100%)]"
      />
      <div className="mx-auto grid max-w-[1344px] gap-10 px-6 pb-[calc(10.5vw+72px)] pt-[calc(10.5vw+72px)] md:px-12 lg:grid-cols-3 lg:gap-12 lg:pb-[calc(10.5vw+72px)] lg:pt-[calc(10.5vw+64px)]">
        <Reveal className="flex flex-col gap-4">
          <Eyebrow>Privacy</Eyebrow>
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
              className="grid grid-cols-[40px_1fr] gap-x-4 gap-y-1 border-b border-hairline py-6 md:grid-cols-[40px_minmax(0,18rem)_1fr] md:gap-x-6"
            >
                <span className="row-span-2 grid size-10 place-items-center rounded-xl bg-surface text-ink-1 ring-1 ring-hairline md:row-span-1">
                  <f.icon className="size-5" strokeWidth={1.5} aria-hidden />
                </span>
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
    <section id="limits" aria-labelledby="limits-title" className="mx-auto max-w-[1344px] scroll-mt-6 px-6 py-20 md:px-12 md:py-28">
      <div className="grid gap-10 lg:grid-cols-3 lg:gap-12">
        <Reveal className="flex flex-col gap-4">
          <Eyebrow>Limits</Eyebrow>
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
      <Reveal className="flex flex-col items-start justify-between gap-8 rounded-2xl bg-panel-cyan px-8 py-12 ring-1 ring-hairline md:flex-row md:items-center md:px-12 md:py-14">
        <h2 className="max-w-[36rem] text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          Check your next photo before it goes out
        </h2>
        <Button asChild size="lg" className="group gap-2.5 pr-5">
          <Link href="/check">
            Check a photo
            <HoverArrow />
          </Link>
        </Button>
      </Reveal>
    </section>
  )
}
