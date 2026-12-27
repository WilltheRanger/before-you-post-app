import * as React from 'react'
import { Brush, Camera, Download, Locate, Server, Share, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { FIX_STEPS, LIVE_USUAL, SAMPLES, SCAN_STEPS, liveSteps, type Clue, type Rect, type Sample } from '@/lib/samples'
import { PhotoSlot, ClueOutline } from './photo-slot'
import { VerdictChip, type ChipState } from './verdict-chip'
import { ScanSweep } from './scan-sweep'
import { StepBar } from './step-bar'
import { Clues } from './clues'
import { CompareHandle } from './compare-handle'
import { CompareSlider } from './compare-slider'
import { besideClues, ratio } from '@/lib/badges'
import { ScreenShot } from './ride-screen'
import { LEVELS, LEVEL_NAME, PrivacyLevel, type Level } from './privacy-level'
import { PhotoDrop } from './photo-drop'
import { CompactContext, PageHeadingContext } from './layout-context'
import { HoldToSee, useGuard } from './guard'
import { Receipt, Small } from './receipt'
import { SaveToAccount } from '@/components/account/save-to-account'
import { useSession, type savePhoto } from '@/lib/account'
import { listed } from '@/lib/listed'
import { alike as lookAlike, fixed, inView, kept, leftIn, MAX, missLead, missTitle, passLead, showing, viewLead, viewLeft, yours, yoursLead, yoursTitle, type Sent } from '@/lib/outcome'
import { AI_DAYS } from '@/lib/keeps'
import { barRef } from '@/lib/toast'

export { CompactContext, PageHeadingContext }

export type StepId = 'start' | 'consent' | 'scan' | 'found' | 'fixing' | 'result' | 'miss' | 'unscored' | 'unknown'

export type FlowCtx = {
  sample: Sample
  step: StepId
  progress: number // index of the active named step while scanning or fixing
  level: Level // how hard the fix works: Normal, Strong or Max
  setLevel: (l: Level) => void
  hovered: number | null
  setHovered: (n: number | null) => void
  go: (s: StepId, level?: Level) => void // with a level: fix it again, at that one
  pick: (id: Sample['id']) => void
  share: () => void // hands the fixed copy of their own photo to another app
  download: () => void // the same copy, as a file
  compact?: boolean // inside a phone frame
  onPhoto?: (file: File) => void // a photo of the user's own, fixed on the server (api.ts)
  choose?: (camera: boolean) => void // opens the camera or the photo library
  /** Set for the person's own photo, where everything comes from the server. Without it this is a sample:
      a made-up photo with a recorded answer of the server's, or with prepared ones. Nothing is sent, and the
      screens say so. */
  own?: {
    scored: boolean // taken where they may be standing now, so the fixed copy can get a score
    clues: Clue[] // what the server has found and changed so far
    again?: boolean // it is swapping what its last attack still found
    shares: boolean // this device opens its share sheet; others download the copy
    demo?: boolean // the server gives example answers
    accounts?: boolean // false: nobody can log in yet, so there is no account to save the copy to
    why?: string // why the check didn't finish, or why there is no score
    over?: string // why no photo gets a check for now, a stronger level included
    sent?: Sent // what left this device, once there is an answer
  }
  /** Set for a sample that plays what the server answered about it (lib/recording.ts). */
  recorded?: {
    on: string // the day of the recording
    clues: Clue[] // what the server has found and changed so far
    again?: boolean
  }
  /** "Keep original": puts one clue back as it was, or its fix again; without one, every fix */
  keep?: (c?: Clue) => void
  /** what "Save to your account" keeps: the fixed copy only. The screens board saves its sample's picture. */
  saveInput?: () => Promise<Parameters<typeof savePhoto>[0]> | Parameters<typeof savePhoto>[0]
  saved?: boolean // this copy is in their account
  onSaved?: () => void
}

/* ---------- stage: what sits in the photo area ---------- */

/*
  Fits a photo under a height cap at its own ratio: full width when it fits, narrower and centered
  when it is tall, so a 9:19.5 screenshot never pushes the words and actions off the screen. A desktop
  has no cap. It has the box all the same, so a tablet that is turned keeps its divider where it was.
*/
function Fit({ aspect, maxH, count = 1, children }: { aspect: string; maxH?: string; count?: number; children: React.ReactNode }) {
  const gaps = (count - 1) * 12
  return (
    <div className="relative mx-auto w-full" style={maxH ? { maxWidth: `calc(${maxH} * ${ratio(aspect) * count} + ${gaps}px)` } : undefined}>
      {children}
    </div>
  )
}

const ENDINGS: StepId[] = ['result', 'miss', 'unscored', 'unknown']
export const isEnding = (s: StepId) => ENDINGS.includes(s)

/* The server finds, fixes and checks a photo in one go: the person's own, or a sample that plays a recording.
   A sample with prepared answers stops at every step. */
function fromServer(ctx: FlowCtx) {
  const live = ctx.own ?? ctx.recorded
  if (!live) return undefined
  const clues = listed(live.clues)
  return { ...live, clues, swaps: clues.filter((c) => !inView(c)) } // what Normal leaves in is no work to wait for
}

/*
  The photo. The owner picked it edge to edge for the endings (option C "Full bleed", Dec 20), and it now
  takes that place as soon as there is one, so it never moves or changes size from the first look to the
  answer. On a desktop it is the whole left side of the window, as tall as the window under the header,
  with no frame and no radius; it stays put if the words run longer than the window. On a phone it runs
  edge to edge across the screen. A tall window caps it at 62% of the width (a low one at 56%) and centres it. A
  screenshot can't fill a photo's shape, so it sits in the middle of the same space on a quiet ground. So
  does a photo too tall for a phone's window, so the headline under it always shows without scrolling.
*/
export function Stage({ ctx: given, className }: { ctx: FlowCtx; className?: string }) {
  // phone frames pass compact in ctx; the live page sets it through CompactContext
  const compactPage = React.useContext(CompactContext)
  const ctx = { ...given, sample: numbered(given), compact: given.compact || compactPage }
  const { sample, step, compact } = ctx
  const guard = useGuard()
  // there is no photo yet: desktop starts on StartScreen below, phones on the panel
  if (step === 'start') return null
  // on a phone the consent screen is about words, so the photo steps aside
  if (step === 'consent' && compact) return null
  const screenshot = sample.mode === 'screenshot'
  // every ending with a fixed copy compares the two: with a score, without one, and when it wasn't enough
  const compared = step === 'result' || step === 'unscored' || step === 'miss'
  const alike = lookAlike(sample.clues)
  /*
    On a phone the photo leaves room for what has to show with it: the header, the headline with three lines, the
    quiet "Download" and "Save to your account" and the buttons take 328 px (svh: with the browser's bars showing),
    and a drawn phone leaves it the same. A tall tablet has room to spare, so there it stops at two thirds. A sample's
    clues are listed above its buttons, which takes 76 more; for those its photo may lose a strip of ground at the
    foot, so it still fills the width of a tall phone. In a low window (a phone on its side, a page at 200%) a photo
    gets no narrower than its two answers need (200 px, or 256 px of height), nor a drawn screenshot than its label:
    there the page starts at the words (Check.tsx).
  */
  const listed = !fromServer(ctx) && !isEnding(step)
  const least = screenshot ? 276 : Math.min(256, Math.max(120, 200 / ratio(sample.aspect)))
  const room = listed
    ? given.compact ? '416px' : `max(${screenshot ? 344 : 220}px, 100svh - 404px)`
    : given.compact ? '484px' : `max(${least}px, min(68svh, 100svh - 328px))`
  const trim = compact && listed && !screenshot
  // the fixed copy's label steps away while screen security shows the original
  const swappedOut = compared && guard.on && guard.shown
  const big = !compact && !screenshot // the label is a size larger on a photo that fills half a window
  // each answer rides on its own copy: how close the AI got before on the left, and after on the right
  const first = compared && ctx.sample.before ? <Label state={ctx.sample.before} corner="bl" boxed={screenshot} big={big} /> : null
  const answer: ChipState = sample.clues.some(yours) ? 'unchecked' : step === 'unknown' ? 'unknown' : step === 'miss' && !ctx.own ? 'town' : (sample.after ?? 'unscored')
  const label = isEnding(step) ? (
    swappedOut ? null : (
      <Label state={answer} corner={compared && !alike ? 'br' : 'bl'} boxed={screenshot} big={big} />
    )
  ) : step === 'consent' ? null : (
    <Label
      state={step === 'found' ? sample.before! : working(ctx) ? 'fixing' : 'checking'}
      // on a phone a screenshot can be narrower than the label, so there it sits in the middle
      corner={compact && screenshot ? 'b' : 'bl'}
      boxed={screenshot}
      big={big}
    />
  )
  const photo =
    compared && screenshot ? (
      <ScreenshotPair sample={sample} first={first} label={label} className={cn('w-full', compact ? '[--badge:16px]' : 'px-[8%] py-[6%]')} />
    ) : compared ? (
      // the divider starts where the step before left off (the person's original, or a sample's fixed copy)
      // and glides to the middle
      <CompareSlider
        key={(sample.full ?? sample).photo?.fixed}
        sample={{ ...sample, clues: step === 'miss' ? sample.clues.filter((c) => !showing(c)) : sample.clues }}
        over={
          // what still places the photo after the quiet fix is there in both copies, so it is marked on both
          step === 'miss'
            ? sample.clues
                .filter((c) => c.rect && showing(c))
                .sort((a, b) => b.rect!.w - a.rect!.w) // the widest first, so its line runs under the labels of the others
                .map((c) => <ClueOutline key={c.n} rect={{ ...pad(c.rect!), b: 'bl' }} n={c.n} tone="clue" label="Still shows" />)
            : undefined
        }
        initial={compact && step !== 'miss' ? 46 : 50}
        clear
        from={fromServer(ctx) ? 100 : 0}
        alike={alike}
        changed={fixed(sample.clues)}
        handle={CompareHandle}
        className="w-full"
        radius="rounded-none"
        eager
        before={first}
        after={label}
      />
    ) : (
      <div
        className={cn('relative', screenshot && !compact ? 'mx-auto w-[56%]' : 'w-full', trim && 'overflow-hidden')}
        style={trim ? { maxHeight: room } : undefined}
      >
        <PhotoSlot
          aspect={sample.aspect}
          slot={sample.slot}
          photo={sample.photo}
          screen={sample.screen}
          radius={screenshot ? 'rounded-xl' : 'rounded-none'}
          // a phone-size screenshot packs its clues close together, so its badges are a size smaller
          className={compact && screenshot ? '[--badge:16px]' : undefined}
          eager
        >
          <Marks ctx={ctx} />
        </PhotoSlot>
        {/* screen security: the original shows only while this is held (guard.tsx) */}
        <HoldToSee place="center" radius={screenshot ? 'xl' : 'none'} />
        {label}
      </div>
    )
  // on a phone it spans the screen and starts right under the header, whatever spacing the stage was given
  if (compact)
    return (
      <div className={cn(className, 'mx-[calc(-1*var(--gutter,16px))] mt-0 w-auto bg-sunken', screenshot && 'px-4 py-5')}>
        {/* the screenshots' own margins and captions take 68 of it */}
        <Fit
          aspect={sample.aspect}
          maxH={screenshot ? `(${room} - 68px)` : trim ? `(${room} / 0.85)` : room}
          count={compared && screenshot ? 2 : 1}
        >
          {photo}
        </Fit>
      </div>
    )
  return (
    <div
      // in a low window or on a tablet held sideways the words get more of the width, or they push the consent step's button out of it
      className={cn(
        'sticky top-16 flex h-[calc(100dvh-4rem)] items-center self-start bg-sunken [@media(max-height:720px),(max-width:1149px)_and_(max-height:860px)]:max-w-[56vw]',
        className,
      )}
      style={{ width: `min(62vw, calc((100dvh - 4rem) * ${screenshot ? 0.8 : ratio(sample.aspect)}))` }}
    >
      <Fit aspect={sample.aspect}>{photo}</Fit>
    </div>
  )
}

/* An answer's clues keep the numbers they had during the wait. */
const numbered = (ctx: FlowCtx): Sample =>
  isEnding(ctx.step) ? { ...ctx.sample, clues: listed(ctx.sample.clues, fromServer(ctx)?.clues) } : ctx.sample
const byNumber = (clues: Clue[]) => [...clues].sort((a, b) => a.n - b.n)

/* A sample with prepared answers has a step for fixing; for the others it is a part of the wait. */
const working = (ctx: FlowCtx) => {
  const live = fromServer(ctx)
  return ctx.step === 'fixing' || (ctx.step === 'scan' && !!live && ((ctx.progress === 1 && live.swaps.length > 0) || !!live.again))
}

/* The label in the photo's corner. An edge-to-edge photo has no radius to follow; a screenshot has. */
function Label({ state, corner, boxed, big }: { state: ChipState; corner: 'bl' | 'br' | 'b'; boxed: boolean; big: boolean }) {
  return (
    <VerdictChip
      state={state}
      size={big ? 'hero' : 'app'}
      corner={corner}
      radius={boxed ? 'xl' : 'none'}
      className={cn(
        'pointer-events-none absolute bottom-0',
        corner === 'br' ? 'right-0' : corner === 'bl' ? 'left-0' : 'left-1/2 -translate-x-1/2',
      )}
    />
  )
}

/* What is drawn on the photo in each step: the sweep, the clues and their numbers, and what has changed. */
function Marks({ ctx }: { ctx: FlowCtx }) {
  const { sample, step, progress, hovered } = ctx
  const live = fromServer(ctx)
  const clues = besideClues(sample.clues.filter((c) => c.rect), ratio(sample.aspect))
  if (step === 'scan')
    return (
      <>
        {working(ctx) ? null : <ScanSweep />}
        {(live ? besideClues(live.clues, ratio(sample.aspect)) : clues.slice(0, progress)).map((c) => (
          <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone={c.changed ? 'change' : 'scan'} animate highlight={hovered === c.n} />
        ))}
      </>
    )
  if (step === 'found')
    return clues.map((c) => <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone="clue" highlight={hovered === c.n} />)
  if (step === 'fixing') {
    const now = progress > 0
    return (
      <>
        {now ? clues.filter((c) => !kept(c)).map((c, i) => <Swap key={c.n} sample={sample} rect={c.rect!} delay={i * 140} />) : null}
        {clues.map((c) => (
          <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone={now && !kept(c) ? 'change' : 'clue'} highlight={hovered === c.n} />
        ))}
      </>
    )
  }
  return null
}

/* One clue changing in place: the fixed copy, wiped in from the left inside the clue's own box. */
function Swap({ sample, rect, delay }: { sample: Sample; rect: Rect; delay: number }) {
  const { x, y, w, h } = bounds(rect, ratio(sample.aspect))
  return (
    <span
      className="absolute inset-0 block"
      style={
        {
          '--in': `inset(${y}% ${100 - x}% ${100 - y - h}% ${x}%)`,
          '--out': `inset(${y}% ${100 - x - w}% ${100 - y - h}% ${x}%)`,
          animation: `swap-in 560ms var(--ease) ${delay}ms both`,
        } as React.CSSProperties
      }
    >
      <PhotoSlot aspect={sample.aspect} slot="" photo={sample.photo} screen={sample.screen} tone="fixed" radius="rounded-none" eager />
    </span>
  )
}

/* The upright box around a clue's box, which may be turned, with a little room, in percent of the photo. */
function bounds({ x, y, w, h, r = 0 }: Rect, aspect: number, room = 1) {
  const a = (r * Math.PI) / 180
  const [bw, bh] = [w * aspect, h] // in units of the photo's height
  const W = (Math.abs(bw * Math.cos(a)) + Math.abs(bh * Math.sin(a))) / aspect + 2 * room
  const H = Math.abs(bw * Math.sin(a)) + Math.abs(bh * Math.cos(a)) + 2 * room
  const left = Math.max(0, x + w / 2 - W / 2)
  const top = Math.max(0, y + h / 2 - H / 2)
  return { x: left, y: top, w: Math.min(100 - left, W), h: Math.min(100 - top, H) }
}

// A little room around the clue, as far as the photo goes.
function pad(r: Rect, p = 2): Rect {
  const x = Math.max(0, r.x - p)
  const y = Math.max(0, r.y - p)
  return { ...r, x, y, w: Math.min(100, r.x + r.w + p) - x, h: Math.min(100, r.y + r.h + p) - y }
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

const START_LEAD = 'We find what gives your place away and swap it for a stand-in'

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
        <PhotoDrop className="py-16 [@media(max-height:860px)]:py-8 [@media(max-height:720px)]:!py-4" onPhoto={(f) => (ctx.onPhoto ? ctx.onPhoto(f) : ctx.go('consent'))} />
      </div>
      <p className="mt-12 text-body text-ink-3 [@media(max-height:860px)]:mt-10 [@media(max-height:720px)]:!mt-8">Or try a sample</p>
      {/* as wide as the card above it, so the column keeps its two edges down the page */}
      <SampleList ctx={ctx} className="mt-5 max-w-[760px] [@media(max-height:720px)]:mt-3" />
    </div>
  )
}

/*
  The start's band, the owner's grain pick (Dec 20): navy to a clean blue at 160 degrees with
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
      band.style.top = `${-Math.ceil(anchor.getBoundingClientRect().top + window.scrollY)}px`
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
      className="grain pointer-events-none absolute bottom-[calc(-24px-5.255vw)] left-[calc(50%-50vw)] -z-10 w-screen [--grain:0.16]"
      style={{ backgroundImage: 'var(--start-gradient)', clipPath: 'polygon(0 0, 100% 0, 100% calc(100% - 10.51vw), 0 100%)' }}
    />
  )
}

/* Where a wide window onto each photo sits, as object-position: over the sign and the house number, and over the
   printed pass. */
const VIEW: Partial<Record<Sample['id'], number>> = { porch: 27, pass: 74 }

/*
  The samples: what a photo shows, what gives it away, and whether our server really fixed it or its answers were
  prepared. On a desktop each is a picture, and the three are as wide as the drop card. On a phone each is a row like
  the clue list's: a close-up, two lines of words and a hairline.
*/
function SampleList({ ctx, rows, className }: { ctx: FlowCtx; rows?: boolean; className?: string }) {
  /* The pictures are hidden from screen readers (the ride sample draws a whole screenshot, whose words made
     the button's name differ from what it shows), so each button is named by its visible words. */
  const picture = (s: Sample) =>
    s.photo ? (
      <img
        src={s.photo.original}
        alt=""
        draggable={false}
        decoding="async"
        loading="lazy"
        className="absolute inset-0 size-full object-cover"
        style={{ objectPosition: `50% ${VIEW[s.id]}%` }}
      />
    ) : s.screen === 'ride' ? (
      // the car, its route and the street's name, which is too small to read in a row
      <span className="absolute left-[-4.7%] top-0 block w-[130%] text-left" style={{ aspectRatio: s.aspect, translate: rows ? '0 -13.5%' : '0 -14.9%' }}>
        <ScreenShot version="original" />
      </span>
    ) : null
  const from = (s: Sample) => (s.recording ? 'Recorded run' : 'Prepared answers')
  const words = (s: Sample) => (
    <>
      <span className={cn('flex flex-wrap items-baseline gap-x-2', rows ? 'justify-between' : 'justify-center')}>
        <span className="text-body font-medium text-ink-1">
          <span className="sr-only">Try the </span>
          {s.name}
          <span className="sr-only"> sample</span>
        </span>
        <span className={rows ? 'text-small text-ink-2' : 'sr-only'}>{from(s)}</span>
      </span>
      <span className="block text-small text-ink-3">{s.hint}</span>
    </>
  )
  if (rows)
    return (
      <ul className={cn('flex flex-col', className)}>
        {SAMPLES.map((s) => (
          <li key={s.id} className="border-t border-hairline">
            <button
              onClick={() => ctx.pick(s.id)}
              className="-mx-2 flex w-[calc(100%+16px)] items-center gap-4 rounded-lg px-2 py-2.5 text-left max-[379px]:gap-3 transition-colors duration-[var(--dur-press)] hover:bg-raised active:bg-raised"
            >
              <span aria-hidden data-slot={s.slot} className="relative block aspect-[7/4] w-[84px] shrink-0 overflow-hidden rounded-md bg-slot max-[379px]:w-[70px]">
                {picture(s)}
                {s.screen ? <span className="absolute inset-0 rounded-md shadow-[inset_0_0_0_1px_var(--hairline-strong)]" /> : null}
              </span>
              <span className="min-w-0 flex-1">{words(s)}</span>
            </button>
          </li>
        ))}
      </ul>
    )
  return (
    <ul className={cn('grid w-full grid-cols-3 gap-4', className)}>
      {SAMPLES.map((s) => (
        <li key={s.id}>
          <button
            onClick={() => ctx.pick(s.id)}
            className="group flex w-full flex-col items-center gap-3 rounded-lg text-center outline-none"
          >
            <span
              aria-hidden
              data-slot={s.slot}
              className={cn(
                'relative block aspect-[4/3] w-full overflow-hidden rounded-xl bg-slot transition-shadow duration-[var(--dur-menu)] ease-[var(--ease)] [@media(max-height:720px)]:aspect-[5/3]',
                'group-hover:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--focus)] group-focus-visible:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--focus)]',
              )}
            >
              {picture(s)}
              {s.screen ? <span className="absolute inset-0 rounded-xl shadow-[inset_0_0_0_1px_var(--hairline-strong)]" /> : null}
              {/* flush in the corner, like the answer on a photo */}
              <span className="absolute bottom-0 left-0 rounded-bl-xl rounded-tr-[10px] bg-surface px-2.5 py-1 text-small font-medium text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)]">
                {from(s)}
              </span>
            </span>
            {/* on one line, unless the text is larger than usual */}
            <span className="-mx-1 text-balance">{words(s)}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

function ScreenshotPair({ sample, first, label, className }: { sample: Sample; first?: React.ReactNode; label?: React.ReactNode; className?: string }) {
  return (
    <div className={cn('grid grid-cols-2 gap-3', className)}>
      {(['original', 'fixed'] as const).map((side) => (
        <figure key={side} className="flex flex-col gap-2">
          <div className="relative">
            <PhotoSlot aspect={sample.aspect} slot={`${side === 'original' ? 'Original' : 'Fixed'}. ${sample.slot}`} photo={sample.photo} screen={sample.screen} tone={side}>
              {side === 'original'
                ? [...besideClues(sample.clues, ratio(sample.aspect)).map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" /> : null)), <React.Fragment key="first">{first}</React.Fragment>]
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

// A sample is quicker: a recording has two or three seconds for a step (recording.ts, PAUSE), and prepared answers
// have under one (Check.tsx, TICK).
const RECORDED = [1.2, 2, 1.2]
const PREPARED = Array(4).fill(0.3)

type Place = (label: React.ReactNode, onClick: () => void) => React.ReactNode // which of a step's two buttons it is

// on a button that sends their photo: a tap that was meant for the step before may come down on it before it can be read
const HEARS_LATE = 'animate-[hear-late_1ms_700ms_backwards]'

export function Panel({ ctx }: { ctx: FlowCtx }) {
  const { step, own, recorded } = ctx
  const session = useSession()
  // up here, since the receipt has another place in each layout: whoever zooms in to read it keeps it open
  const [reading, setReading] = React.useState(false)
  const sample = numbered(ctx)
  // phone frames pass compact in ctx; the live page on a phone sets it through CompactContext
  const compact = React.useContext(CompactContext) || !!ctx.compact
  const word = sample.mode === 'screenshot' ? 'screenshot' : 'photo'
  // The buttons at a step's end: the main one, and at most one beside it. On a phone they share a row, the
  // main one on the right, so the bar stays short and the words above it stay in view (a narrow screen or
  // big text puts the main one on top instead). A desktop stacks them, unless the window is short. There the
  // main one grows into the row (grow, not flex-1: alone in a column, flex-1 squeezed it to its text). Their keys keep
  // the focus on the one that has it when they change sides.
  const main = (label: React.ReactNode, onClick: () => void, className?: string) => (
    <Button key="main" size="tall" className={cn(compact ? 'grow-[99] px-4 max-[374px]:px-3' : 'w-full [@media(max-height:720px)]:w-auto [@media(max-height:720px)]:grow-[99]', className)} onClick={onClick}>
      {label}
    </Button>
  )
  const other = (label: React.ReactNode, onClick: () => void, variant: 'ghost' | 'secondary' = 'ghost', className?: string) => (
    <Button key="other" size="tall" variant={variant} className={cn(compact ? 'grow px-3' : 'w-full [@media(max-height:720px)]:w-auto [@media(max-height:720px)]:grow [@media(max-height:720px)]:px-3', className)} onClick={onClick}>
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
      <div className="flex flex-col gap-2 [@media(max-height:720px)]:flex-row-reverse [@media(max-height:720px)]:flex-wrap">
        {first}
        {second}
      </div>
    )
  const elsewhere = compact ? 'Another photo' : 'Choose another photo'
  const another = (as: Place = other) => as(elsewhere, () => ctx.go('start'))
  const home = (as: Place = main) => as('Back to the start', () => ctx.go('start')) // where the samples are, which need no check
  // Every ending with a fixed copy of their own photo has a button for it: a phone hands it on through its share sheet, a
  // computer downloads it.
  const take = own?.shares ? ctx.share : ctx.download
  const taking = (what: string) => (
    <>
      {/* on a phone that can't share, the longer word needs the icon's room, or the bar grows a second row */}
      {own?.shares ? <Share /> : compact ? null : <Download />}
      <span>{`${own?.shares ? 'Share' : 'Download'} ${what}`}</span>
    </>
  )
  // What else to do with it is quiet, by the list's heads: keep it in the account, and on a phone have the file too,
  // because a share sheet often has nothing that saves one.
  const clued = sample.clues.length > 0
  // an account keeps the copy we checked, not one with clues that were put back
  const chosen = isEnding(step) && sample.clues.some(yours)
  const accounts = !chosen && (!!session || own?.accounts !== false)
  const keep =
    own && (own.shares || accounts) ? (
      <div data-keep className={cn('flex flex-wrap items-center gap-x-4', clued ? 'justify-end' : '-my-2')}>
        {own.shares ? (
          <Button variant="ghost" className={cn('-ml-2 px-2 text-small', !accounts && '-mr-2')} onClick={ctx.download}>
            <Download strokeWidth={1.5} />
            Download
          </Button>
        ) : null}
        {accounts ? (
          <SaveToAccount
            className={clued ? 'my-0 -mr-2' : 'my-0 grow'}
            input={
              ctx.saveInput ??
              (() => ({ kind: sample.mode, aspect: sample.aspect, after: sample.after, sample: sample.id === 'upload' ? undefined : sample.id }))
            }
            already={ctx.saved}
            onSaved={ctx.onSaved}
          />
        ) : null}
      </div>
    ) : null
  if (chosen)
    return (
      <PanelShell
        title={yoursTitle(sample.clues)}
        lead={yoursLead(sample.clues)}
        actions={row(own ? main(taking('this copy'), take) : main('Fix your own photo', () => ctx.go('start')), other('Use all fixes', () => ctx.keep?.()))}
        foot={own?.sent ? <Receipt sent={own.sent} open={reading} onOpenChange={setReading} /> : null}
        steady
      >
        <Clues final sample={sample} clues={byNumber(sample.clues)} action={keep} onKeep={ctx.keep} />
      </PanelShell>
    )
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
              <Button size="tall" variant="secondary" className="mt-1 w-full" onClick={() => (ctx.choose ? ctx.choose(false) : ctx.go('consent'))}>
                Choose from your photos
              </Button>
              <p className="-mb-2 mt-1 text-center text-small text-ink-3">Your photo stays on this device until you agree</p>
            </>
          }
        >
          <div>
            <p className="mb-2 text-small text-ink-3">Try a sample</p>
            <SampleList ctx={ctx} rows />
          </div>
        </PanelShell>
      )
    // only the person's own photo gets here
    case 'consent': {
      /* Names only, like a model's effort picker. Max warns before it runs, as the plan asks. A sample has no
         picker: it has one fixed picture, which no level would change. */
      const level = (
        <div className="relative flex flex-col gap-2">
          {/* on a phone the two share a line, and the control starts where the main button under it does */}
          <div className={cn('flex gap-2', compact ? 'items-center max-[349px]:flex-col max-[349px]:items-stretch' : 'flex-col')}>
            <p className={cn('shrink-0 text-small text-ink-3', compact && 'w-[89px]')}>Privacy level</p>
            <PrivacyLevel value={ctx.level} onChange={ctx.setLevel} className={compact ? 'min-w-0 flex-1' : undefined} />
          </div>
          {/* nothing under the hand moves when it comes: a phone's bar grows at its top, and on a desktop it goes beside
              the label, up into the gap where the column is too narrow for one line */}
          {ctx.level === 'max' ? (
            <p className={cn('text-small text-ink-2', compact ? 'order-first text-center' : 'absolute bottom-[calc(100%-20px)] right-0 max-w-[calc(100%-96px)] text-balance text-right')}>
              {MAX}
            </p>
          ) : null}
        </div>
      )
      return (
        <PanelShell
          title="Your photo will be sent to our server"
          steady
          pinned={false} // every line above the button is there to be read first
          actions={
            <>
              {/* why the last try came to nothing: somebody who presses again would run into the same limit */}
              {own?.why ? (
                <p role="alert" className={cn('text-small text-danger-ink', compact ? 'mb-3 text-balance text-center' : '-mt-4 mb-2')}>
                  {own.why}
                </p>
              ) : null}
              {/* on a phone it sits in the bar, so it shows however short the window is */}
              {compact ? <div className="mb-2">{level}</div> : null}
              {row(
                main('Agree and fix', () => ctx.go('scan'), HEARS_LATE),
                other('Not now', () => ctx.go('start')),
              )}
              {/* agreeing covers this too: the server only takes a photo from an adult (age_18_plus in api.ts) */}
              <p className={cn('text-center text-small text-ink-3', compact && '-mb-2')}>For ages 18 and over</p>
            </>
          }
        >
          {/* a little closer together in a low window, so all four lines fit above the buttons */}
          <ul className="flex flex-col gap-4 [@media(max-height:700px)]:gap-3">
            <Fact icon={Server}>
              {sample.clues.some((c) => c.group === 'Hidden data')
                ? 'Our server gets a copy of the picture. The location saved in the file stays on this device.'
                : 'Our server gets a copy of the picture, without the details saved in the file.'}
            </Fact>
            <Fact icon={Brush}>
              AI services see the photo and edit what gives you away. They may keep it for up to {AI_DAYS} days to look for abuse. We may
              look up visible names with map services.
            </Fact>
            <Fact icon={Locate}>
              {own?.scored === false
                ? 'We only score a photo taken where you are now. This one has no location saved in it, so we fix it without a score.'
                : 'We send your current location, rounded. The AI gets the streets and towns around it, to test whether the clues point near you.'}
            </Fact>
            <Fact icon={Trash2}>
              {own?.scored === false
                ? 'We discard the copy after the check and keep only counts.'
                : 'We discard the copy after the check. We keep counts and use a photo fingerprint to limit repeats for seven days.'}
            </Fact>
          </ul>
          {compact ? null : level}
        </PanelShell>
      )
    }
    case 'scan': {
      const live = fromServer(ctx)
      return live ? (
        <PanelShell
          title={own ? 'Fixing your photo' : `Fixing a sample ${word}`}
          lead={
            recorded
              ? `A recording of our server fixing this made-up ${word} on ${recorded.on}. Your own takes about a minute.`
              : 'Takes about a minute'
          }
          steady
        >
          <StepBar
            steps={liveSteps(live.swaps.length > 0, live.again)}
            usual={recorded ? RECORDED : LIVE_USUAL}
            active={ctx.progress}
            // of the clues it will swap, how many it has so far
            part={ctx.progress === 1 ? live.swaps.filter((c) => c.changed).length / Math.max(1, live.swaps.length) : 0}
          />
          <Clues
            sample={sample}
            clues={live.clues}
            // also where the first look broke and the check found something: it is named once it is swapped
            waiting={!ctx.progress || (!!live.again && !live.clues.length)}
            onHover={ctx.setHovered}
          />
        </PanelShell>
      ) : (
        <PanelShell title={`Checking a sample ${word}`} lead={`The ${word} is made up and its answers are prepared, so nothing is sent`} steady>
          <StepBar steps={SCAN_STEPS} active={ctx.progress} usual={PREPARED} />
          <Clues sample={sample} clues={sample.clues.slice(0, ctx.progress)} waiting />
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
              ? `Prepared answers: ${n} clues could give it away` // short on phones so every clue fits above the actions
              : `Prepared answers: ${n} clues could give it away. We can swap each one for a stand-in.`
          }
          actions={row(main('Fix it', () => ctx.go('fixing')), another())}
          steady
        >
          <Clues sample={sample} clues={sample.clues} onHover={ctx.setHovered} />
        </PanelShell>
      )
    }
    case 'fixing':
      return (
        <PanelShell title={`Fixing the ${word}`} lead="Only the clues change" steady>
          <StepBar steps={FIX_STEPS} active={ctx.progress} usual={PREPARED} />
          <Clues
            sample={sample}
            // the data in the file goes first, then the clues in the photo
            clues={sample.clues.map((c) => ({ ...c, changed: !kept(c) && (!c.rect || ctx.progress > 0) }))}
            wipes
          />
        </PanelShell>
      )
    case 'result':
    case 'unscored': {
      // The labels on the photo say how it went, before and after, and the close-ups show what changed. What is
      // left for words: what a pass means and what stayed, and where a sample's answer comes from.
      const nothing = !sample.clues.length
      // Normal left the hills or the house in, or nothing could be swapped. That can still give the place away.
      const view = own && viewLeft(sample.clues)
      const left = own && leftIn(sample.clues)
      const quiet = step === 'unscored' && !nothing && !left // no score is no headline
      const lead = own
        ? step === 'result'
          ? passLead(sample.clues)
          : view && viewLead(own.over)
        : recorded
          ? `Recorded on ${recorded.on} with a made-up ${word}. ${passLead(sample.clues, false)}`
          : `${sample.mode === 'screenshot' ? 'Everything now points to one decoy town. ' : ''}These answers were prepared ahead of time.`
      const next = SAMPLES[(SAMPLES.findIndex((s) => s.id === sample.id) + 1) % SAMPLES.length]
      return (
        <PanelShell
          title={
            step === 'result'
              ? own || recorded
                ? 'The AI couldn’t place it'
                : 'Swapped for stand-ins' // no AI looked for it: the answers were prepared
              : left
                ? `${left} can still give the place away`
                : nothing
                  ? 'We found nothing to swap'
                  : 'Your fixed photo'
          }
          quiet={quiet}
          lead={lead || undefined}
          actions={
            own
              ? row(
                  main(taking(fixed(sample.clues) ? `fixed ${word}` : 'this copy'), take),
                  // with nothing else in the way, the next step is the level that changes the view
                  own.over ? home(other) : view && step === 'unscored' ? other(`Try ${LEVEL_NAME.strong}`, () => ctx.go('scan', 'strong'), 'ghost', HEARS_LATE) : another(),
                )
              : // a made-up photo is nothing to share or save, so a sample leads on to their own
                row(
                  main('Fix your own photo', () => ctx.go('start')),
                  other(compact ? 'Another sample' : 'Try another sample', () => ctx.pick(next.id)),
                )
          }
          foot={
            own ? (
              <>
                {view && step === 'unscored' && !own.over ? <Small onClick={() => ctx.go('start')}>{elsewhere}</Small> : null}
                {own.sent ? <Receipt sent={own.sent} unscored={step === 'unscored' ? own.why : undefined} open={reading} onOpenChange={setReading} /> : null}
              </>
            ) : null
          }
          steady={!quiet} // the pictures and the buttons alone sit in the middle, beside the photo
        >
          {clued ? <Clues final sample={sample} clues={byNumber(sample.clues)} action={keep} onKeep={ctx.keep} taken={quiet ? 350 : own ? 430 : undefined} /> : keep}
        </PanelShell>
      )
    }
    case 'miss': {
      // The next level up changes more of the photo, so it gets a try before we give up on it.
      const next = own && LEVELS[LEVELS.indexOf(ctx.level) + 1]
      const band = own ? sample.after : 'town'
      // the copy is still better than posting the original, and the words above say what it gives away
      const anyway = own && other(taking(compact ? 'anyway' : 'this copy anyway'), take, 'secondary')
      return (
        <PanelShell
          title={missTitle(sample.clues, band, next)}
          lead={missLead(sample.clues, band, next, own?.over)}
          actions={row(own?.over ? home() : next ? main(`Try ${LEVEL_NAME[next]}`, () => ctx.go('scan', next), HEARS_LATE) : another(main), anyway)}
          foot={
            own ? (
              <>
                {/* where a stronger level comes first, another photo goes into the small print */}
                {next && !own.over ? <Small onClick={() => ctx.go('start')}>{elsewhere}</Small> : null}
                {own.sent ? <Receipt sent={own.sent} open={reading} onOpenChange={setReading} /> : null}
              </>
            ) : null
          }
          steady
        >
          {clued ? (
            <Clues
              final
              sample={sample}
              // what still shows comes first
              clues={[...byNumber(sample.clues.filter(showing)), ...byNumber(sample.clues.filter((c) => !showing(c)))]}
              action={keep}
              onKeep={ctx.keep}
            />
          ) : (
            keep
          )}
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
                ? `${own.why} A check that didn’t finish isn’t a pass.`
                : 'The check didn’t finish, so this photo hasn’t passed. Nothing was saved.'
          }
          actions={
            own?.demo
              ? main('Choose another photo', () => ctx.go('start'))
              : own?.over
                ? home()
                : row(main('Try again', () => ctx.go('scan'), HEARS_LATE), another())
          }
          steady
        />
      )
  }
}

export function PanelShell({
  title,
  quiet = false,
  lead,
  band = false,
  children,
  actions,
  pinned = true,
  steady = false,
  foot,
}: {
  title: string
  quiet?: boolean // the title is for screen readers only: what the panel shows needs no headline
  lead?: string
  band?: boolean // the phone start: the heading sits at the foot of the grain band
  children?: React.ReactNode
  actions?: React.ReactNode
  pinned?: boolean // desktop: the actions stay in a window that is too short for the rest
  steady?: boolean // desktop: the title stays at one height through the steps, whatever comes under it
  foot?: React.ReactNode // small print: after the actions on desktop, before their bar on a phone
}) {
  const compact = React.useContext(CompactContext)
  const onPage = React.useContext(PageHeadingContext)
  const Heading = onPage ? 'h1' : 'h2'
  const onBand = band && compact
  return (
    // on phones the panel fills the screen so the actions sit at the bottom; on desktop the column centres
    // it against the photo, and a steady one is as tall as the window, up to a height an answer needs
    <div className={cn('@container flex flex-col', compact && 'flex-1', steady && !compact && 'lg:min-h-[min(880px,calc(100dvh-112px))]')}>
      <div
        className={cn(
          quiet ? 'sr-only' : 'flex flex-col gap-2',
          // The phone start, like the desktop one, puts its heading on the grain band (the audit found
          // the old start mostly empty). The band takes the room the samples and buttons leave, so
          // nothing floats in a gap, and its edge rises 6 degrees across the screen like the landing's.
          onBand && 'scheme-night relative isolate flex-1 justify-end pb-[73px]',
        )}
      >
        {onBand ? (
          <div
            aria-hidden
            className="grain pointer-events-none absolute bottom-0 left-[calc(-1*var(--gutter,16px))] right-[calc(-1*var(--gutter,16px))] top-[-240px] -z-10 [--grain:0.16]"
            style={{ backgroundImage: 'var(--start-gradient)', clipPath: 'polygon(0 0, 100% 0, 100% calc(100% - 41px), 0 100%)' }}
          />
        ) : null}
        <Heading
          key={title} // a new one, so that the focus moves to it and it is read out
          className={cn(
            // scrolled to, it stops clear of the header, or with a line of its reason over a phone's buttons
            'scroll-mb-30 scroll-mt-20 max-[319px]:scroll-mb-40 text-[24px] font-semibold leading-[30px] tracking-[-0.01em] text-ink-1',
            !compact && 'lg:text-section lg:leading-[44px] lg:tracking-[-0.02em]',
            // on one line, where its buttons have to fit into a low window with everything above them, an iPad mini's too
            !compact && !pinned && '[@media(max-height:640px),(max-width:1199px)_and_(max-height:690px)]:text-[24px] [@media(max-height:640px),(max-width:1199px)_and_(max-height:690px)]:leading-[30px] [@media(max-height:640px),(max-width:1199px)_and_(max-height:690px)]:tracking-[-0.01em]',
            // on the band the heading has room to be the screen's headline, like the desktop start's
            onBand && 'text-[34px] leading-[40px] tracking-[-0.02em]',
          )}
        >
          {title}
        </Heading>
        {/* on the band the lead is as light as the heading: the band is brightest at its foot, where
            the softer ink falls to 4.4:1 */}
        {lead ? <p className={onBand ? 'text-lead text-ink-1' : 'text-body text-ink-2'}>{lead}</p> : null}
      </div>
      {children || (compact && foot) ? (
        <div
          className={cn('flex flex-col gap-6', compact && foot && 'grow', !quiet && 'mt-6', !quiet && !compact && 'lg:mt-8 [@media(max-height:720px)]:mt-5', onBand && 'pb-3')}
        >
          {children}
          {compact && foot ? (
            // right above the bar on a page shorter than the screen too: that is where messages stay clear of it
            <div ref={onPage ? barRef : undefined} className="-mx-4 mt-auto flex flex-wrap justify-center pb-1">
              {foot}
            </div>
          ) : null}
        </div>
      ) : null}
      {actions ? (
        <div
          ref={compact && onPage ? barRef : undefined}
          className={cn(
            'flex flex-col gap-2',
            // on phones the actions sit in a bar at the bottom, unless it would take most of a page at 400%; on desktop
            // they follow the content, and in a short window the content fades out under them
            compact
              ? 'sticky bottom-0 z-10 [@media(max-height:320px)_and_(max-width:520px)]:static mx-[calc(-1*var(--gutter,16px))] mt-auto gap-1 bg-page px-[var(--gutter,16px)] pb-7 pt-3 shadow-[0_-1px_0_var(--hairline)]'
              : 'pt-8 [@media(max-height:720px)]:pt-6',
            !compact &&
              onPage &&
              pinned &&
              // a little wider than the column, so the numbers on the close-ups go under it too
              'sticky bottom-0 z-10 -mx-2 -mb-6 bg-[linear-gradient(to_top,var(--page)_calc(100%-16px),transparent)] px-2 pb-6',
          )}
        >
          {actions}
        </div>
      ) : null}
      {/* clear of the actions, and over their own ground, which reaches 24 px further down, or it would cut the focus ring */}
      {foot && !compact ? <div className="relative z-10 -mx-4 flex flex-wrap justify-center pt-6">{foot}</div> : null}
    </div>
  )
}

function Fact({ icon: Icon, children }: { icon: React.ComponentType<{ className?: string; strokeWidth?: number }>; children: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <Icon className="mt-0.5 size-[18px] shrink-0 text-ink-3" strokeWidth={1.5} />
      <span className="text-pretty text-body text-ink-2">{children}</span>
    </li>
  )
}
