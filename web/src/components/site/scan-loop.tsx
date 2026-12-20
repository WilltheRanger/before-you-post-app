import * as React from 'react'
import { File } from 'lucide-react'
import { PhotoSlot } from '@/components/product/photo-slot'
import { VerdictChip, type ChipState } from '@/components/product/verdict-chip'
import { ScanSweep } from '@/components/product/scan-sweep'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  "Every clue, found" shows only the find step, on its own photo: a boarding pass on a café
  table. The AI reads the pass the way a person would, with a highlighter: each clue is swiped in
  yellow, top to bottom, and its name joins the list beside the photo. Then the chip lands on the
  band. No boxes and no numbers on the photo (the owner found the boxed version sloppy, Dec 20); the
  fix and the second check have their own sections below. It runs only while on screen; under
  reduced motion it holds on the found frame.

  Beats (ms): checking 700 · one clue per 650 × 6 · found, hold 3000 · fade out 600. About 8.5 s a loop.
*/
const pass = getSample('pass')
// Closer in than the full photo, so the pass and its print read at landing-page size; the cup stays in.
const VIEW = { x: 0, y: 270, w: 680, h: 844, W: 928, H: 1152 }

// Reading order, top to bottom; the hidden one (location in the file) comes last.
const ORDER = ['Passenger name', 'Flight route', 'Flight and date', 'Booking code', 'Barcode', 'Location in the file']
const CLUES = [...pass.clues].sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type))
const FOUND = CLUES.length + 1
const RESET = CLUES.length + 2
const BEATS = [700, ...Array<number>(CLUES.length).fill(650), 3000, 600]

/*
  The highlighter strokes, in the photo's own pixels (928 × 1152; the SVG's viewBox is the crop). Each is the clue's ink, padded,
  as a quad: the pass lies at about 16.5° and the barcode, nearer the lens, at about 25°, so the
  barcode's quad is skewed to match. A stroke is drawn in by a mask line swept along its axis.
  Measured on the levelled photo; the route is two lines, so it has two strokes, and the flight
  number and the date sit apart on the page, so they have one each (fitted to their ink, which
  leans a little more, at about 19°).
*/
type Pt = [number, number]
const MARKS: { type: string; points: Pt[]; axis: [Pt, Pt]; width: number }[] = [
  { type: 'Passenger name', points: [[321.7, 488.4], [463.6, 530.5], [456.2, 555.4], [314.3, 513.4]], axis: [[295, 494.1], [482.9, 549.7]], width: 50 },
  { type: 'Flight route', points: [[320, 536.4], [471.5, 581.3], [464.4, 605.3], [312.9, 560.4]], axis: [[293.4, 541.6], [491, 600.1]], width: 49 },
  { type: 'Flight route', points: [[307.4, 561.4], [508.8, 621], [501.1, 646.9], [299.7, 587.3]], axis: [[280.6, 567.5], [527.9, 640.8]], width: 51 },
  { type: 'Flight and date', points: [[250.6, 595.4], [328.3, 623.6], [319.6, 647.4], [241.9, 619.2]], axis: [[221.8, 598.4], [348.4, 644.4]], width: 49 },
  { type: 'Flight and date', points: [[426.8, 637.5], [509, 665.8], [501.1, 688.8], [418.9, 660.5]], axis: [[398.3, 640.6], [529.6, 685.8]], width: 48 },
  { type: 'Booking code', points: [[309.1, 719], [409.2, 750.6], [401.1, 776.4], [300.9, 744.8]], axis: [[282.1, 724.7], [428, 770.7]], width: 51 },
  { type: 'Barcode', points: [[156.5, 704.2], [421, 822.2], [355.3, 921], [85.1, 786]], axis: [[64.2, 718.6], [444.8, 898.1]], width: 220 },
]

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

  const found = Math.min(beat, CLUES.length) // clues read so far
  const chip: ChipState = beat < FOUND ? 'checking' : pass.before
  const read = new Set(CLUES.slice(0, found).map((c) => c.type))

  return (
    <div ref={ref} className={cn('flex items-center justify-center gap-14', className)}>
      <div className="relative w-[min(100%,420px)] min-w-0">
        <div className={cn('transition-opacity duration-[var(--dur-enter)] ease-[var(--ease)]', beat === RESET && 'opacity-0')}>
          <PhotoSlot
            aspect={`${VIEW.w} / ${VIEW.h}`}
            view={VIEW}
            slot={pass.slot}
            photo={pass.photo}
            radius="rounded-2xl"
            className="shadow-[var(--shadow-card)] ring-1 ring-[rgb(10_37_64/0.08)]"
          >
            <Highlights read={read} />
            {beat < FOUND ? <ScanSweep tone="ink" /> : null}
          </PhotoSlot>
        </div>
        {/* Flush in the top left corner, over the dark backdrop above the pass: at the bottom the cream
            "Your town" label sat under the barcode's yellow block and read as part of the highlighting
            (reviewer, Dec 20). */}
        <VerdictChip state={chip} size="hero" corner="tl" className="pointer-events-none absolute left-0 top-0" />
      </div>
      {/* The list holds every row from the start, so nothing below it shifts as clues are found. */}
      <div aria-hidden className="hidden w-[220px] shrink-0 flex-col gap-3 xl:flex">
        <p className="text-body font-medium text-ink-1">What gives you away</p>
        <ul className="flex flex-col">
          {CLUES.map((c) => {
            const on = read.has(c.type)
            return (
              <li
                key={c.n}
                className={cn(
                  'flex h-9 items-center gap-3 transition-[opacity,translate] duration-[320ms] ease-[var(--ease)] motion-reduce:transition-none',
                  on ? 'translate-y-0 opacity-100' : 'translate-y-1 opacity-0',
                )}
              >
                {/* Data in the file has nothing to highlight, so it shows a file mark, not an empty swatch. */}
                {c.rect ? (
                  <span className="h-2.5 w-4 shrink-0 rounded-[3px] bg-highlight" />
                ) : (
                  <File className="h-3.5 w-4 shrink-0 text-ink-2" strokeWidth={2} />
                )}
                <span className="text-body text-ink-1">{c.type}</span>
              </li>
            )
          })}
        </ul>
      </div>
    </div>
  )
}

/*
  One SVG over the photo, multiplied onto it like ink on paper, so the print stays black and only
  the paper turns yellow. Each stroke draws in from the left in 420 ms when its clue is read; it
  clears at once when the loop starts again (the photo has faded out by then).
*/
function Highlights({ read }: { read: Set<string> }) {
  const id = React.useId().replace(/[^a-zA-Z0-9_-]/g, '')
  return (
    <svg
      aria-hidden
      viewBox={`${VIEW.x} ${VIEW.y} ${VIEW.w} ${VIEW.h}`}
      preserveAspectRatio="none"
      className="pointer-events-none absolute inset-0 size-full mix-blend-multiply"
    >
      <defs>
        {MARKS.map((m, i) => {
          const on = read.has(m.type)
          const second = i > 0 && MARKS[i - 1].type === m.type // the route's second line follows its first
          return (
            <mask key={i} id={`${id}-m${i}`} maskUnits="userSpaceOnUse" x="0" y="0" width="928" height="1152">
              <line
                x1={m.axis[0][0]}
                y1={m.axis[0][1]}
                x2={m.axis[1][0]}
                y2={m.axis[1][1]}
                stroke="#fff"
                strokeWidth={m.width}
                pathLength={1}
                strokeDasharray="1 1"
                className="motion-reduce:transition-none"
                style={{
                  strokeDashoffset: on ? 0 : 1,
                  transition: on ? `stroke-dashoffset 420ms var(--ease) ${second ? 180 : 0}ms` : 'none',
                }}
              />
            </mask>
          )
        })}
      </defs>
      {MARKS.map((m, i) => (
        <polygon key={i} points={m.points.map((p) => p.join(',')).join(' ')} fill="var(--highlight)" mask={`url(#${id}-m${i})`} />
      ))}
    </svg>
  )
}
