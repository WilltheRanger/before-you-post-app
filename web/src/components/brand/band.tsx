import { cn } from '@/lib/utils'
import { Logo } from './logo'

export type Band = 'block' | 'town' | 'far'

export const BAND_LABEL: Record<Band, string> = {
  block: 'Found your block',
  town: 'Found your town',
  far: 'Far off',
}

export const BAND_SHORT: Record<Band, string> = {
  block: 'Your block',
  town: 'Your town',
  far: 'Far off',
}

/*
  The band glyph: three rings around you. Inner = your block, middle = your town, outer = far off.
  It names the band the AI landed in and nothing else: no guess, no distance. (No longer the logo.)
*/
const RINGS: Record<Band, number> = { block: 3.6, town: 6.8, far: 10 }

export function BandMark({
  band,
  className,
  tone = 'ink',
}: {
  band?: Band
  className?: string
  tone?: 'ink' | 'current'
}) {
  const base = tone === 'current' ? 'currentColor' : 'var(--ink-1)'
  return (
    <svg viewBox="0 0 24 24" className={cn('size-6', className)} aria-hidden fill="none">
      {(Object.keys(RINGS) as Band[]).map((b) => {
        const active = band === b
        return (
          <circle
            key={b}
            cx="12"
            cy="12"
            r={RINGS[b]}
            stroke={base}
            strokeWidth={active ? 2.2 : 1.4}
            strokeOpacity={band ? (active ? 1 : 0.38) : 1}
          />
        )
      })}
      <circle cx="12" cy="12" r="1.3" fill={base} />
    </svg>
  )
}

/* The wordmark is the logo set's Logo (logo.tsx): the comma mark and the name, sized in em. */
export function Wordmark({ className }: { className?: string }) {
  return <Logo className={className} />
}
