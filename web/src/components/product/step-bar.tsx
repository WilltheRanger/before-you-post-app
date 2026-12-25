import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  Named steps as one bar in parts, with the name of the one that is running under it. The list it
  replaces had the same round marks and the same weight as the clues under it, so the two read as one
  long list.

  The running part has two fills, and the longer one shows. One goes by the clock: two thirds of the way
  when the step has taken as long as it `usual`ly does, then slower and slower, so a long step never
  stands still and never looks done. The other goes by what is known: `part` of the step, or all of it
  once the next one has started.
*/
export function StepBar({
  steps,
  active,
  usual,
  part = 0,
  className,
}: {
  steps: string[]
  active: number
  /** how many seconds each step usually takes */
  usual: number[]
  /** how much of the running step is known to be done */
  part?: number
  className?: string
}) {
  const at = Math.min(active, steps.length - 1)
  const over = active >= steps.length
  const fill = 'absolute inset-0 rounded-full bg-ink-1'
  // a name this long shares its line with the count only from 375 px on, every other one from 330
  const long = steps.some((step) => step.length > 32)
  return (
    <div
      role="progressbar"
      aria-label="Progress"
      aria-valuemin={0}
      aria-valuemax={steps.length}
      aria-valuenow={Math.min(active, steps.length)}
      aria-valuetext={steps[at]}
      className={className}
    >
      <div className="flex gap-1.5">
        {steps.map((_, i) => (
          <span key={i} className="relative h-1 flex-1 overflow-hidden rounded-full bg-[var(--hairline-strong)]">
            {i <= active ? (
              <>
                <span className={cn(fill, 'step-run')} style={{ '--usual': `${usual[i]}s` } as React.CSSProperties} />
                <span
                  className={cn(fill, 'transition-transform duration-500 ease-[var(--ease)]')}
                  style={{ transform: `translateX(${(i < active ? 0 : part - 1) * 100}%)` }}
                />
              </>
            ) : null}
          </span>
        ))}
      </div>
      <p className="mt-3 flex items-baseline justify-between gap-4 text-body">
        <span key={steps[at]} className="animate-[fade-rise_420ms_var(--ease)_both] font-medium text-ink-1">
          {steps[at]}
        </span>
        {/* a narrow phone keeps the line for the name: on two, it would push the clues down */}
        <span className={cn('tabular shrink-0 text-small text-ink-3', long ? 'max-[374px]:hidden' : 'max-[329px]:hidden', over && 'invisible')}>
          {`${at + 1} of ${steps.length}`}
        </span>
      </p>
    </div>
  )
}
