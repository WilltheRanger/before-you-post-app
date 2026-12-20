import * as React from 'react'
import { Camera, EyeOff, Locate, Send, Smartphone } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Switch } from '@/components/ui/switch'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import { BAND_LABEL, type Band } from '@/components/brand/band'
import { cn } from '@/lib/utils'
import { FIX_STEPS, SAMPLES, SCAN_STEPS, type Sample } from '@/lib/samples'
import { PhotoSlot, ClueOutline } from './photo-slot'
import { VerdictChip } from './verdict-chip'
import { ScanSweep } from './scan-sweep'
import { StepList } from './step-list'
import { Findings } from './findings'
import { CompareCaptions, CompareSlider } from './compare-slider'
import { ScreenShot } from './ride-screen'
import { PrivacyLevel, type Level } from './privacy-level'
import { PhotoDrop } from './photo-drop'

export const CompactContext = React.createContext(false)

export type StepId = 'start' | 'consent' | 'scan' | 'found' | 'fixing' | 'result' | 'miss' | 'unknown'

export type FlowCtx = {
  sample: Sample
  step: StepId
  progress: number // index of the active named step while scanning or fixing
  adult: boolean
  setAdult: (v: boolean) => void
  showChanges: boolean
  setShowChanges: (v: boolean) => void
  level: Level // how hard the fix works: Normal, Strong or Max
  setLevel: (l: Level) => void
  hovered: number | null
  setHovered: (n: number | null) => void
  go: (s: StepId) => void
  pick: (id: Sample['id']) => void
  share: () => void // share the fixed photo
  shareOriginal: () => void // one light prompt first
  compact?: boolean // inside a phone frame
}

/* ---------- stage: what sits in the photo area ---------- */

const ratio = (aspect: string) => {
  const [w, h] = aspect.split('/').map((v) => parseFloat(v))
  return w / h
}

/*
  Fits a photo under a height cap at its own ratio: full width when it fits, narrower and centered
  when it is tall, so a 9:19.5 screenshot never pushes the words and actions off the screen.
*/
function Fit({ aspect, maxH, count = 1, children }: { aspect: string; maxH: string; count?: number; children: React.ReactNode }) {
  const gaps = (count - 1) * 12
  return (
    <div className="relative mx-auto w-full" style={{ maxWidth: `calc(${maxH} * ${ratio(aspect) * count} + ${gaps}px)` }}>
      {children}
    </div>
  )
}

export function Stage({ ctx: given, className }: { ctx: FlowCtx; className?: string }) {
  // phone frames pass compact in ctx; the live page sets it through CompactContext
  const compactPage = React.useContext(CompactContext)
  const ctx = { ...given, compact: given.compact || compactPage }
  const { sample, step } = ctx
  // on desktop the photo takes the column's full height (header 64 + 32 above and below)
  // on a phone the found list needs room for every clue above the actions, so a photo is a bit shorter
  // there; a screenshot is too narrow for that (its list scrolls anyway), so it keeps its size
  const maxH = ctx.compact
    ? sample.mode === 'screenshot' && step === 'result'
      ? '360px'
      : step === 'found' && sample.mode !== 'screenshot'
        ? '240px'
        : '320px'
    : step === 'result'
      ? 'calc(100dvh - 160px)' // room for the Original and Fixed captions under the photo
      : 'calc(100dvh - 128px)'
  // there is no photo yet: desktop starts on StartScreen below, phones on the panel
  if (step === 'start') return null
  // on a phone the consent screen is about words, so the photo steps aside
  if (step === 'consent' && ctx.compact) return null
  if (step === 'result') {
    if (sample.mode === 'screenshot')
      return (
        <div className={className}>
          <Fit aspect={sample.aspect} maxH={maxH} count={2}>
            <ScreenshotPair sample={sample} showChanges={ctx.showChanges} className={ctx.compact ? '[--badge:16px]' : undefined} />
          </Fit>
        </div>
      )
    return (
      <div className={className}>
        <Fit aspect={sample.aspect} maxH={maxH}>
          <div className="relative">
            <CompareSlider sample={sample} showChanges={ctx.showChanges} initial={ctx.compact ? 46 : 50} />
            {/* over the fixed half, which is the photo the answer is about */}
            <VerdictChip state="far" corner="br" radius="xl" className="pointer-events-none absolute bottom-0 right-0" />
          </div>
          <CompareCaptions />
        </Fit>
      </div>
    )
  }
  const rectClues = sample.clues.filter((c) => c.rect)
  const chip =
    step === 'consent' ? null : step === 'scan' ? 'checking' : step === 'fixing' ? 'fixing' : step === 'miss' ? 'town' : step === 'unknown' ? 'unknown' : sample.before
  return (
    <div className={className}>
      <Fit aspect={sample.aspect} maxH={maxH}>
        <PhotoSlot
          aspect={sample.aspect}
          slot={sample.slot}
          photo={sample.photo}
          screen={sample.screen}
          tone={step === 'fixing' ? 'fixed' : 'original'}
          // a phone-size screenshot packs its clues close together, so its badges are a size smaller
          // (the result pair does the same)
          className={ctx.compact && sample.mode === 'screenshot' ? '[--badge:16px]' : undefined}
        >
          {step === 'scan' ? <ScanSweep /> : null}
          {step === 'scan'
            ? rectClues.slice(0, Math.max(0, ctx.progress)).map((c, i) => (
                <ClueOutline key={c.n} rect={c.rect!} tone="scan" animate delay={i * 60} />
              ))
            : null}
          {step === 'found'
            ? rectClues.map((c) => (
                <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone="clue" highlight={ctx.hovered === c.n} />
              ))
            : null}
          {step === 'fixing'
            ? rectClues
                .filter((c) => !c.fix.startsWith('Kept'))
                .slice(0, Math.max(1, ctx.progress))
                .map((c, i) => <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone="change" animate delay={i * 60} />)
            : null}
          {step === 'miss' ? <ClueOutline rect={{ x: 4, y: 6, w: 92, h: 58 }} tone="clue" /> : null}
        </PhotoSlot>
        {chip ? (
          <VerdictChip
            state={chip}
            // flush in the photo's corner; a phone-size screenshot is narrower than the label, so there
            // it sits in the middle of the bottom edge
            corner={ctx.compact && sample.mode === 'screenshot' ? 'b' : 'bl'}
            radius="xl"
            className={cn(
              'pointer-events-none absolute bottom-0',
              ctx.compact && sample.mode === 'screenshot' ? 'left-1/2 -translate-x-1/2' : 'left-0',
            )}
          />
        ) : null}
      </Fit>
    </div>
  )
}

/*
  The desktop start: one centred column of the heading, the drop area (which is also the button
  that opens the file picker) and the samples under it. The owner found the old one redundant
  (Dec 20): a big empty zone, "Take a photo" and "Choose from your photos" did the same job, and
  most computers have no camera to take one with. The heading sits on the grain band, and the
  white drop card straddles the band's edge. Phones start on the panel, with "Take a photo".
*/
export function StartScreen({ ctx }: { ctx: FlowCtx }) {
  return (
    <div className="mx-auto flex w-full max-w-[960px] flex-col items-center text-center">
      <h2 className="scheme-night text-[44px] font-semibold leading-[52px] tracking-[-0.02em] text-ink-1">
        Fix a photo before you post it
      </h2>
      <p className="scheme-night mt-3 text-lead text-ink-2">Pick one you took where you’re standing now</p>
      {/* on a shorter window the card is less tall, so the samples stay in view on a laptop */}
      <div className="relative mt-10 w-full max-w-[760px] [@media(max-height:860px)]:mt-8">
        <StartBand />
        <PhotoDrop className="py-20 [@media(max-height:860px)]:py-12" onPhoto={() => ctx.go('consent')} />
      </div>
      <p className="mt-12 text-body text-ink-3 [@media(max-height:860px)]:mt-10">Or try a sample</p>
      <SampleList ctx={ctx} center className="mt-5 w-[640px] gap-6" />
    </div>
  )
}

/*
  The start's band, the owner's grain pick (Dec 20): navy to the brand blue at 160 degrees with
  film grain, from the top of the page down to an edge that rises 6 degrees across the page, like
  the landing's bands. The edge crosses the middle of the page 24 px under the drop card, so it
  passes behind the card's lower right corner and stays clear of "Or try a sample" at any width.
  It is placed from the card, so the top is measured: the band starts at the top of the page
  whatever sits above the card.
*/
function StartBand() {
  const ref = React.useRef<HTMLDivElement>(null)
  React.useLayoutEffect(() => {
    const band = ref.current
    const anchor = band?.parentElement
    const column = anchor?.parentElement
    if (!band || !anchor || !column) return
    const place = () => {
      band.style.top = `${-Math.round(anchor.getBoundingClientRect().top + window.scrollY)}px`
    }
    place()
    const ro = new ResizeObserver(place)
    ro.observe(column)
    window.addEventListener('resize', place)
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', place)
    }
  }, [])
  return (
    <div
      ref={ref}
      aria-hidden
      className="grain pointer-events-none absolute bottom-[calc(-24px-5.255vw)] left-[calc(50%-50vw)] -z-10 w-screen [--grain:0.3]"
      style={{ backgroundImage: 'var(--start-gradient)', clipPath: 'polygon(0 0, 100% 0, 100% calc(100% - 10.51vw), 0 100%)' }}
    />
  )
}

function SampleList({ ctx, center, className }: { ctx: FlowCtx; center?: boolean; className?: string }) {
  return (
    <ul className={cn('grid grid-cols-3 gap-3', className)}>
      {SAMPLES.map((s) => (
        <li key={s.id}>
          <button
            onClick={() => ctx.pick(s.id)}
            className={cn('group flex w-full flex-col gap-2 rounded-lg', center ? 'items-center text-center' : 'text-left')}
            aria-label={`Try the ${s.name.toLowerCase()} sample`}
          >
            <span
              data-slot={s.slot}
              className={cn(
                'relative block aspect-square w-full overflow-hidden rounded-lg bg-slot transition-[box-shadow,translate] duration-[var(--dur-menu)] ease-[var(--ease)] group-hover:-translate-y-0.5 group-active:translate-y-0 group-active:scale-[0.98]',
                s.screen && 'ring-1 ring-[var(--hairline-strong)]',
                'group-hover:shadow-[0_0_0_2px_var(--brand)]',
              )}
            >
              {s.photo ? (
                <img
                  src={s.photo.original}
                  alt=""
                  draggable={false}
                  decoding="async"
                  loading="lazy"
                  className="absolute inset-0 size-full object-cover"
                />
              ) : s.screen === 'ride' ? (
                <ScreenShot version="original" />
              ) : null}
            </span>
            <span className="text-small text-ink-2">{s.name}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

function ScreenshotPair({ sample, showChanges, className }: { sample: Sample; showChanges: boolean; className?: string }) {
  return (
    <div className={cn('grid grid-cols-2 gap-3', className)}>
      {(['original', 'fixed'] as const).map((side) => (
        <figure key={side} className="flex flex-col gap-2">
          <PhotoSlot aspect={sample.aspect} slot={`${side === 'original' ? 'Original' : 'Fixed'}. ${sample.slot}`} photo={sample.photo} screen={sample.screen} tone={side}>
            {sample.clues.map((c) =>
              c.rect ? (
                side === 'original' ? (
                  <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" />
                ) : showChanges ? (
                  <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="change" />
                ) : null
              ) : null,
            )}
          </PhotoSlot>
          <figcaption className="text-small text-ink-3">{side === 'original' ? 'Original' : 'Fixed'}</figcaption>
        </figure>
      ))}
    </div>
  )
}

/* ---------- panel: words, lists and actions ---------- */

export function Panel({ ctx }: { ctx: FlowCtx }) {
  const { sample, step } = ctx
  const compact = React.useContext(CompactContext)
  // Names only, like a model's effort picker. Max warns before it runs, as the plan asks.
  const picker = (
    <div className="flex flex-col gap-2">
      <PrivacyLevel value={ctx.level} onChange={ctx.setLevel} />
      {ctx.level === 'max' ? <p className="text-center text-small text-ink-2">Max changes more of the photo. It may look edited.</p> : null}
    </div>
  )
  switch (step) {
    case 'start':
      // phones only: a desktop starts on StartScreen. A phone leads with its camera.
      return (
        <PanelShell
          title="Fix a photo before you post it"
          lead="Take it here, or pick one you took where you’re standing now"
          actions={
            <>
              <Button size="tall" className="w-full" onClick={() => ctx.go('consent')}>
                <Camera strokeWidth={1.75} /> Take a photo
              </Button>
              <Button size="tall" variant="secondary" className="w-full" onClick={() => ctx.go('consent')}>
                Choose from your photos
              </Button>
            </>
          }
        >
          <div>
            <p className="mb-3 text-small text-ink-3">Or try a sample</p>
            <SampleList ctx={ctx} />
          </div>
        </PanelShell>
      )
    case 'consent':
      return (
        <PanelShell
          title="Before anything leaves your phone"
          actions={
            <>
              <label className="mb-2 flex min-h-12 cursor-pointer items-center gap-3 rounded-lg bg-raised px-4 py-3">
                <Checkbox checked={ctx.adult} onCheckedChange={(v) => ctx.setAdult(v === true)} />
                <span className="text-body text-ink-1">I’m 18 or older</span>
              </label>
              <Button size="tall" className="w-full" disabled={!ctx.adult} onClick={() => ctx.go('scan')}>
                Agree and check
              </Button>
              <Button size="tall" variant="ghost" className="w-full" onClick={() => ctx.go('start')}>
                Not now
              </Button>
            </>
          }
        >
          <ul className="flex flex-col gap-4">
            <Fact icon={Smartphone}>The scan runs on your phone. Hidden data is removed here first.</Fact>
            <Fact icon={Send}>An AI then tests a shrunk copy of the fixed photo. It isn’t stored.</Fact>
            <Fact icon={Locate}>We read your location once, to know what counts as near you. We never keep it.</Fact>
            <Fact icon={EyeOff}>We keep counts only. Never your photo, your place or the AI’s guess.</Fact>
          </ul>
        </PanelShell>
      )
    case 'scan':
      return (
        <PanelShell title="Checking your photo" lead="Each step lights up as it finishes">
          <StepList steps={SCAN_STEPS} active={ctx.progress} />
        </PanelShell>
      )
    case 'found': {
      const n = sample.clues.filter((c) => c.rect).length
      return (
        <PanelShell
          title={sample.before === 'block' ? 'This photo shows your block' : 'This photo shows your town'}
          lead={
            ctx.compact
              ? `An AI placed it from these ${n} clues` // short on phones so every clue fits above the actions
              : `An AI placed it from ${n} clues. Each one can be swapped for a believable stand-in.`
          }
          actions={
            <>
              {/* beside the button on desktop; on phones it sits under the clues so the action bar stays short */}
              {compact ? null : <div className="mb-2">{picker}</div>}
              <Button size="tall" className="w-full" onClick={() => ctx.go('fixing')}>
                {ctx.level === 'max' ? 'Fix with Max' : 'Fix quietly'}
              </Button>
              <Button size="tall" variant="ghost" className="w-full" onClick={() => ctx.go('start')}>
                Choose another photo
              </Button>
            </>
          }
        >
          <Findings clues={sample.clues} mode="found" hovered={ctx.hovered} onHover={ctx.setHovered} dense={ctx.compact} />
          {compact ? <div className="pb-3">{picker}</div> : null}
        </PanelShell>
      )
    }
    case 'fixing':
      return (
        <PanelShell
          title={ctx.level === 'max' ? 'Fixing with Max' : 'Fixing quietly'}
          lead={ctx.level === 'max' ? 'Max changes more of the photo, so it takes longer' : 'Only the pixels inside each clue change'}
        >
          <StepList steps={FIX_STEPS} active={ctx.progress} />
        </PanelShell>
      )
    case 'result':
      return (
        <PanelShell
          title={sample.mode === 'screenshot' ? 'Swapped, not blurred' : 'The AI missed'}
          lead={
            sample.mode === 'screenshot'
              ? 'Every leak now points to the same decoy town, so nothing looks covered up'
              : 'We fixed the photo, then the same AI tried again and landed far off'
          }
          actions={
            <>
              <Button size="tall" className="w-full" onClick={ctx.share}>
                {sample.mode === 'screenshot' ? 'Share fixed screenshot' : 'Share fixed photo'}
              </Button>
              <Button size="tall" variant="ghost" className="w-full" onClick={ctx.shareOriginal}>
                Share original anyway
              </Button>
            </>
          }
        >
          <BandProof before={sample.before} after={sample.after} tested="A quick AI attack" />
          <label className="flex min-h-11 cursor-pointer items-center justify-between gap-4 border-y border-hairline py-2">
            <span className="text-body text-ink-1">Show changes</span>
            <Switch checked={ctx.showChanges} onCheckedChange={ctx.setShowChanges} />
          </label>
          <Accordion type="single" collapsible className="-mt-2">
            <AccordionItem value="changed" className="border-0">
              <AccordionTrigger className="py-3 text-body">What changed</AccordionTrigger>
              <AccordionContent>
                <Findings clues={sample.clues} mode="fixed" />
              </AccordionContent>
            </AccordionItem>
          </Accordion>
          <p className="text-small text-ink-3">Clues checked against OpenStreetMap data © OpenStreetMap contributors</p>
        </PanelShell>
      )
    case 'miss':
      return (
        <PanelShell
          title="We can’t hide this one quietly"
          lead="The view itself gives the place away. Blurring it would show, so we don’t."
          actions={
            <>
              <Button size="tall" className="w-full">
                Try the deep fix
              </Button>
              <Button size="tall" variant="ghost" className="w-full" onClick={() => ctx.go('start')}>
                Choose another photo
              </Button>
            </>
          }
        >
          <BandProof before="town" after="town" tested="A quick AI attack" />
          <p className="text-small text-ink-3">The deep fix changes the whole photo a little, and it can still miss. We’ll say so if it does.</p>
        </PanelShell>
      )
    case 'unknown':
      return (
        <PanelShell
          title="We couldn’t check this one"
          lead="The check didn’t finish, so this photo hasn’t passed. Nothing was saved."
          actions={
            <>
              <Button size="tall" className="w-full" onClick={() => ctx.go('scan')}>
                Try again
              </Button>
              <Button size="tall" variant="ghost" className="w-full" onClick={() => ctx.go('start')}>
                Choose another photo
              </Button>
            </>
          }
        >
          <p className="text-small text-ink-3">This happens when an AI refuses a photo or takes too long. It never counts as a pass.</p>
        </PanelShell>
      )
  }
}

function PanelShell({
  title,
  lead,
  children,
  actions,
}: {
  title: string
  lead?: string
  children?: React.ReactNode
  actions?: React.ReactNode
}) {
  const compact = React.useContext(CompactContext)
  return (
    // on phones the panel fills the screen so the actions sit at the bottom; on desktop it is only as
    // tall as its content, so the column can centre it against the photo
    <div className={cn('flex flex-col', compact && 'flex-1')}>
      <div className="flex flex-col gap-2">
        <h2
          className={cn(
            'text-[24px] font-semibold leading-[30px] tracking-[-0.01em] text-ink-1',
            !compact && 'lg:text-section lg:leading-[44px] lg:tracking-[-0.02em]',
          )}
        >
          {title}
        </h2>
        {lead ? <p className="text-body text-ink-2">{lead}</p> : null}
      </div>
      {children ? <div className={cn('mt-6 flex flex-col gap-6', !compact && 'lg:mt-8')}>{children}</div> : null}
      {actions ? (
        <div
          className={cn(
            'flex flex-col gap-2 pt-8',
            // on phones the actions sit in a bar at the bottom; on desktop they follow the content
            compact && 'sticky bottom-0 z-10 -mx-4 mt-auto gap-1 bg-page px-4 pb-7 pt-3 shadow-[0_-1px_0_var(--hairline)]',
          )}
        >
          {actions}
        </div>
      ) : null}
    </div>
  )
}

function Fact({ icon: Icon, children }: { icon: React.ComponentType<{ className?: string; strokeWidth?: number }>; children: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <Icon className="mt-0.5 size-[18px] shrink-0 text-ink-3" strokeWidth={1.5} />
      <span className="text-body text-ink-2">{children}</span>
    </li>
  )
}

const BAND_TEXT: Record<Band, string> = { block: 'text-block', town: 'text-town', far: 'text-far' }

/* The proof line: before and after, in bands only. */
export function BandProof({
  before,
  after,
  tested,
  className,
}: {
  before: Band
  after: Band
  tested?: string
  className?: string
}) {
  return (
    <dl className={cn('grid grid-cols-2 overflow-hidden rounded-xl shadow-[inset_0_0_0_1px_var(--hairline)]', className)}>
      {(
        [
          ['Before the fix', before],
          ['After the fix', after],
        ] as const
      ).map(([k, b], i) => (
        <div key={k} className={cn('flex flex-col gap-2 p-4', i === 1 && 'border-l border-hairline')}>
          <dt className="text-small text-ink-3">{k}</dt>
          <dd className={cn('text-body font-semibold tracking-[-0.01em]', BAND_TEXT[b])}>{BAND_LABEL[b]}</dd>
        </div>
      ))}
      {tested ? (
        <div className="col-span-2 flex items-center justify-between gap-4 border-t border-hairline px-4 py-3">
          <dt className="text-small text-ink-3">Tested against</dt>
          <dd className="text-small text-ink-1">{tested}</dd>
        </div>
      ) : null}
    </dl>
  )
}
