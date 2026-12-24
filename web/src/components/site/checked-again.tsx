import * as React from 'react'
import { File } from 'lucide-react'
import { Reveal } from '@/components/site/reveal'
import type { CompareHandle } from '@/components/product/compare-handle'
import { CompareSlider } from '@/components/product/compare-slider'
import { VerdictChip } from '@/components/product/verdict-chip'
import { getSample } from '@/lib/samples'
import { useRunInSight } from '@/lib/in-sight'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  Both checks on one photo, laid out like the app's result: the boarding pass runs to the window's edge,
  the original on the left of the divider, the fixed copy on the right, each with its answer in its corner.
  When it comes into view the AI reads the original the way a person would, with a highlighter: each clue
  is swiped in yellow, top to bottom, and its name joins the list. Then the divider glides in from the right
  and the fixed copy is there. It plays once and is the reader's to drag after that; under reduced motion
  it opens on that last frame.
*/
const pass = getSample('pass')
// Reading order, top to bottom; the hidden one (location in the file) comes last.
const ORDER = ['Passenger name', 'Flight route', 'Flight and date', 'Booking code', 'Barcode', 'Location in the file']
const CLUES = [...pass.clues].sort((a, b) => ORDER.indexOf(a.type) - ORDER.indexOf(b.type))
const ALL = CLUES.length + 1

const [W, H] = [928, 1152]
// What stays in the frame whatever its shape, in the photo's own pixels: the pass and some of the table.
const KEEP = { x: 30, y: 366, w: 620, h: 660 }
const NAME = 478 // just above it
// Where the divider comes to rest: just left of the name and the route, so the new ones can be read, with half
// the barcode still the original's.
const REST = 288
function cropFor(aspect: number) {
  let w = Math.min(W, Math.max(KEEP.w, KEEP.h * aspect))
  let h = w / aspect
  if (h > H) {
    h = H
    w = h * aspect
  }
  const inside = (v: number, max: number) => Math.max(0, Math.min(max, v))
  // in a very wide window the pass doesn't fit whole: it begins with the name
  return { x: inside(KEEP.x + (KEEP.w - w) / 2, W - w), y: inside(Math.min(KEEP.y + (KEEP.h - h) / 2, NAME), H - h), w, h, W, H }
}

/*
  The highlighter strokes, in the photo's own pixels. Each is the clue's ink, padded, as a quad: the pass
  lies at about 16.5° and the barcode, nearer the lens, at about 25°. A stroke is drawn in by a mask line
  swept along its axis. The route is two lines, so it has two strokes, and the flight number and the date
  sit apart, so they have one each.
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

export function CheckedAgain() {
  const reduced = useReducedMotion()
  const frame = React.useRef<HTMLDivElement>(null)
  useRunInSight(frame) // the dots of its label
  // the photo comes in once its frame has been measured, before anything is painted
  const [aspect, setAspect] = React.useState<number | null>(null)
  const [inView, setInView] = React.useState(false)
  const [Handle, setHandle] = React.useState<typeof CompareHandle>()
  // the clues read so far, and one more once its answer has stood there for a moment
  const [count, setCount] = React.useState(0)
  const read = reduced ? ALL : count
  const done = read >= CLUES.length

  React.useLayoutEffect(() => {
    const el = frame.current
    if (!el) return
    // a hair taller than the frame, so rounding never leaves a line under the photo
    const measure = () => setAspect(el.clientWidth / (el.clientHeight + 1))
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  React.useEffect(() => {
    const el = frame.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.5 })
    io.observe(el)
    return () => io.disconnect()
  }, [])
  // the divider's handle comes when the photo is a window away, or somebody goes through the page by keyboard
  React.useEffect(() => {
    const el = frame.current
    if (!el) return
    const come = () => {
      leave()
      import('@/components/product/compare-handle').then((m) => setHandle(() => m.CompareHandle), () => {})
    }
    const io = new IntersectionObserver(([e]) => e.isIntersecting && come(), { rootMargin: '100% 0px' })
    const leave = () => {
      io.disconnect()
      removeEventListener('keydown', come)
    }
    io.observe(el)
    addEventListener('keydown', come)
    return leave
  }, [])
  React.useEffect(() => {
    if (!inView || read >= ALL) return
    const t = window.setTimeout(() => setCount((n) => n + 1), count === 0 ? 700 : done ? 900 : 420)
    return () => window.clearTimeout(t)
  }, [inView, count, read, done])

  const view = aspect ? cropFor(aspect) : null
  const types = new Set(CLUES.slice(0, read).map((c) => c.type))
  return (
    <section
      aria-labelledby="again-title"
      className="mx-auto grid max-w-[1344px] items-center gap-10 px-6 py-16 md:px-12 md:py-24 lg:grid-cols-3 lg:gap-14"
    >
      <Reveal data-stagger className="flex flex-col gap-4 lg:order-2">
        <h2 id="again-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          Checked again after the fix
        </h2>
        <p className="max-w-[28rem] text-lead text-ink-2">
          A boarding pass carries your name, your route and the code that opens your booking. We hide them, then check
          the photo again. It passes only when the answer is far off.
        </p>
        <p className="max-w-[28rem] text-small text-ink-2">
          A prepared example. On your own pass, the app leaves these fields blank.
        </p>
        {/* every row is there from the start, so nothing shifts as the clues are found */}
        <div className="mt-6 hidden flex-col gap-3 lg:flex">
          <p className="text-body font-medium text-ink-1">What gives this one away</p>
          <ul className="flex flex-col">
            {CLUES.map((c) => (
              <li
                key={c.n}
                className={cn(
                  'flex h-9 items-center gap-3 text-body text-ink-1 transition-[opacity,translate] duration-[320ms] ease-[var(--ease)] motion-reduce:transition-none',
                  types.has(c.type) ? 'translate-y-0 opacity-100' : 'translate-y-1 opacity-0',
                )}
              >
                {/* data in the file has nothing to highlight, so it shows a file mark */}
                {c.rect ? (
                  <span aria-hidden className="h-2.5 w-4 shrink-0 rounded-[3px] bg-highlight forced-color-adjust-none" />
                ) : (
                  <File aria-hidden className="h-3.5 w-4 shrink-0 text-ink-2" strokeWidth={2} />
                )}
                {c.type}
              </li>
            ))}
          </ul>
        </div>
      </Reveal>
      <Reveal
        delay={80}
        className="-mx-6 md:-mx-12 lg:order-1 lg:col-span-2 lg:mr-0 lg:ml-[calc((min(100vw,1344px)-100vw)/2-48px)]"
      >
        <div
          ref={frame}
          className="relative aspect-[4/5] w-full max-h-[calc(100svh-24px)] overflow-hidden bg-slot sm:aspect-[5/4] lg:aspect-auto lg:h-[clamp(500px,calc(100svh-150px),720px)] lg:rounded-r-2xl"
        >
          {view ? (
            <CompareSlider
              sample={{ ...pass, aspect: String(aspect) }}
              view={view}
              initial={Math.round(((REST - view.x) / view.w) * 100)}
              from={100}
              wait={read < ALL}
              onTake={() => setCount(ALL)}
              handle={Handle}
              originalMarks={false}
              radius="rounded-none"
              before={
                <>
                  <Highlights read={types} view={view} />
                  <VerdictChip state={done ? pass.before : 'checking'} over="Original" corner="bl" radius="none" className="pointer-events-none absolute bottom-px left-0" />
                </>
              }
              after={<VerdictChip state={pass.after} over="After the fix" corner="br" radius="none" className="pointer-events-none absolute bottom-px right-0" />}
            />
          ) : null}
        </div>
      </Reveal>
    </section>
  )
}

/* One SVG over the photo, multiplied onto it like ink on paper, so the print stays black and only the paper
   turns yellow. */
function Highlights({ read, view }: { read: Set<string>; view: { x: number; y: number; w: number; h: number } }) {
  const id = React.useId().replace(/[^a-zA-Z0-9_-]/g, '')
  return (
    <svg
      aria-hidden
      viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
      preserveAspectRatio="none"
      className="pointer-events-none absolute inset-0 size-full mix-blend-multiply"
    >
      <defs>
        {MARKS.map((m, i) => {
          const on = read.has(m.type)
          const second = i > 0 && MARKS[i - 1].type === m.type // the route's second line follows its first
          return (
            <mask key={i} id={`${id}-m${i}`} maskUnits="userSpaceOnUse" x="0" y="0" width={W} height={H}>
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
