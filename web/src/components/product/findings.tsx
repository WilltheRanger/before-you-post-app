import { File } from 'lucide-react'
import * as React from 'react'
import { cn } from '@/lib/utils'
import type { Clue } from '@/lib/samples'
import { PageHeadingContext } from './layout-context'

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
  // one level under the step's title: h2 under the live page's h1, h3 under a phone frame's h2
  const Heading = React.useContext(PageHeadingContext) ? 'h2' : 'h3'
  const row = (c: Clue) => (
    <li
      key={c.n}
      onMouseEnter={() => onHover?.(c.n)}
      onMouseLeave={() => onHover?.(null)}
      className={cn(
        '-mx-2 flex items-center gap-3 rounded-lg px-2 transition-colors duration-[var(--dur-press)]',
        // on phones the rows only show what was found, so they can sit closer than a tap target; a
        // short desktop window closes them up too, so "Fix quietly" stays in view with six clues
        dense ? 'min-h-9 py-1' : 'min-h-11 py-2 [@media(max-height:860px)]:min-h-9 [@media(max-height:860px)]:py-1',
        // data in the file has no number to pair with, so on phones it takes a whole line at the end
        dense && !c.rect && 'col-span-2',
        hovered === c.n && 'bg-raised',
      )}
    >
      {/* A clue in the photo carries its number, like its outline. Data in the file has no place in
          the photo, so it gets a small file mark in the same fill: an empty ring read as a box left
          unticked (audit, Dec 20). */}
      <span
        className={cn(
          'tabular grid size-5 shrink-0 place-items-center rounded-full text-[11px] font-semibold leading-none',
          mode === 'found' && !c.changed ? 'bg-marker text-marker-ink' : 'bg-change text-change-ink',
        )}
      >
        {c.rect ? c.n : <File aria-hidden className="size-[11px]" strokeWidth={2.5} />}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-body text-ink-1">
          {c.type}
          {c.changed ? <span className="sr-only"> swapped</span> : null}
        </span>
        {mode === 'fixed' ? <span className="block text-small text-ink-3">{c.fix}</span> : null}
      </span>
    </li>
  )
  // On phones the clues sit in two columns by number, without the group names, so the photo can be
  // bigger and the level picker stays above the fold (audit, Dec 20). The numbers pair them with the photo.
  if (dense)
    return (
      <ul aria-label="Clues" className={cn('grid grid-cols-2 gap-x-4', className)}>
        {groups.flatMap((g) => clues.filter((c) => c.group === g)).map(row)}
      </ul>
    )
  return (
    <div className={cn('flex flex-col gap-5 [@media(max-height:860px)]:gap-3', className)}>
      {groups.map((g) => (
        <section key={g} aria-label={g}>
          <Heading className="mb-1 text-small text-ink-3">{g}</Heading>
          <ul className="flex flex-col">{clues.filter((c) => c.group === g).map(row)}</ul>
        </section>
      ))}
    </div>
  )
}
