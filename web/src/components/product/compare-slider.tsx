import * as React from 'react'
import { Slider } from 'radix-ui'
import { ChevronsLeftRight } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Rect, Sample } from '@/lib/samples'
import { PhotoSlot, ClueOutline } from './photo-slot'
import { HoldToSee, useGuard } from './guard'

// An outline as large as a house frames the photo instead of pointing at something in it.
const wide = (r: Rect) => r.w * r.h > 3000

/*
  Before and after on one photo. The handle is a Radix Slider thumb, so arrows, Home/End and
  screen readers work. The fixed photo should look the same as the original; `showChanges` can
  outline what was edited. The endings pair each clue's crops instead, so nothing passes it today.
  `before` and `after` ride on their own photo (a verdict label in its corner, say), so the divider
  covers and uncovers them with the picture.
*/
export function CompareSlider({
  sample,
  showChanges = false,
  initial = 50,
  from,
  wait = false,
  alike = false,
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
  /** where the divider starts: it glides to `initial` once */
  from: number
  /** the glide holds back while this is true, and the divider stays out of sight */
  wait?: boolean
  /** the two copies look the same: only the fixed one is there, with its answer and nothing to drag */
  alike?: boolean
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
  const [pos, setPos] = React.useState(() => (matchMedia('(prefers-reduced-motion: reduce)').matches ? initial : from))
  const touched = React.useRef(false)
  // a finger that has just come down, and where the divider would go for it: it may be about to scroll the page
  const finger = React.useRef<{ x: number; y: number; to?: number } | null>(null)
  const rootRef = React.useRef<HTMLDivElement>(null)
  // once, shortly after it comes into view: the divider glides to its place, so it reads as something to
  // drag. Taking hold of the slider stops it; a finger that scrolls past doesn't. On a screen of the app it is
  // in view at once; on the landing page it waits until it is scrolled to, and for `wait`.
  React.useEffect(() => {
    const el = rootRef.current
    if (!el || wait || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let raf = 0
    let start = 0
    const tick = (now: number) => {
      if (touched.current) return
      const t = Math.min(1, Math.max(0, (now - start) / 1100))
      setPos(from + (initial - from) * (1 - (1 - t) ** 4))
      if (t < 1) raf = requestAnimationFrame(tick)
      else {
        setPos(initial)
        touched.current = true // once is enough, also when the window changes size later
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
  }, [initial, from, wait])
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
          slot={`${held ? 'Original' : 'Fixed'}. ${sample.slot}`}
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
          {held ? before : after}
        </PhotoSlot>
        <HoldToSee radius={radius === 'rounded-none' ? 'none' : 'xl'} />
      </div>
    )
  return (
    <div ref={rootRef} className={cn('relative select-none', className)}>
      {/* original, full; its clues were shown on the find step, so here it stays clean */}
      <PhotoSlot aspect={sample.aspect} slot={`Original. ${sample.slot}`} photo={sample.photo} screen={sample.screen} view={view} radius={radius} eager={eager}>
        {originalMarks
          ? sample.clues.map((c) => (c.rect && !wide(c.rect) ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" /> : null))
          : null}
        {before}
      </PhotoSlot>
      {/* fixed, revealed from the handle to the right edge */}
      <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${pos}%)` }}>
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
      {over ? <div className={cn('pointer-events-none absolute inset-0', sample.photo && 'on-photo')}>{over}</div> : null}
      <Slider.Root
        value={[pos]}
        onValueChange={([v]) => {
          if (finger.current) return void (finger.current.to = v)
          touched.current = true
          setPos(v)
        }}
        /*
          On a phone the photo is most of the screen, so a finger moving up or down on it scrolls the page
          (Radix keeps every drag for itself unless told otherwise). The divider goes to a finger once that
          moves sideways, or lifts without having moved.
        */
        style={{ touchAction: 'pan-y' }}
        onPointerDown={(e) => {
          finger.current = e.pointerType === 'touch' ? { x: e.clientX, y: e.clientY } : null
          if (!finger.current) touched.current = true
        }}
        onPointerMove={(e) => {
          const f = finger.current
          if (f && Math.abs(e.clientX - f.x) > Math.abs(e.clientY - f.y)) finger.current = null
        }}
        onPointerUp={() => {
          if (finger.current?.to !== undefined) {
            touched.current = true
            setPos(finger.current.to)
          }
          finger.current = null
        }}
        onPointerCancel={() => (finger.current = null)}
        min={0}
        max={100}
        step={1}
        thumbAlignment="center" // the handle stays on the line
        aria-label="Compare original and fixed photo"
        className="absolute inset-0 flex cursor-ew-resize items-center"
      >
        <Slider.Track className="relative h-full grow">
          <Slider.Range className="absolute h-full" />
        </Slider.Track>
        <Slider.Thumb
          aria-label="Divider between original and fixed"
          className={cn(
            'grid size-10 place-items-center rounded-full bg-white text-[#0a2540] outline-none',
            wait && 'opacity-0 focus-visible:opacity-100',
            'shadow-[0_0_0_1px_rgb(10_37_64/0.08),0_2px_4px_rgb(10_37_64/0.12),0_8px_20px_-4px_rgb(10_37_64/0.28)] transition-[box-shadow,opacity] duration-[var(--dur-press)] ease-[var(--ease)]',
            'focus-visible:shadow-[0_0_0_3px_var(--brand),0_8px_20px_-4px_rgb(10_37_64/0.28)]',
          )}
        >
          <ChevronsLeftRight aria-hidden className="size-[18px]" strokeWidth={1.75} />
        </Slider.Thumb>
      </Slider.Root>
    </div>
  )
}
