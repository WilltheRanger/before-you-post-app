import { cn } from '@/lib/utils'
import type { Clue } from '@/lib/samples'

/* Clues grouped by kind (Watchtower's grouping), each with its one fix. Only the clue's type is shown, never AI words. */
export function Findings({
  clues,
  mode,
  hovered,
  onHover,
  dense = false,
  className,
}: {
  clues: Clue[]
  mode: 'found' | 'fixed'
  hovered?: number | null
  onHover?: (n: number | null) => void
  dense?: boolean
  className?: string
}) {
  const groups = [...new Set(clues.map((c) => c.group))]
  return (
    <div className={cn('flex flex-col', dense ? 'gap-4' : 'gap-5', className)}>
      {groups.map((g) => (
        <section key={g} aria-label={g}>
          <h3 className="mb-1 text-small text-ink-3">{g}</h3>
          <ul className="flex flex-col">
            {clues
              .filter((c) => c.group === g)
              .map((c) => (
                <li
                  key={c.n}
                  onMouseEnter={() => onHover?.(c.n)}
                  onMouseLeave={() => onHover?.(null)}
                  className={cn(
                    '-mx-2 flex items-center gap-3 rounded-lg px-2 transition-colors duration-[var(--dur-press)]',
                    // on phones the rows only show what was found, so they can sit closer than a tap target
                    dense ? 'min-h-9 py-1' : 'min-h-11 py-2',
                    hovered === c.n && 'bg-raised',
                  )}
                >
                  <span
                    className={cn(
                      'tabular grid size-5 shrink-0 place-items-center rounded-full text-[11px] font-semibold leading-none',
                      c.rect
                        ? mode === 'found'
                          ? 'bg-marker text-marker-ink'
                          : 'bg-change text-change-ink'
                        : 'text-ink-3 shadow-[inset_0_0_0_1.5px_var(--hairline-strong)]',
                    )}
                  >
                    {c.rect ? c.n : ''}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-body text-ink-1">{c.type}</span>
                    {mode === 'fixed' ? <span className="block text-small text-ink-3">{c.fix}</span> : null}
                  </span>
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  )
}
