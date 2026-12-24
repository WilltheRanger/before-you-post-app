import * as React from 'react'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  The privacy level: how hard the fix works. Three words in a soft pill, and a white knob slides
  between them (the owner's pick, Dec 20, after chatcn's reasoning-effort control on 21st.dev).
  Like a model's effort picker it names the level and nothing else: it never lists what a level
  changes or hides. Normal is the default; Max is opt-in in the plan and warns before it runs.

  A radio group with roving focus: Tab lands on the chosen level, the arrow keys move the choice,
  a click picks a level. The knob can also be dragged, with some tension (the owner's ask): it
  sticks a little at each level and hurries through the gaps, gives a couple of pixels and squashes
  against either end, and on release springs to the nearest level, a flick carrying it one further.
  The choice is made on release, never mid-drag. Under reduced motion the knob follows the finger
  but jumps instead of springing.
*/

export const LEVELS = ['normal', 'strong', 'max'] as const
export type Level = (typeof LEVELS)[number]
export const LEVEL_NAME: Record<Level, string> = { normal: 'Normal', strong: 'Strong', max: 'Max' }

export const isLevel = (v: string | null | undefined): v is Level => (LEVELS as readonly string[]).includes(v ?? '')

/*
  The physics, in level widths: the knob rests at 0, 1 or 2 (one level's width is one unit).
  - Detents: under the finger the knob sits at u − a·sin(2πu)/2π, so at each level it moves at
    (1 − a) of the finger's speed and through the gaps at (1 + a).
  - Held, it chases that point on a stiff, critically damped spring (ω 55). Let go, a looser spring
    (ω 23, ζ 0.62) takes it to the level the finger was heading for (its speed × 0.12 s ahead),
    overshooting by about 6%.
  - Past either end the knob gives at most 2 px and narrows by up to 10%, pinned to the wall.
*/
const LAST = LEVELS.length - 1
const DETENT = 0.55
const HELD = { k: 55 * 55, c: 2 * 55 }
const LET_GO = { k: 23 * 23, c: 2 * 0.62 * 23 }
const AHEAD = 0.12
const PRESSED = 0.96
const PAD = 3 // the track's inner padding, px

const detent = (u: number) => u - (DETENT * Math.sin(2 * Math.PI * u)) / (2 * Math.PI)
const clamp = (x: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, x))

type Motion = {
  p: number // where the knob is
  v: number // its speed, levels per second
  target: number
  mode: 'rest' | 'held' | 'let-go'
  press: number
  pressTo: number
  seg: number // one level's width in px, measured when motion starts
  frame: number
  last: number
}

type Drag = {
  id: number
  x0: number
  y0: number
  left: number // the track's inner left edge, px
  seg: number
  onKnob: boolean
  from: number // the knob's position when the press began
  started: boolean
  u: number
  samples: { t: number; u: number }[]
}

export function PrivacyLevel({
  value,
  onChange,
  className,
}: {
  value: Level
  onChange: (level: Level) => void
  className?: string
}) {
  const index = LEVELS.indexOf(value)
  const reduced = useReducedMotion()
  const trackRef = React.useRef<HTMLDivElement>(null)
  const knobRef = React.useRef<HTMLSpanElement>(null)
  const buttons = React.useRef<(HTMLButtonElement | null)[]>([])
  const motion = React.useRef<Motion>({ p: index, v: 0, target: index, mode: 'rest', press: 1, pressTo: 1, seg: 0, frame: 0, last: 0 })
  const drag = React.useRef<Drag | null>(null)
  const swallowClick = React.useRef(false)
  const [dragging, setDragging] = React.useState(false)

  // Writes the knob and the labels from the motion state. At rest the labels go back to their classes.
  const paint = React.useCallback(() => {
    const m = motion.current
    const knob = knobRef.current
    if (!knob) return
    const base = clamp(m.p, 0, LAST)
    const over = m.p - base // past an end, in levels
    const o = Math.abs(over) * m.seg // in px
    const give = (2 * o) / (o + 8)
    const squash = (0.1 * o) / (o + 40)
    // Squashed from the wall's side: scale about the centre, then slide the centre toward the wall.
    const shift = Math.sign(over) * (give + (squash * m.seg) / 2)
    knob.style.translate = `calc(${(base * 100).toFixed(3)}% + ${shift.toFixed(2)}px) 0`
    knob.style.scale = `${((1 - squash) * m.press).toFixed(4)} ${m.press.toFixed(4)}`
    const still = m.mode === 'rest'
    buttons.current.forEach((b, i) => {
      if (!b) return
      if (still) {
        b.style.color = ''
        b.style.transition = ''
        return
      }
      // Each label darkens as the knob reaches it, frame by frame (so no colour transition meanwhile).
      const w = clamp(1 - Math.abs(m.p - i), 0, 1)
      b.style.transition = 'none'
      b.style.color = `color-mix(in oklab, var(--ink-1) ${(w * 100).toFixed(1)}%, var(--ink-2))`
    })
  }, [])

  const tick = React.useCallback(
    (now: number) => {
      const m = motion.current
      m.frame = 0
      const dt = Math.min(1 / 30, Math.max(0, (now - (m.last || now)) / 1000))
      m.last = now
      if (reduced) {
        m.p = m.target
        m.v = 0
        m.press = 1
      } else {
        const { k, c } = m.mode === 'held' ? HELD : LET_GO
        const n = Math.max(1, Math.ceil(dt * 240))
        const h = dt / n
        for (let i = 0; i < n; i++) {
          m.v += (-k * (m.p - m.target) - c * m.v) * h
          m.p += m.v * h
        }
        m.press += (m.pressTo - m.press) * (1 - Math.exp(-dt * 22))
      }
      const settled = Math.abs(m.p - m.target) < 0.0015 && Math.abs(m.v) < 0.02
      const pressed = Math.abs(m.press - m.pressTo) < 0.001
      if (m.mode === 'let-go' && settled) {
        m.p = m.target
        m.v = 0
        m.mode = 'rest'
      }
      if (pressed) m.press = m.pressTo
      paint()
      if (m.mode !== 'rest' || !pressed) m.frame = requestAnimationFrame(tick)
    },
    [paint, reduced],
  )

  const kick = React.useCallback(() => {
    const m = motion.current
    const track = trackRef.current
    if (track) m.seg = (track.getBoundingClientRect().width - 2 * PAD) / LEVELS.length
    if (!m.frame) {
      m.last = 0
      m.frame = requestAnimationFrame(tick)
    }
  }, [tick])

  React.useEffect(() => () => cancelAnimationFrame(motion.current.frame), [])

  // A new value from a click, a key or a release: spring there (a drag in progress owns the knob).
  const placed = React.useRef(false)
  React.useLayoutEffect(() => {
    const m = motion.current
    m.target = index
    if (drag.current?.started) return
    if (!placed.current || reduced) {
      placed.current = true
      m.p = index
      m.v = 0
      m.mode = 'rest'
      paint()
      return
    }
    m.mode = 'let-go'
    kick()
  }, [index, reduced, kick, paint])

  const step = (by: number) => {
    const next = clamp(index + by, 0, LAST)
    onChange(LEVELS[next])
    buttons.current[next]?.focus()
  }

  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0 || drag.current) return
    const track = trackRef.current!
    const r = track.getBoundingClientRect()
    const seg = (r.width - 2 * PAD) / LEVELS.length
    const left = r.left + PAD
    const m = motion.current
    const at = (e.clientX - left) / seg - 0.5 // a knob centred under the finger
    const onKnob = Math.abs(at - m.p) < 0.5
    drag.current = { id: e.pointerId, x0: e.clientX, y0: e.clientY, left, seg, onKnob, from: m.p, started: false, u: m.p, samples: [] }
    if (onKnob) {
      m.pressTo = PRESSED
      kick()
    }
  }

  const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const d = drag.current
    if (!d || d.id !== e.pointerId) return
    // no button is down: the press was let go off the pill, where a mouse that hasn't begun a drag isn't heard
    if (!e.buttons) return finish(e, true)
    const dx = e.clientX - d.x0
    if (!d.started) {
      if (Math.abs(dx) < 4 || Math.abs(dx) < Math.abs(e.clientY - d.y0)) return
      d.started = true
      trackRef.current?.setPointerCapture(e.pointerId)
      setDragging(true)
      motion.current.mode = 'held'
      motion.current.pressTo = PRESSED
    }
    // On the knob it moves with the finger; elsewhere it centres under it (the spring closes the gap).
    d.u = d.onKnob ? d.from + dx / d.seg : (e.clientX - d.left) / d.seg - 0.5
    const inside = clamp(d.u, 0, LAST)
    motion.current.target = detent(inside) + (d.u - inside)
    d.samples.push({ t: e.timeStamp, u: d.u })
    while (d.samples.length > 2 && e.timeStamp - d.samples[0].t > 90) d.samples.shift()
    kick()
  }

  const finish = (e: React.PointerEvent<HTMLDivElement>, cancelled: boolean) => {
    const d = drag.current
    if (!d || d.id !== e.pointerId) return
    drag.current = null
    const m = motion.current
    m.pressTo = 1
    if (!d.started) {
      kick() // a tap: the click that follows picks the level
      return
    }
    setDragging(false)
    if (trackRef.current?.hasPointerCapture(e.pointerId)) trackRef.current.releasePointerCapture(e.pointerId)
    let to = index
    if (!cancelled) {
      // The finger's speed over its last 90 ms of travel; none if it had stopped before letting go.
      const first = d.samples[0]
      const last = d.samples[d.samples.length - 1]
      const span = last && first ? (last.t - first.t) / 1000 : 0
      const fresh = last ? e.timeStamp - last.t < 60 : false
      const speed = fresh && span > 0.008 ? (last.u - first.u) / span : 0
      to = Math.round(clamp(d.u + speed * AHEAD, 0, LAST))
      // The click that ends a drag must not pick the level under the pointer instead.
      swallowClick.current = true
      window.setTimeout(() => (swallowClick.current = false), 0)
    }
    m.mode = 'let-go'
    m.target = to
    kick()
    if (to !== index) onChange(LEVELS[to])
  }

  return (
    <div
      ref={trackRef}
      role="radiogroup"
      aria-label="Privacy level"
      data-dragging={dragging ? '' : undefined}
      className={cn('group relative grid touch-pan-y select-none grid-cols-3 rounded-full bg-pill-track p-[3px] data-[dragging]:cursor-grabbing', className)}
      onKeyDown={(e) => {
        if (e.key === 'ArrowRight' || e.key === 'ArrowDown') step(1)
        else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') step(-1)
        else if (e.key === 'Home') step(-LEVELS.length)
        else if (e.key === 'End') step(LEVELS.length)
        else return
        e.preventDefault()
      }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={(e) => finish(e, false)}
      onPointerCancel={(e) => finish(e, true)}
      onDragStart={(e) => e.preventDefault()} // words that are marked would come along in place of the knob
      // a mouse that takes the knob off the pill before its drag has begun is still heard: the drag, or the release
      onPointerLeave={(e) => {
        if (drag.current?.onKnob && drag.current.id === e.pointerId) e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onClickCapture={(e) => {
        if (!swallowClick.current) return
        swallowClick.current = false
        e.preventDefault()
        e.stopPropagation()
      }}
    >
      <span
        ref={knobRef}
        aria-hidden
        className="absolute inset-y-[3px] left-[3px] w-[calc((100%-6px)/3)] rounded-full bg-surface shadow-[0_1px_2px_rgb(10_37_64/0.12),0_2px_8px_-2px_rgb(10_37_64/0.18)]"
      />
      {LEVELS.map((level, i) => (
        <button
          key={level}
          ref={(el) => {
            buttons.current[i] = el
          }}
          type="button"
          role="radio"
          aria-checked={i === index}
          tabIndex={i === index ? 0 : -1}
          onClick={() => onChange(level)}
          className={cn(
            'relative h-10 rounded-full text-[15px] font-medium transition-colors duration-200 group-data-[dragging]:cursor-grabbing',
            i === index ? 'cursor-grab text-ink-1 active:cursor-grabbing' : 'cursor-pointer text-ink-2 hover:text-ink-1',
          )}
        >
          {LEVEL_NAME[level]}
        </button>
      ))}
    </div>
  )
}
