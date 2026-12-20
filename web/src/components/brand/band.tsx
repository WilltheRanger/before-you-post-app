import { cn } from '@/lib/utils'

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
  The signature: three rings around you. Inner = your block, middle = your town, outer = far off.
  It names the band the AI landed in and nothing else: no guess, no distance.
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

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-2.5 text-[18px] font-semibold leading-none text-ink-1', className)}>
      <span className="grid size-8 place-items-center rounded-lg bg-brand text-white">
        <BandMark tone="current" className="size-[22px]" />
      </span>
      Before You Post
    </span>
  )
}

const DIAL_R: Record<Band, number> = { block: 22, town: 46, far: 70 }
const BAND_INK: Record<Band, string> = {
  block: 'var(--band-block)',
  town: 'var(--band-town)',
  far: 'var(--band-far)',
}
const BAND_TINT: Record<Band, string> = {
  block: 'var(--band-block-tint)',
  town: 'var(--band-town-tint)',
  far: 'var(--band-far-tint)',
}

// Large version of the mark for result and landing panels: the landed band is filled.
export function BandDial({ band, className, label }: { band: Band; className?: string; label: string }) {
  const order: Band[] = ['far', 'town', 'block']
  return (
    <svg viewBox="0 0 160 160" className={cn('size-40', className)} role="img" aria-label={label}>
      {order.map((b) => {
        const r = DIAL_R[b]
        const active = b === band
        return (
          <g key={b}>
            {active ? (
              b === 'block' ? (
                <circle cx="80" cy="80" r={r} fill={BAND_TINT[b]} />
              ) : (
                <path
                  d={ringPath(80, 80, r, DIAL_R[order[order.indexOf(b) + 1]])}
                  fill={BAND_TINT[b]}
                  fillRule="evenodd"
                />
              )
            ) : null}
            <circle
              cx="80"
              cy="80"
              r={r}
              fill="none"
              stroke={active ? BAND_INK[b] : 'var(--ink-1)'}
              strokeOpacity={active ? 1 : 0.22}
              strokeWidth={active ? 2.5 : 1.5}
            />
          </g>
        )
      })}
    </svg>
  )
}

function ringPath(cx: number, cy: number, outer: number, inner: number) {
  const c = (r: number) =>
    `M ${cx - r} ${cy} a ${r} ${r} 0 1 0 ${2 * r} 0 a ${r} ${r} 0 1 0 ${-2 * r} 0 Z`
  return `${c(outer)} ${c(inner)}`
}
