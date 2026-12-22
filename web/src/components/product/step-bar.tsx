import { cn } from '@/lib/utils'

/*
  Named steps as one bar in parts, with the name of the one that is running under it. The list it
  replaces had the same round marks and the same weight as the clues under it, so the two read as one
  long list. `part` is how much of the running step is done, when that is known.
*/
export function StepBar({
  steps,
  active,
  part,
  quick = false,
  className,
}: {
  steps: string[]
  active: number
  part?: number
  /** a sample's steps are done in under a second each */
  quick?: boolean
  className?: string
}) {
  const at = Math.min(active, steps.length - 1)
  const over = active >= steps.length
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
        {steps.map((s, i) => (
          <span key={s} className="h-1 flex-1 overflow-hidden rounded-full bg-[var(--hairline-strong)]">
            {i <= active ? (
              <span
                key={i < active ? 'done' : 'now'}
                className="block h-full rounded-full bg-ink-1 transition-transform duration-300 ease-[var(--ease)]"
                style={
                  i < active
                    ? undefined
                    : part !== undefined
                      ? { transform: `translateX(${Math.max(0.1, part) * 100 - 100}%)` }
                      : { animation: quick ? 'step-run 900ms linear both' : 'step-run 26s cubic-bezier(0.1, 0.6, 0.3, 1) both' }
                }
              />
            ) : null}
          </span>
        ))}
      </div>
      <p className="mt-3 flex items-baseline justify-between gap-4 text-body">
        <span key={at} className="animate-[fade-rise_420ms_var(--ease)_both] font-medium text-ink-1">
          {steps[at]}
        </span>
        <span className={cn('tabular shrink-0 text-small text-ink-3', over && 'invisible')}>
          {at + 1} of {steps.length}
        </span>
      </p>
    </div>
  )
}
