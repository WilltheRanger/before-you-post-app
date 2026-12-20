import * as React from 'react'
import { Slider } from 'radix-ui'
import { ChevronsLeftRight } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Sample } from '@/lib/samples'
import { PhotoSlot, ClueOutline } from './photo-slot'

/*
  Before and after on one photo. The handle is a Radix Slider thumb, so arrows, Home/End and
  screen readers work. The fixed photo should look the same as the original, so "Show changes"
  outlines what was edited, or a judge may think nothing happened (design doc). The Original and
  Fixed labels sit under the photo (CompareCaptions), where they read on any picture.
*/
export function CompareSlider({
  sample,
  showChanges,
  initial = 50,
  className,
  radius = 'rounded-xl',
  originalMarks = true,
  numbered = true,
  eager = false,
}: {
  sample: Sample
  showChanges: boolean
  initial?: number
  className?: string
  radius?: string
  originalMarks?: boolean
  numbered?: boolean
  eager?: boolean
}) {
  const [pos, setPos] = React.useState(initial)
  const touched = React.useRef(false)
  // once, shortly after it appears: the divider leans right and settles back, so it reads as
  // something to drag. Any touch of the slider stops it.
  React.useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let raf = 0
    const start = performance.now() + 500
    const tick = (now: number) => {
      if (touched.current) return
      const t = Math.min(1, Math.max(0, (now - start) / 1100))
      // out and back, eased: sin(pi t) with a soft start
      const lean = Math.sin(Math.PI * t) * (1 - 0.35 * t)
      setPos(initial + 14 * lean)
      if (t < 1) raf = requestAnimationFrame(tick)
      else setPos(initial)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [initial])
  const edited = sample.clues.filter((c) => c.rect && !c.fix.startsWith('Kept'))
  return (
    <div className={cn('relative select-none', className)}>
      {/* original, full; its clues were shown on the find step, so here it stays clean */}
      <PhotoSlot aspect={sample.aspect} slot={`Original. ${sample.slot}`} photo={sample.photo} screen={sample.screen} radius={radius} eager={eager}>
        {originalMarks
          ? sample.clues.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" /> : null))
          : null}
      </PhotoSlot>
      {/* fixed, revealed from the handle to the right edge */}
      <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${pos}%)` }}>
        <PhotoSlot aspect={sample.aspect} slot={`Fixed. ${sample.slot}`} photo={sample.photo} screen={sample.screen} tone="fixed" radius={radius} eager={eager}>
          {showChanges
            ? edited.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={numbered ? c.n : undefined} tone="change" /> : null))
            : null}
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

/* plain words under the slider, lined up with the side each one names */
export function CompareCaptions({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn('mt-2 flex justify-between text-small text-ink-3', className)}>
      <span>Original</span>
      <span>Fixed</span>
    </div>
  )
}
