import { Check } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Dots } from './dots'

/* Named steps instead of a spinner (design doc): each lights up as it finishes. */
export function StepList({ steps, active, className }: { steps: string[]; active: number; className?: string }) {
  return (
    <ol className={cn('flex flex-col gap-1', className)} aria-live="polite">
      {steps.map((s, i) => {
        const state = i < active ? 'done' : i === active ? 'active' : 'todo'
        return (
          <li key={s} className="flex h-10 items-center gap-3">
            <span
              className={cn(
                'grid size-6 shrink-0 place-items-center rounded-full transition-colors duration-[var(--dur-menu)] ease-[var(--ease)]',
                state === 'done' && 'bg-ink-1 text-page',
                state === 'active' && 'text-ink-1 shadow-[inset_0_0_0_1.5px_var(--ink-1)]',
                state === 'todo' && 'shadow-[inset_0_0_0_1.5px_var(--hairline-strong)]',
              )}
            >
              {state === 'done' ? <Check className="size-3.5" strokeWidth={2.5} /> : null}
              {state === 'active' ? <Dots className="scale-[0.7]" /> : null}
            </span>
            <span
              className={cn(
                'text-body transition-colors duration-[var(--dur-menu)]',
                state === 'todo' ? 'text-ink-3' : 'text-ink-1',
                state === 'active' && 'font-medium',
              )}
            >
              {s}
              {state === 'done' ? <span className="sr-only"> done</span> : null}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
