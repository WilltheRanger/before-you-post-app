import * as React from 'react'
import { Slider } from 'radix-ui'
import { ChevronsLeftRight } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Sample } from '@/lib/samples'
import { PhotoSlot, ClueOutline } from './photo-slot'

/*
  Before and after on one photo. The handle is a Radix Slider thumb, so arrows, Home/End and
  screen readers work. The fixed photo should look the same as the original, so "Show changes"
  outlines what was edited, or a judge may think nothing happened (design doc).
*/
export function CompareSlider({
  sample,
  showChanges,
  initial = 50,
  className,
  radius = 'rounded-xl',
}: {
  sample: Sample
  showChanges: boolean
  initial?: number
  className?: string
  radius?: string
}) {
  const [pos, setPos] = React.useState(initial)
  const edited = sample.clues.filter((c) => c.rect && !c.fix.startsWith('Kept'))
  return (
    <div className={cn('relative select-none', className)}>
      {/* original, full */}
      <PhotoSlot aspect={sample.aspect} slot={`Original. ${sample.slot}`} radius={radius}>
        {sample.clues.map((c) =>
          c.rect ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" /> : null,
        )}
      </PhotoSlot>
      {/* fixed, revealed from the handle to the right edge */}
      <div className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${pos}%)` }}>
        <PhotoSlot aspect={sample.aspect} slot={`Fixed. ${sample.slot}`} tone="fixed" radius={radius}>
          {showChanges
            ? edited.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="change" /> : null))
            : null}
        </PhotoSlot>
      </div>
      <span className="pointer-events-none absolute left-3 top-3 rounded-full bg-surface px-2.5 py-1 text-[length:var(--tag-text,14px)] font-medium leading-[1.4] text-ink-1 shadow-[0_1px_2px_var(--shadow-1)] ring-1 ring-hairline">
        Original
      </span>
      <span className="pointer-events-none absolute right-3 top-3 rounded-full bg-surface px-2.5 py-1 text-[length:var(--tag-text,14px)] font-medium leading-[1.4] text-ink-1 shadow-[0_1px_2px_var(--shadow-1)] ring-1 ring-hairline">
        Fixed
      </span>
      <span
        aria-hidden
        className="pointer-events-none absolute inset-y-0 w-[2px] -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.12),0_0_12px_rgb(10_37_64/0.18)]"
        style={{ left: `${pos}%` }}
      />
      <Slider.Root
        value={[pos]}
        onValueChange={([v]) => setPos(v)}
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
