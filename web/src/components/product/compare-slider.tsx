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
  className,
  radius = 'rounded-xl',
  originalMarks = true,
  numbered = true,
  eager = false,
  before,
  after,
}: {
  sample: Pick<Sample,'aspect'|'slot'|'photo'|'screen'|'clues'>
  showChanges?: boolean
  initial?: number
  className?: string
  radius?: string
  originalMarks?: boolean
  numbered?: boolean
  eager?: boolean
  before?: React.ReactNode
  after?: React.ReactNode
}) {
  const [pos, setPos] = React.useState(initial)
  const touched = React.useRef(false)
  const rootRef = React.useRef<HTMLDivElement>(null)
  // once, shortly after it comes into view: the divider leans right and settles back, so it reads as
  // something to drag. Any touch of the slider stops it. On a screen of the app it is in view at
  // once; on the landing page it waits until it is scrolled to.
  React.useEffect(() => {
    const el = rootRef.current
    if (!el || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let raf = 0
    let start = 0
    const tick = (now: number) => {
      if (touched.current) return
      const t = Math.min(1, Math.max(0, (now - start) / 1100))
      // out and back, eased: sin(pi t) with a soft start
      const lean = Math.sin(Math.PI * t) * (1 - 0.35 * t)
      setPos(initial + 14 * lean)
      if (t < 1) raf = requestAnimationFrame(tick)
      else setPos(initial)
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
  }, [initial])
  const edited = sample.clues.filter((c) => c.rect && !c.fix.startsWith('Kept'))
  const guard = useGuard()
  // With screen security on there is no divider to drag: the fixed copy fills the frame and the
  // original replaces it whole while the corner button is held (guard.tsx).
  if (guard.on)
    return (
      <div ref={rootRef} className={cn('relative select-none', className)}>
        <PhotoSlot
          aspect={sample.aspect}
          slot={`${guard.shown ? 'Original' : 'Fixed'}. ${sample.slot}`}
          photo={sample.photo}
          screen={sample.screen}
          tone={guard.shown ? 'original' : 'fixed'}
          radius={radius}
          eager={eager}
        >
          {!guard.shown && showChanges
            ? edited.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={numbered ? c.n : undefined} tone="change" /> : null))
            : null}
          {guard.shown ? before : after}
        </PhotoSlot>
        <HoldToSee radius={radius === 'rounded-none' ? 'none' : 'xl'} />
      </div>
    )
  return (
    <div ref={rootRef} className={cn('relative select-none', className)}>
      {/* original, full; its clues were shown on the find step, so here it stays clean */}
      <PhotoSlot aspect={sample.aspect} slot={`Original. ${sample.slot}`} photo={sample.photo} screen={sample.screen} radius={radius} eager={eager}>
        {originalMarks
          ? sample.clues.map((c) => (c.rect && !wide(c.rect) ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" /> : null))
          : null}
        {before}
      </PhotoSlot>
      {/* fixed, revealed from the handle to the right edge */}
      <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${pos}%)` }}>
        <PhotoSlot aspect={sample.aspect} slot={`Fixed. ${sample.slot}`} photo={sample.photo} screen={sample.screen} tone="fixed" radius={radius} eager={eager}>
          {showChanges
            ? edited.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={numbered ? c.n : undefined} tone="change" /> : null))
            : null}
          {after}
        </PhotoSlot>
      </div>
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 w-[2px] -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.12),0_0_12px_rgb(10_37_64/0.18)]"
        style={{ left: `${pos}%` }}
      />
      <Slider.Root
        value={[pos]}
        onValueChange={([v]) => {
          touched.current = true
          setPos(v)
        }}
        onPointerDown={() => (touched.current = true)}
        min={0}
        max={100}
        step={1}
        aria-label="Compare original and fixed photo"
        className="absolute inset-0 flex cursor-ew-resize touch-none items-center"
      >
        <Slider.Track className="relative h-full grow">
          <Slider.Range className="absolute h-full" />
        </Slider.Track>
        <Slider.Thumb
          aria-label="Divider between original and fixed"
          className={cn(
            'grid size-10 place-items-center rounded-full bg-white text-[#0a2540] outline-none',
            'shadow-[0_0_0_1px_rgb(10_37_64/0.08),0_2px_4px_rgb(10_37_64/0.12),0_8px_20px_-4px_rgb(10_37_64/0.28)] transition-shadow duration-[var(--dur-press)] ease-[var(--ease)]',
            'focus-visible:shadow-[0_0_0_3px_var(--brand),0_8px_20px_-4px_rgb(10_37_64/0.28)]',
          )}
        >
          <ChevronsLeftRight aria-hidden className="size-[18px]" strokeWidth={1.75} />
        </Slider.Thumb>
      </Slider.Root>
    </div>
  )
}
