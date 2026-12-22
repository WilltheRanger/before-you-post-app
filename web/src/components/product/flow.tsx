import * as React from 'react'
import { Brush, Camera, ChevronRight, Download, FileIcon, Locate, Server, Share, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { BAND_LABEL } from '@/components/brand/band'
import { cn } from '@/lib/utils'
import { FIX_STEPS, LIVE_STEPS, SAMPLES, SCAN_STEPS, type Clue, type Rect, type Sample } from '@/lib/samples'
import { PhotoSlot, ClueOutline } from './photo-slot'
import { VerdictChip, type ChipState } from './verdict-chip'
import { ScanSweep } from './scan-sweep'
import { StepList } from './step-list'
import { Findings } from './findings'
import { CompareSlider } from './compare-slider'
import { ScreenShot } from './ride-screen'
import { LEVELS, LEVEL_NAME, PrivacyLevel, type Level } from './privacy-level'
import { PhotoDrop } from './photo-drop'
import { CompactContext, PageHeadingContext } from './layout-context'
import { HoldToSee, useGuard, useOriginalHidden } from './guard'
import { Receipt } from './receipt'
import { SaveToAccount } from '@/components/account/save-to-account'
import type { savePhoto } from '@/lib/account'
import { kept, missLead, missTitle, showing, type Sent } from '@/lib/outcome'

export { CompactContext, PageHeadingContext }

export type StepId = 'start' | 'consent' | 'scan' | 'found' | 'fixing' | 'result' | 'miss' | 'unscored' | 'unknown'

export type FlowCtx = {
  sample: Sample
  step: StepId
  progress: number // index of the active named step while scanning or fixing
  adult: boolean
  setAdult: (v: boolean) => void
  level: Level // how hard the fix works: Normal, Strong or Max
  setLevel: (l: Level) => void
  hovered: number | null
  setHovered: (n: number | null) => void
  go: (s: StepId, level?: Level) => void // with a level: fix it again, at that one
  pick: (id: Sample['id']) => void
  share: () => void // share or save the fixed copy of their own photo
  compact?: boolean // inside a phone frame
  onPhoto?: (file: File) => void // a photo of the user's own, fixed on the server (api.ts)
  choose?: (camera: boolean) => void // opens the camera or the photo library
  /** Set for the person's own photo, where everything comes from the server. Without it this is a sample:
      a made-up photo with a recorded answer of the server's, or with prepared ones. Nothing is sent, and the
      screens say so. */
  own?: {
    scored: boolean // taken where they may be standing now, so the fixed copy can get a score
    clues: Clue[] // what the server has found and changed so far
    shares: boolean // this device opens its share sheet; others download the copy
    demo?: boolean // the server gives example answers
    why?: string // why the check didn't finish, or why there is no score
    sent?: Sent // what left this device, once there is an answer
  }
  /** Set for a sample that plays what the server answered about it (lib/recording.ts). */
  recorded?: {
    on: string // the day of the recording
    clues: Clue[] // what the server has found and changed so far
  }
  /** what "Save to your account" keeps: the fixed copy only. The screens board saves its sample's picture. */
  saveInput?: () => Promise<Parameters<typeof savePhoto>[0]> | Parameters<typeof savePhoto>[0]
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
  // on desktop the photo takes the column's full height (header 64 + 32 above and below). On a phone it
  // is one size through the steps, and the found list sits in two columns so every clue fits under it on
  // a 390 by 844 screen (it was 240 px tall there, the audit found it too small)
  // (318 in the drawn phones, whose status bar and app bar stand 22 px taller than the page's header).
  // With the browser's own bars showing, a phone's window is as short as 550 px, so there it gives way.
  const maxH = ctx.compact ? (given.compact ? '318px' : 'min(340px, 40svh)') : 'calc(100dvh - 128px)'
  // there is no photo yet: desktop starts on StartScreen below, phones on the panel
  if (step === 'start') return null
  if (isEnding(step)) return <Bleed ctx={ctx} drawn={given.compact} className={className} />
  // on a phone the consent screen is about words, so the photo steps aside
  if (step === 'consent' && ctx.compact) return null
  const rectClues = sample.clues.filter((c) => c.rect)
  // the server finds, fixes and checks a photo again in one go
  const live = step === 'scan' ? (ctx.own ?? ctx.recorded) : undefined
  const swapping = !!live && ctx.progress === 1
  const chip =
    step === 'consent' ? null : step === 'fixing' || swapping ? 'fixing' : step === 'scan' ? 'checking' : sample.before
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
          {step === 'scan' && !swapping ? <ScanSweep /> : null}
          {live?.clues.map((c) => (
            <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone={c.changed ? 'change' : 'scan'} animate highlight={ctx.hovered === c.n} />
          ))}
          {step === 'scan' && !live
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
        </PhotoSlot>
        {/* screen security: the original shows only while this is held (guard.tsx) */}
        {step !== 'fixing' ? <HoldToSee place="center" /> : null}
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

/* ---------- the endings: the result, can't hide quietly, fixed but not scored, couldn't check ---------- */

const ENDINGS: StepId[] = ['result', 'miss', 'unscored', 'unknown']
export const isEnding = (s: StepId) => ENDINGS.includes(s)

/*
  The endings (option C "Full bleed", the owner's pick, Dec 20). On a desktop the photo is the whole
  left side of the window, edge to edge and as tall as the window under the header, with no frame
  and no radius; it stays put if the words run longer than the window. On a phone it runs edge to
  edge across the screen. The answer sits flush in its bottom right corner, over the fixed half of
  the slider. A very tall window caps it at 62% of the width and centres it. A screenshot pair can't
  fill a photo's shape, so it sits in the middle of the same space on a quiet ground. So does a photo
  too tall for a phone's window, so the headline under it always shows without scrolling.
*/
function Bleed({ ctx, drawn, className }: { ctx: FlowCtx; drawn?: boolean; className?: string }) {
  const { sample, step, compact } = ctx
  const screenshot = sample.mode === 'screenshot'
  const guard = useGuard()
  // both compare the two copies: with a score, and without one
  const compared = step === 'result' || step === 'unscored'
  // a checked photo of the user's own says what the last attack found; the sample's miss shows its town
  const chip: ChipState = step === 'unknown' ? 'unknown' : step === 'miss' && !ctx.own ? 'town' : (sample.after ?? 'unscored')
  // the after label belongs to the fixed copy, so it steps away while screen security shows the original
  const label =
    compared && guard.on && guard.shown ? null : (
      <VerdictChip state={chip} corner="br" radius={screenshot ? 'xl' : 'none'} className="pointer-events-none absolute bottom-0 right-0" />
    )
  const photo =
    compared && screenshot ? (
      <ScreenshotPair sample={sample} label={label} className={cn('w-full', compact ? '[--badge:16px]' : 'px-[8%] py-[6%]')} />
    ) : compared ? (
      <div className="relative w-full">
        <CompareSlider sample={sample} initial={compact ? 46 : 50} radius="rounded-none" eager />
        {label}
      </div>
    ) : (
      <div className={cn('relative', screenshot && !compact ? 'mx-auto w-[56%]' : 'w-full')}>
        <PhotoSlot
          aspect={sample.aspect}
          slot={sample.slot}
          photo={sample.photo}
          screen={sample.screen}
          tone={step === 'miss' ? 'fixed' : 'original'}
          radius={screenshot ? 'rounded-xl' : 'rounded-none'}
          eager
        >
          {/* what still places the photo after the quiet fix */}
          {step === 'miss'
            ? sample.clues.filter((c) => c.rect && showing(c)).map((c) => <ClueOutline key={c.n} rect={pad(c.rect!)} tone="clue" label="Still shows" />)
            : null}
        </PhotoSlot>
        {step === 'unknown' ? <HoldToSee place="center" radius={screenshot ? 'xl' : 'none'} /> : null}
        {label}
      </div>
    )
  // On a phone it spans the screen and starts right under the header, whatever spacing the stage was given.
  // The 296 px are what has to show with it: the header, the headline with three lines, and the buttons
  // (svh: with the browser's bars showing). A drawn phone leaves it the same room.
  if (compact) {
    const room = drawn ? '516px' : 'max(240px, 100svh - 296px)'
    const pair = compared && screenshot
    return (
      <div className={cn(className, '-mx-4 mt-0 w-auto bg-sunken', screenshot && 'px-4 py-5')}>
        {/* the screenshots' own margins and captions take 68 of it */}
        <Fit aspect={sample.aspect} maxH={screenshot ? `(${room} - 68px)` : room} count={pair ? 2 : 1}>
          {photo}
        </Fit>
      </div>
    )
  }
  return (
    <div
      className={cn('sticky top-16 flex h-[calc(100dvh-64px)] items-center self-start bg-sunken', className)}
      style={{ width: `min(62vw, calc((100dvh - 64px) * ${screenshot ? 0.8 : ratio(sample.aspect)}))` }}
    >
      {photo}
    </div>
  )
}
// A little room around the clue, as far as the photo goes.
function pad(r: Rect, p = 2): Rect {
  const x = Math.max(0, r.x - p)
  const y = Math.max(0, r.y - p)
  return { ...r, x, y, w: Math.min(100, r.x + r.w + p) - x, h: Math.min(100, r.y + r.h + p) - y }
}

/* A window onto one clue, twice its width and a little taller, kept inside the picture. */
function crop(r: Rect, W: number, H: number, aspect = 2) {
  const cx = ((r.x + r.w / 2) / 100) * W
  const cy = ((r.y + r.h / 2) / 100) * H
  let w = (r.w / 100) * W * 1.35
  let h = w / aspect
  const minH = (r.h / 100) * H * 1.6
  if (h < minH) {
    h = minH
    w = h * aspect
  }
  w = Math.min(w, W)
  h = Math.min(h, H)
  return { x: Math.max(0, Math.min(W - w, cx - w / 2)), y: Math.max(0, Math.min(H - h, cy - h / 2)), w, h, W, H }
}

/*
  One change, shown rather than told: the clue cropped from the original beside the same crop of the
  fixed photo, then its name and what happened to it. A kept clue shows once; data hidden in the
  file has no place in the picture, so it gets a plain tag.
*/
function CropPair({ sample, c }: { sample: Sample; c: Clue }) {
  const compact = React.useContext(CompactContext)
  // under screen security the original's crop waits too: the fixed crop shows alone until it's held
  const hidden = useOriginalHidden()
  const tones = kept(c) ? (['original'] as const) : hidden ? (['fixed'] as const) : (['original', 'fixed'] as const)
  // the photos are 928 by 1152; the drawn screenshot is laid out at 390 by 844
  const [W, H] = sample.screen ? [390, 844] : (sample.size ?? [928, 1152])
  return (
    <li className="flex items-center gap-4 py-3">
      <div className={cn('flex shrink-0 gap-1', compact ? 'w-[132px]' : 'w-[168px]')}>
        {c.rect ? (
          tones.map((t) => (
            <PhotoSlot
              key={t}
              aspect="2 / 1"
              slot={`${c.type}, ${t}`}
              photo={sample.photo}
              screen={sample.screen}
              tone={t}
              // a kept clue is the same in both copies, so under screen security the fixed crop stands in
              hiddenAs="fixed"
              radius="rounded-md"
              view={crop(c.rect!, W, H)}
              className={tones.length === 1 ? 'w-full' : 'w-1/2'}
            />
          ))
        ) : (
          // a clue in the file, not the picture: a plain tile the size of one crop, with the file mark the clue
          // list uses (an outlined box across the pair read as a disabled button)
          <div aria-hidden className="grid aspect-[2/1] w-1/2 place-items-center rounded-md bg-slot text-ink-3">
            <FileIcon className="size-4" strokeWidth={1.5} />
          </div>
        )}
      </div>
      <div className="min-w-0">
        <p className="text-body text-ink-1">{c.type}</p>
        <p className="text-small text-ink-3">{c.fix}</p>
      </div>
    </li>
  )
}

function CropList({ sample, clues }: { sample: Sample; clues: Clue[] }) {
  return (
    <ol className="flex flex-col divide-y divide-[var(--hairline)] border-y border-hairline">
      {clues.map((c) => (
        <CropPair key={c.n} sample={sample} c={c} />
      ))}
    </ol>
  )
}

/*
  The prompt before the original goes out: the two photos side by side, the fixed one ringed as the
  one to send, each with its answer in the corner. The buttons do the choosing. Planned for the phone
  app, where a photo comes in from the share sheet and has to go out again. On the web the original
  never leaves the person's gallery, so only the screens board draws it (it used to open from a
  sample, where neither button could share anything).
*/
export function WhichOneGoesOut({
  sample,
  onShareFixed,
  onShareOriginal,
}: {
  sample: Sample
  onShareFixed?: () => void
  onShareOriginal?: () => void
}) {
  const compact = React.useContext(CompactContext)
  const word = sample.mode === 'screenshot' ? 'screenshot' : 'photo'
  return (
    <div className="flex flex-col">
      <div className="grid grid-cols-2 gap-4">
        {(
          [
            ['Fixed', sample.after ?? 'unscored', true],
            ['Original', sample.before ?? 'unscored', false],
          ] as const
        ).map(([name, band, picked]) => (
          <figure key={name} className="flex flex-col">
            <div
              className={cn(
                'relative mx-auto w-full rounded-[14px] p-[3px]',
                picked ? 'shadow-[0_0_0_2px_var(--brand)]' : 'shadow-[0_0_0_1px_var(--hairline-strong)]',
              )}
              // a tall screenshot is held to a height, so the prompt fits on a phone
              style={sample.mode === 'screenshot' ? { maxWidth: `${(compact ? 220 : 300) * ratio(sample.aspect) + 6}px` } : undefined}
            >
              <PhotoSlot
                aspect={sample.aspect}
                slot={`${name}. ${sample.slot}`}
                photo={sample.photo}
                screen={sample.screen}
                tone={name === 'Fixed' ? 'fixed' : 'original'}
                radius="rounded-xl"
                className={sample.mode === 'screenshot' ? '[--badge:14px]' : undefined}
              >
                {name === 'Original'
                  ? sample.clues.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} tone="clue" /> : null))
                  : null}
              </PhotoSlot>
              {/* screen security: the original's frame is empty until held (guard.tsx) */}
              {name === 'Original' ? <HoldToSee place="center" className="inset-[3px]" /> : null}
              <VerdictChip state={band} corner="bl" radius="xl" className="pointer-events-none absolute bottom-[3px] left-[3px]" />
            </div>
            <figcaption className={cn('mt-2 text-body', picked ? 'font-semibold text-ink-1' : 'text-ink-2')}>{name}</figcaption>
          </figure>
        ))}
      </div>
      <div className="mt-6 flex flex-col gap-2">
        <Button size="tall" className="w-full" onClick={onShareFixed}>
          Share fixed {word}
        </Button>
        <Button size="tall" variant="ghost" className="w-full" onClick={onShareOriginal}>
          Share original anyway
        </Button>
      </div>
    </div>
  )
}

const START_LEAD = 'We find what gives your place away and swap it for something believable'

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
      <h1 className="scheme-night text-[44px] font-semibold leading-[52px] tracking-[-0.02em] text-ink-1">
        Fix a photo before you post it
      </h1>
      <p className="scheme-night mt-3 text-lead text-ink-2">{START_LEAD}</p>
      {/* on a shorter window the card is less tall, so the samples stay in view on a laptop */}
      <div className="relative mt-10 w-full max-w-[760px] [@media(max-height:860px)]:mt-8">
        <StartBand />
        <PhotoDrop className="py-20 [@media(max-height:860px)]:py-12" onPhoto={(f) => (ctx.onPhoto ? ctx.onPhoto(f) : ctx.go('consent'))} />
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

function SampleList({ ctx, center, rows, className }: { ctx: FlowCtx; center?: boolean; rows?: boolean; className?: string }) {
  /* The thumbnail is hidden from screen readers (the ride sample draws a whole screenshot, whose words
     made the button's name differ from what it shows), so each button is named by its visible words. */
  const thumb = (s: Sample, size: string) => (
    <span
      aria-hidden
      data-slot={s.slot}
      className={cn(
        'relative block shrink-0 overflow-hidden rounded-lg bg-slot transition-[box-shadow,translate] duration-[var(--dur-menu)] ease-[var(--ease)]',
        size,
        s.screen && 'ring-1 ring-[var(--hairline-strong)]',
      )}
    >
      {s.photo ? (
        <img src={s.photo.original} alt="" draggable={false} decoding="async" loading="lazy" className="absolute inset-0 size-full object-cover" />
      ) : s.screen === 'ride' ? (
        <ScreenShot version="original" />
      ) : null}
    </span>
  )
  if (rows)
    // phones: one row per sample, with what an AI reads in it, so the start has something to try
    // where it used to leave a gap above the buttons
    return (
      <ul className={cn('-mx-2 flex flex-col', className)}>
        {SAMPLES.map((s) => (
          <li key={s.id}>
            <button
              onClick={() => ctx.pick(s.id)}
              className="flex w-full items-center gap-4 rounded-xl p-2 text-left transition-colors duration-[var(--dur-press)] hover:bg-raised active:bg-raised"
            >
              {thumb(s, 'size-14')}
              <span className="min-w-0 flex-1">
                <span className="block text-body font-medium text-ink-1">
                  <span className="sr-only">Try the </span>
                  {s.name}
                  <span className="sr-only"> sample</span>
                </span>
                <span className="block truncate text-small text-ink-3">{s.hint}</span>
              </span>
              <ChevronRight aria-hidden className="size-[18px] shrink-0 text-ink-3" strokeWidth={1.75} />
            </button>
          </li>
        ))}
      </ul>
    )
  return (
    <ul className={cn('grid grid-cols-3 gap-3', className)}>
      {SAMPLES.map((s) => (
        <li key={s.id}>
          <button
            onClick={() => ctx.pick(s.id)}
            className={cn('group flex w-full flex-col gap-2 rounded-lg', center ? 'items-center text-center' : 'text-left')}
          >
            {thumb(
              s,
              'aspect-square w-full group-hover:-translate-y-0.5 group-hover:shadow-[0_0_0_2px_var(--brand)] group-active:translate-y-0 group-active:scale-[0.98]',
            )}
            <span className="text-small text-ink-2">
              <span className="sr-only">Try the </span>
              {s.name}
              <span className="sr-only"> sample</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

function ScreenshotPair({ sample, label, className }: { sample: Sample; label?: React.ReactNode; className?: string }) {
  return (
    <div className={cn('grid grid-cols-2 gap-3', className)}>
      {(['original', 'fixed'] as const).map((side) => (
        <figure key={side} className="flex flex-col gap-2">
          <div className="relative">
            <PhotoSlot aspect={sample.aspect} slot={`${side === 'original' ? 'Original' : 'Fixed'}. ${sample.slot}`} photo={sample.photo} screen={sample.screen} tone={side}>
              {side === 'original'
                ? sample.clues.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" /> : null))
                : label}
            </PhotoSlot>
            {/* beside the picture, not in it: a role="img" can't hold a button */}
            {side === 'original' ? <HoldToSee place="center" /> : null}
          </div>
          {/* ink-2: the pair sits on the sunken ground, where ink-3 fell to 4.4:1 */}
          <figcaption className="text-small text-ink-2">{side === 'original' ? 'Original' : 'Fixed'}</figcaption>
        </figure>
      ))}
    </div>
  )
}

/* ---------- panel: words, lists and actions ---------- */

export function Panel({ ctx }: { ctx: FlowCtx }) {
  const { sample, step, own, recorded } = ctx
  // phone frames pass compact in ctx; the live page on a phone sets it through CompactContext
  const compact = React.useContext(CompactContext) || !!ctx.compact
  const word = sample.mode === 'screenshot' ? 'screenshot' : 'photo'
  // The buttons at a step's end: the main one, and at most one beside it. On a phone they share a row, the
  // main one on the right, so the bar stays short and the words above it stay in view (a narrow screen or
  // big text puts the main one on top instead). A desktop stacks them.
  const main = (label: string, onClick: () => void, disabled = false) => (
    <Button size="tall" className={compact ? 'grow-[99] px-4' : 'w-full'} disabled={disabled} onClick={onClick}>
      {label}
    </Button>
  )
  const other = (label: string, onClick: () => void) => (
    <Button size="tall" variant="ghost" className={compact ? 'grow px-3' : 'w-full'} onClick={onClick}>
      {label}
    </Button>
  )
  const row = (first: React.ReactNode, second: React.ReactNode) =>
    compact ? (
      <div className="flex flex-wrap-reverse gap-x-2 gap-y-1">
        {second}
        {first}
      </div>
    ) : (
      <>
        {first}
        {second}
      </>
    )
  const another = () => other(compact ? 'Another photo' : 'Choose another photo', () => ctx.go('start'))
  switch (step) {
    case 'start':
      // phones only: a desktop starts on StartScreen. A phone leads with its camera.
      return (
        <PanelShell
          title="Fix a photo before you post it"
          lead={START_LEAD}
          band
          actions={
            <>
              <Button size="tall" className="w-full" onClick={() => (ctx.choose ? ctx.choose(true) : ctx.go('consent'))}>
                <Camera strokeWidth={1.75} /> Take a photo
              </Button>
              <Button size="tall" variant="secondary" className="w-full" onClick={() => (ctx.choose ? ctx.choose(false) : ctx.go('consent'))}>
                Choose from your photos
              </Button>
            </>
          }
        >
          <div>
            <p className="mb-1 text-small text-ink-3">Or try a sample</p>
            <SampleList ctx={ctx} rows />
          </div>
        </PanelShell>
      )
    // only the person's own photo gets here
    case 'consent':
      return (
        <PanelShell
          title="Your photo will be sent to our server"
          pinned={false} // every line above the button is there to be read first
          actions={
            <>
              <label className="mb-2 flex min-h-12 cursor-pointer items-center gap-3 rounded-lg bg-raised px-4 py-3">
                <Checkbox checked={ctx.adult} onCheckedChange={(v) => ctx.setAdult(v === true)} />
                <span className="text-body text-ink-1">I’m 18 or older</span>
              </label>
              {row(
                main('Agree and fix', () => ctx.go('scan'), !ctx.adult),
                other('Not now', () => ctx.go('start')),
              )}
            </>
          }
        >
          <ul className="flex flex-col gap-4">
            <Fact icon={Server}>
              {sample.clues.some((c) => c.group === 'Hidden data')
                ? 'Our server gets a copy of the picture. The location saved in the file stays on this device.'
                : 'Our server gets a copy of the picture, without the details saved in the file.'}
            </Fact>
            <Fact icon={Brush}>AI services see the photo and edit what gives you away. We may look up visible names with map services.</Fact>
            <Fact icon={Locate}>
              {own?.scored === false
                ? 'We only score a photo taken where you are now. This one has no location saved in it, so we fix it without a score.'
                : 'We check your current location and send a rounded one, to test whether the clues point near you.'}
            </Fact>
            <Fact icon={Trash2}>We discard the copy after the check. We keep counts and use a photo fingerprint to limit repeats for seven days.</Fact>
          </ul>
          {/* Names only, like a model's effort picker. Max warns before it runs, as the plan asks. A sample has
              no picker: it has one fixed picture, which no level would change. */}
          <div>
            <p className="mb-2 text-small text-ink-3">Privacy level</p>
            <div className="flex flex-col gap-2">
              <PrivacyLevel value={ctx.level} onChange={ctx.setLevel} />
              {ctx.level === 'max' ? <p className="text-center text-small text-ink-2">Max changes more of the photo. It may look edited.</p> : null}
            </div>
          </div>
        </PanelShell>
      )
    case 'scan': {
      const live = own ?? recorded
      return live ? (
        <PanelShell
          title={own ? 'Fixing your photo' : `Fixing a sample ${word}`}
          lead={
            recorded
              ? `A recording of our server fixing this made-up ${word} on ${recorded.on}. Your own takes about a minute.`
              : 'This usually takes about a minute'
          }
        >
          <StepList steps={LIVE_STEPS} active={ctx.progress} />
          <Findings clues={live.clues} mode="found" hovered={ctx.hovered} onHover={ctx.setHovered} dense={compact} />
        </PanelShell>
      ) : (
        <PanelShell title={`Checking a sample ${word}`} lead={`The ${word} is made up and its answers are prepared, so nothing is sent`}>
          <StepList steps={SCAN_STEPS} active={ctx.progress} />
        </PanelShell>
      )
    }
    // only a sample with prepared answers stops here: the server finds, fixes and checks again in one go
    case 'found': {
      const n = sample.clues.filter((c) => c.rect).length
      return (
        <PanelShell
          title={`This ${word} shows your ${sample.before}`}
          lead={
            compact
              ? `An AI could place it from these ${n} clues` // short on phones so every clue fits above the actions
              : `An AI could place it from ${n} clues. Each one can be swapped for a believable stand-in.`
          }
          actions={row(main('Fix quietly', () => ctx.go('fixing')), another())}
        >
          <Findings clues={sample.clues} mode="found" hovered={ctx.hovered} onHover={ctx.setHovered} dense={compact} />
        </PanelShell>
      )
    }
    case 'fixing':
      return (
        <PanelShell title="Fixing quietly" lead="Only the pixels inside each clue change">
          <StepList steps={FIX_STEPS} active={ctx.progress} />
        </PanelShell>
      )
    case 'result':
    case 'unscored': {
      const proof = [
        sample.before && `First try: ${BAND_LABEL[sample.before].toLowerCase()}.`,
        sample.clues.every(kept) ? 'We found nothing to swap.' : sample.after && `After the fix: ${BAND_LABEL[sample.after].toLowerCase()}.`,
        recorded
          ? `A made-up ${word}, and our server’s real answer from ${recorded.on}.`
          : !own && 'These answers were prepared, not checked live.',
      ]
        .filter(Boolean)
        .join(' ')
      const next = SAMPLES[(SAMPLES.findIndex((s) => s.id === sample.id) + 1) % SAMPLES.length]
      return (
        <PanelShell
          title={step === 'unscored' ? 'Fixed, but not scored' : sample.mode === 'screenshot' ? 'Swapped, not blurred' : 'The AI missed'}
          lead={
            step === 'unscored'
              ? own?.why
              : sample.mode === 'screenshot'
                ? `Every leak now points to one decoy town. ${proof}`
                : proof
          }
          actions={
            own
              ? row(main(`${own.shares ? 'Share' : 'Save'} fixed ${word}`, ctx.share), another())
              : // a made-up photo is nothing to share or save, so a sample leads on to their own
                row(
                  main('Fix your own photo', () => ctx.go('start')),
                  other(compact ? 'Another sample' : 'Try another sample', () => ctx.pick(next.id)),
                )
          }
          foot={own ? <Foot sent={own.sent} /> : null}
        >
          {own ? (
            <SaveToAccount
              input={
                ctx.saveInput ??
                (() => ({ kind: sample.mode, aspect: sample.aspect, after: sample.after, sample: sample.id === 'upload' ? undefined : sample.id }))
              }
            />
          ) : null}
          {sample.clues.length ? <CropList sample={sample} clues={sample.clues} /> : null}
        </PanelShell>
      )
    }
    case 'miss': {
      // The next level up changes more of the photo, so it gets a try before we give up on it.
      const next = own && LEVELS[LEVELS.indexOf(ctx.level) + 1]
      const band = own ? sample.after : 'town'
      return (
        <PanelShell
          title={missTitle(band, next)}
          lead={missLead(sample.clues, band, next)}
          actions={
            next
              ? row(main(`Try ${LEVEL_NAME[next]}`, () => ctx.go('scan', next)), another())
              : main('Choose another photo', () => ctx.go('start'))
          }
          foot={own ? <Foot sent={own.sent} /> : null}
        >
          {/* still better than posting the original, and the lead says what it gives away: a quiet row, like
              "Save to your account" under a pass */}
          {own ? (
            <div className="-my-2 flex min-h-11 items-center">
              <Button variant="ghost" className="-ml-2 px-2" onClick={ctx.share}>
                {own.shares ? <Share strokeWidth={1.5} /> : <Download strokeWidth={1.5} />}
                {own.shares ? 'Share' : 'Save'} this copy anyway
              </Button>
            </div>
          ) : null}
          {sample.clues.length ? (
            <CropList sample={sample} clues={[...sample.clues.filter(showing), ...sample.clues.filter((c) => !showing(c))]} />
          ) : null}
        </PanelShell>
      )
    }
    case 'unknown':
      return (
        <PanelShell
          title={own?.demo ? 'Test run complete' : 'We couldn’t check this one'}
          lead={
            own?.demo
              ? 'This server uses example results. Your photo has no live verdict.'
              : own?.why
                ? `${own.why} A check that didn’t finish never counts as a pass.`
                : 'The check didn’t finish. That never counts as a pass. Nothing was saved.'
          }
          actions={own?.demo ? main('Choose another photo', () => ctx.go('start')) : row(main('Try again', () => ctx.go('scan')), another())}
        />
      )
  }
}

/* Under an ending for their own photo: what left this device, and whose map it was checked on. */
function Foot({ sent }: { sent?: Sent }) {
  return (
    <>
      {sent ? <Receipt sent={sent} /> : null}
      <MapCredits />
    </>
  )
}

function MapCredits() {
  return (
    // the last line of an ending: on a phone it keeps clear of the button bar under it
    <p className="text-small text-ink-3 max-lg:pb-3">
      Map data from{' '}
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">
        © OpenStreetMap contributors
      </a>{' '}
      and{' '}
      <a href="https://overturemaps.org/attribution/" target="_blank" rel="noreferrer" className="underline">
        Overture Maps
      </a>
    </p>
  )
}

export function PanelShell({
  title,
  lead,
  band = false,
  children,
  actions,
  pinned = true,
  foot,
}: {
  title: string
  lead?: string
  band?: boolean // the phone start: the heading sits at the foot of the grain band
  children?: React.ReactNode
  actions?: React.ReactNode
  pinned?: boolean // desktop: the actions stay in a window that is too short for the rest
  foot?: React.ReactNode // small print: after the actions on desktop, before their bar on a phone
}) {
  const compact = React.useContext(CompactContext)
  const onPage = React.useContext(PageHeadingContext)
  const Heading = onPage ? 'h1' : 'h2'
  const onBand = band && compact
  return (
    // on phones the panel fills the screen so the actions sit at the bottom; on desktop it is only as
    // tall as its content, so the column can centre it against the photo
    <div className={cn('flex flex-col', compact && 'flex-1')}>
      <div
        className={cn(
          'flex flex-col gap-2',
          // The phone start, like the desktop one, puts its heading on the grain band (the audit found
          // the old start mostly empty). The band takes the room the samples and buttons leave, so
          // nothing floats in a gap, and its edge rises 6 degrees across the screen like the landing's.
          onBand && 'scheme-night relative isolate flex-1 justify-end pb-[73px]',
        )}
      >
        {onBand ? (
          <div
            aria-hidden
            className="grain pointer-events-none absolute bottom-0 left-[calc(-1*var(--gutter,16px))] right-[calc(-1*var(--gutter,16px))] top-[-240px] -z-10 [--grain:0.3]"
            style={{ backgroundImage: 'var(--start-gradient)', clipPath: 'polygon(0 0, 100% 0, 100% calc(100% - 41px), 0 100%)' }}
          />
        ) : null}
        <Heading
          className={cn(
            'text-[24px] font-semibold leading-[30px] tracking-[-0.01em] text-ink-1',
            !compact && 'lg:text-section lg:leading-[44px] lg:tracking-[-0.02em]',
            // on the band the heading has room to be the screen's headline, like the desktop start's
            onBand && 'text-[34px] leading-[40px] tracking-[-0.02em]',
          )}
        >
          {title}
        </Heading>
        {/* on the band the lead is as light as the heading: the band is brightest at its foot, where
            the softer ink fell to 3:1 */}
        {lead ? <p className={onBand ? 'text-lead text-ink-1' : 'text-body text-ink-2'}>{lead}</p> : null}
      </div>
      {children ? (
        <div className={cn('mt-6 flex flex-col gap-6', !compact && 'lg:mt-8', onBand && 'pb-3')}>
          {children}
          {compact ? foot : null}
        </div>
      ) : null}
      {actions ? (
        <div
          data-bar={(compact && onPage) || undefined}
          className={cn(
            'flex flex-col gap-2 pt-8',
            // on phones the actions sit in a bar at the bottom; on desktop they follow the content, and in
            // a short window the content fades out under them
            compact
              ? 'sticky bottom-0 z-10 -mx-4 mt-auto gap-1 bg-page px-4 pb-7 pt-3 shadow-[0_-1px_0_var(--hairline)]'
              : onPage &&
                  pinned &&
                  'sticky bottom-0 z-10 -mb-6 bg-[linear-gradient(to_top,var(--page)_calc(100%-32px),transparent)] pb-6',
          )}
        >
          {actions}
        </div>
      ) : null}
      {foot && !compact ? <div className="flex flex-col gap-6 pt-12">{foot}</div> : null}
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
