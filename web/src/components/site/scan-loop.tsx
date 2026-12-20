import * as React from 'react'
import { ClueOutline, PhotoSlot } from '@/components/product/photo-slot'
import { VerdictChip, type ChipState } from '@/components/product/verdict-chip'
import { ScanSweep } from '@/components/product/scan-sweep'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  "How it works" shows only the find step, on its own photo: a boarding pass on a café table.
  The AI reads the photo clue by clue, each clue gets a numbered outline and a row in the list,
  and the chip lands on the band. The fix and the second check have their own sections below.
  It runs only while on screen; under reduced motion it holds on the found frame.

  Beats (ms): checking 700 · one clue per 650 × 5 · found, hold 3000 · fade out 600. About 8 s a loop.
*/
const pass = getSample('pass')
const CLUES = pass.clues.length
const FOUND = CLUES + 1
const RESET = CLUES + 2
const BEATS = [700, ...Array<number>(CLUES).fill(650), 3000, 600]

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
  const chip: ChipState = beat < FOUND ? 'checking' : pass.before
  const shown = pass.clues.slice(0, found)
  const groups = [...new Set(pass.clues.map((c) => c.group))]

  return (
    <div ref={ref} className={cn('flex items-center justify-center gap-6', className)}>
      <div className="relative w-[min(100%,400px)] min-w-0 rounded-2xl bg-surface p-2 shadow-[var(--shadow-card)] ring-1 ring-hairline">
        <div className={cn('transition-opacity duration-[var(--dur-enter)] ease-[var(--ease)]', beat === RESET && 'opacity-0')}>
          <PhotoSlot aspect="928 / 1152" slot={pass.slot} photo={pass.photo}>
            {beat < FOUND ? <ScanSweep tone="ink" /> : null}
            {shown.map((c) => (c.rect ? <ClueOutline key={c.n} rect={c.rect} n={c.n} tone="clue" animate /> : null))}
          </PhotoSlot>
        </div>
        <VerdictChip state={chip} size="lg" className="pointer-events-none absolute bottom-6 left-6" />
      </div>
      <div aria-hidden className="hidden w-[288px] shrink-0 flex-col gap-4 rounded-2xl bg-surface p-6 shadow-[var(--shadow-card)] ring-1 ring-hairline xl:flex">
        <p className="text-body font-medium text-ink-1">What gives you away</p>
        {groups.map((g) => {
          const rows = shown.filter((c) => c.group === g)
          return (
            <div key={g} className="flex flex-col gap-1">
              <p className="text-small text-ink-3">{g}</p>
              <ul className="flex min-h-8 flex-col">
                {rows.map((c) => (
                  <li key={c.n} className="flex h-8 items-center gap-2.5 animate-[fade-rise_320ms_var(--ease)_both]">
                    <span
                      className={cn(
                        'tabular grid size-5 place-items-center rounded-full text-[11px] font-semibold leading-none',
                        c.rect ? 'bg-ink-1 text-page' : 'text-ink-3 shadow-[inset_0_0_0_1.5px_var(--hairline-strong)]',
                      )}
                    >
                      {c.rect ? c.n : ''}
                    </span>
                    <span className="text-body text-ink-1">{c.type}</span>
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
