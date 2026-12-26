import * as React from 'react'
import { flushSync } from 'react-dom'
import { cn } from '@/lib/utils'
import { besideClues, ratio } from '@/lib/badges'
import { rest, type Span } from '@/lib/rest'
import type { Rect, Sample } from '@/lib/samples'
import type { CompareHandle } from './compare-handle'
import { PhotoSlot, ClueOutline } from './photo-slot'
import { HoldToSee, useGuard } from './guard'

// An outline as large as a house frames the photo instead of pointing at something in it.
const wide = (r: Rect) => r.w * r.h > 3000

const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches

const HANDLE = 20 // px, half of what the divider is dragged by

/* Where the divider rests on a photo as it is drawn. Its labels and numbers have one size however small it is, so on
   a phone they can be in the way. */
function restOn(photo: HTMLElement, at: number) {
  const frame = photo.getBoundingClientRect()
  const middle = frame.top + frame.height / 2
  const boxes = (parts: string) => Array.from(photo.querySelectorAll(parts), (e) => e.getBoundingClientRect())
  const spans = (of: DOMRect[], room: number) => of.map((r): Span => [r.left - frame.left - room, r.right - frame.left + room])
  const label = (corner: string) => boxes(`[data-corner=${corner}]`)[0]?.width ?? 0
  const whole = boxes('[data-whole]')
  return rest(
    at,
    frame.width,
    [label('bl'), label('br')],
    spans(whole, 3), // what the line would cut
    spans(whole.filter((r) => r.top < middle + HANDLE && r.bottom > middle - HANDLE), HANDLE + 2), // and its handle cover
    spans(boxes('[data-over] > *'), HANDLE + 2),
  )
}

/*
  Before and after on one photo. The fixed photo should look the same as the original; `showChanges` can
  outline what was edited. The endings pair each clue's crops instead, so nothing passes it today.
  `before` and `after` ride on their own photo (a verdict label in its corner, say), so the divider
  covers and uncovers them with the picture.
*/
export function CompareSlider({
  sample,
  showChanges = false,
  initial = 50,
  clear = false,
  from,
  wait = false,
  onTake,
  alike = false,
  changed = true,
  handle: Handle,
  view,
  className,
  radius = 'rounded-xl',
  originalMarks = true,
  numbered = true,
  eager = false,
  before,
  after,
  over,
}: {
  sample: Pick<Sample,'aspect'|'slot'|'photo'|'screen'|'clues'>
  showChanges?: boolean
  initial?: number
  /** it rests beside `initial` where that would cut a label or a number (lib/rest.ts) */
  clear?: boolean
  /** where the divider starts: it glides to `initial` once */
  from: number
  /** the glide holds back while this is true, and the divider stays out of sight */
  wait?: boolean
  /** somebody has taken hold of the divider */
  onTake?: () => void
  /** the two copies look the same: only the fixed one is there, with its answer and nothing to drag */
  alike?: boolean
  /** false: nothing was swapped or removed, so the copy isn't called fixed */
  changed?: boolean
  /** what the divider is dragged by; the landing page has it only once it is close */
  handle?: typeof CompareHandle
  /** a crop of the photo, the same in both copies (photo-slot.tsx) */
  view?: React.ComponentProps<typeof PhotoSlot>['view']
  className?: string
  radius?: string
  originalMarks?: boolean
  numbered?: boolean
  eager?: boolean
  before?: React.ReactNode
  after?: React.ReactNode
  /** drawn over both copies, whichever side of the divider it falls on */
  over?: React.ReactNode
}) {
  const [pos, setPos] = React.useState(() => (reduced() ? initial : from))
  const touched = React.useRef(false)
  const glided = React.useRef(false)
  const rootRef = React.useRef<HTMLDivElement>(null)
  const [place, setPlace] = React.useState<ReturnType<typeof rest>>()
  const to = place?.at ?? initial
  // measured before the first paint, and again when the photo changes size, as when a phone is turned
  React.useLayoutEffect(() => {
    const el = rootRef.current
    if (!clear || !el) return
    const settle = () => setPlace(restOn(el, initial))
    settle()
    const ro = new ResizeObserver(settle)
    ro.observe(el)
    return () => ro.disconnect()
  }, [clear, initial])
  // at rest, and moved by nobody yet, it goes along when its place does
  React.useLayoutEffect(() => {
    if (!touched.current && (glided.current || reduced())) setPos(to)
  }, [to])
  // once, shortly after it comes into view: the divider glides to its place, so it reads as something to
  // drag. Taking hold of the slider stops it; a finger that scrolls past doesn't. On a screen of the app it is
  // in view at once; on the landing page it waits until it is scrolled to, and for `wait`.
  React.useEffect(() => {
    const el = rootRef.current
    if (!el || wait || glided.current || reduced()) return
    let raf = 0
    let start = 0
    const tick = (now: number) => {
      if (touched.current) return
      const t = Math.min(1, Math.max(0, (now - start) / 1100))
      setPos(from + (to - from) * (1 - (1 - t) ** 4))
      if (t < 1) raf = requestAnimationFrame(tick)
      else {
        setPos(to)
        glided.current = true // once is enough, also when the window changes size later
      }
    }
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return
        io.disconnect()
        start = performance.now() + 500
        raf = requestAnimationFrame(tick)
      },
      { threshold: 0.6 },
    )
    io.observe(el)
    return () => {
      io.disconnect()
      cancelAnimationFrame(raf)
    }
  }, [to, from, wait])
  const edited = sample.clues.filter((c) => c.rect && !c.fix.startsWith('Kept'))
  const guard = useGuard()
  // With screen security on there is no divider to drag: the fixed copy fills the frame and the
  // original replaces it whole while the corner button is held (guard.tsx).
  const held = guard.on && guard.shown
  if (guard.on || alike)
    return (
      <div ref={rootRef} className={cn('relative select-none', className)}>
        <PhotoSlot
          aspect={sample.aspect}
          slot={`${held ? 'Original. ' : changed ? 'Fixed. ' : ''}${sample.slot}`}
          photo={sample.photo}
          screen={sample.screen}
          tone={held ? 'original' : 'fixed'}
          view={view}
          radius={radius}
          eager={eager}
        >
          {!held && showChanges
            ? edited.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={numbered ? c.n : undefined} tone="change" /> : null))
            : null}
          {over}
          {/* a place for each, or the label that comes starts in the colour of the one that goes */}
          {held ? before : null}
          {held ? null : after}
        </PhotoSlot>
        <HoldToSee radius={radius === 'rounded-none' ? 'none' : 'xl'} />
      </div>
    )
  return (
    <div ref={rootRef} className={cn('relative select-none', className)}>
      {/* original, full; its clues were shown on the find step, so here it stays clean */}
      <PhotoSlot aspect={sample.aspect} slot={`Original. ${sample.slot}`} photo={sample.photo} screen={sample.screen} view={view} radius={radius} eager={eager}>
        {originalMarks
          ? besideClues(sample.clues, ratio(sample.aspect)).map((c) => (c.rect && !wide(c.rect) ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" /> : null))
          : null}
        {/* where only one label fits, this one shows once the divider leaves it room */}
        {clear ? <span className={cn('transition-opacity', place && pos < place.hides && 'opacity-0')}>{before}</span> : before}
      </PhotoSlot>
      {/* fixed, revealed from the handle to the right edge; past the foot, where half a pixel would show the original's label */}
      {/* covered whole, it keeps its topmost row: Chrome doesn't fetch a lazy photo of which nothing shows, and the glide would uncover grey */}
      <div className="absolute inset-0" style={{ clipPath: pos < 100 ? `inset(0 0 -1px ${pos}%)` : 'inset(0 0 calc(100% - 1px))' }}>
        <PhotoSlot aspect={sample.aspect} slot={`Fixed. ${sample.slot}`} photo={sample.photo} screen={sample.screen} view={view} tone="fixed" radius={radius} eager={eager}>
          {showChanges
            ? edited.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={numbered ? c.n : undefined} tone="change" /> : null))
            : null}
          {after}
        </PhotoSlot>
      </div>
      <span
        aria-hidden
        className={cn(
          'pointer-events-none absolute inset-y-0 w-[2px] -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.12),0_0_12px_rgb(10_37_64/0.18)] transition-opacity duration-300',
          wait && 'opacity-0',
        )}
        style={{ left: `${pos}%` }}
      />
      {over ? <div data-over className={cn('pointer-events-none absolute inset-0', sample.photo && 'on-photo')}>{over}</div> : null}
      {Handle ? (
        <Handle
          pos={pos}
          wait={wait}
          take={(to) => {
            touched.current = true
            onTake?.()
            if (to !== undefined) flushSync(() => setPos(to)) // in time for the next frame, so that the line is under the hand
          }}
        />
      ) : null}
    </div>
  )
}
