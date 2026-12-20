import * as React from 'react'
import { Check } from 'lucide-react'
import { ClueOutline, PhotoSlot } from '@/components/product/photo-slot'
import { VerdictChip, type ChipState } from '@/components/product/verdict-chip'
import { ScanSweep } from '@/components/product/scan-sweep'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  The page's one showpiece (spectacle slot 1 of 1), modelled on Signal's encryption panel, which
  turns a typed message into a locked chip and back. Here one photo is read clue by clue, the chip
  rolls into the band, the clues are swapped, and the same attack lands far off. Then it rests.
  It runs only while on screen; under reduced motion it holds on the "found your block" frame.

  Beats (ms): checking 700 · one clue per 800 × 4 · found, hold 2200 · fixing 1400 ·
  far off, hold 3000 · fade out 600. About 11 seconds a loop.
*/
const porch = getSample('porch')
const CLUES = porch.clues.length // 4, the last one is hidden data with no outline
const BEATS = [700, 800, 800, 800, 800, 2200, 1400, 3000, 600]
const FOUND = 5
const FIXING = 6
const RESET = 8

const edited = (fix: string) => !fix.startsWith('Kept')

function useInView<T extends Element>() {
  const ref = React.useRef<T>(null)
  const [inView, setInView] = React.useState(false)
  React.useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.35 })
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return [ref, inView] as const
}

export function ScanLoop({ className }: { className?: string }) {
  const reduced = useReducedMotion()
  const [ref, inView] = useInView<HTMLDivElement>()
  const [beat, setBeat] = React.useState(reduced ? FOUND : 0)

  React.useEffect(() => {
    if (reduced) {
      setBeat(FOUND)
      return
    }
    if (!inView) return
    const t = window.setTimeout(() => setBeat((b) => (b + 1) % BEATS.length), BEATS[beat])
    return () => window.clearTimeout(t)
  }, [beat, inView, reduced])

  const found = Math.min(beat, CLUES) // clues read so far
  const fixed = beat >= FIXING && beat < RESET
  const chip: ChipState =
    beat < FOUND ? 'checking' : beat === FOUND ? porch.before : beat === FIXING ? 'fixing' : porch.after
  const shown = porch.clues.slice(0, found)
  const groups = [...new Set(porch.clues.map((c) => c.group))]

  return (
    <div ref={ref} className={cn('flex items-center justify-center gap-6', className)}>
      <div className="relative w-[min(100%,400px)] min-w-0 rounded-2xl bg-surface p-2 shadow-[var(--shadow-deep)] ring-1 ring-hairline">
        <div className={cn('transition-opacity duration-[var(--dur-enter)] ease-[var(--ease)]', beat === RESET && 'opacity-0')}>
          <PhotoSlot
            aspect={porch.aspect}
            slot={porch.slot}
            tone={fixed ? 'fixed' : 'original'}
            className="transition-colors duration-[var(--dur-enter)] ease-[var(--ease)]"
          >
            {beat < FOUND ? <ScanSweep tone="ink" /> : null}
            {shown.map((c) =>
              !c.rect ? null : fixed ? (
                edited(c.fix) ? (
                  <ClueOutline key={`f${c.n}`} rect={c.rect} n={c.n} tone="change" animate delay={(c.n - 1) * 90} />
                ) : null
              ) : (
                <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" animate />
              ),
            )}
          </PhotoSlot>
        </div>
        <VerdictChip state={chip} size="lg" className="pointer-events-none absolute bottom-6 left-6" />
      </div>
      <div aria-hidden className="hidden w-[288px] shrink-0 flex-col gap-4 rounded-2xl bg-surface p-6 shadow-[var(--shadow-deep)] ring-1 ring-hairline xl:flex">
        <p className="text-body font-medium text-ink-1">{fixed ? 'What changed' : 'What gives you away'}</p>
        {groups.map((g) => {
          const rows = shown.filter((c) => c.group === g)
          return (
            <div key={g} className="flex flex-col gap-1">
              <p className="text-small text-ink-3">{g}</p>
              <ul className="flex min-h-8 flex-col">
                {rows.length === 0 ? <li className="h-8 w-24 rounded-md bg-raised" /> : null}
                {rows.map((c) => (
                  <li key={c.n} className="flex h-8 items-center gap-2.5 animate-[fade-rise_320ms_var(--ease)_both]">
                    <span
                      className={cn(
                        'tabular grid size-5 place-items-center rounded-full text-[11px] font-semibold leading-none',
                        'transition-colors duration-[var(--dur-menu)] ease-[var(--ease)]',
                        fixed
                          ? edited(c.fix)
                            ? 'bg-change text-change-ink'
                            : 'bg-sunken text-ink-2'
                          : c.rect
                            ? 'bg-marker text-marker-ink'
                            : 'text-ink-3 shadow-[inset_0_0_0_1.5px_var(--hairline-strong)]',
                      )}
                    >
                      {fixed && !c.rect ? <Check className="size-3" strokeWidth={3} aria-hidden /> : c.rect ? c.n : ''}
                    </span>
                    <span className="text-body text-ink-1">{c.type}</span>
                    {fixed && !edited(c.fix) ? <span className="ml-auto text-small text-ink-3">Kept</span> : null}
                  </li>
                ))}
              </ul>
            </div>
          )
        })}
      </div>
    </div>
  )
}
