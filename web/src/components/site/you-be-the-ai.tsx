import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { PORCH, PorchSigns, type PorchClue } from '@/components/site/porch-signs'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import streetNight from '@/assets/photos/night/street-night.webp'
import streetLight from '@/assets/photos/night/street-light.webp'
import streetLit from '@/assets/photos/night/street-lit.webp'

const porch = getSample('porch')

/*
  "You be the AI": hot and cold, played on the porch photo at night. The visitor moves a light over the
  street; the nearer it gets to something that gives the address away, the warmer the sky, from the
  verdicts' indigo through orange to ember. Each clue found fills in a piece of the address, and with
  the last one the porch light comes on: "Home". Then the signs turn to their stand-ins, the sky
  cools, and looking again stays cold.

  The giant word stands in the sky behind the trees and the house: the photo's own sky was cut out,
  so what shows through every gap in the leaves is this section's.

  A mouse moves the light; a finger drags it sideways or taps, so the page still scrolls. "Show me"
  walks the light to the next clue, which is also how it is played with a keyboard.
*/
type Clue = { id: PorchClue; box: [number, number, number, number]; aim: [number, number]; from: string; to: string; slot: string; said: string }
const CLUES: Clue[] = [
  { id: 'street', box: [25, 237, 352, 319], aim: [258, 276], from: 'Wrenfield Ln', to: 'Ashcombe St', slot: 'Street', said: 'Found the street sign' },
  { id: 'corner', box: [139, 334, 219, 417], aim: [181, 372], from: 'Oak St', to: 'Elm St', slot: 'Corner', said: 'Found the cross street' },
  { id: 'door', box: [663, 555, 729, 585], aim: [696, 570], from: '2817', to: '4352', slot: 'Number', said: 'Found the house number' },
]
const WORDS = ['Cold', 'Warm', 'Hot', 'Home'] as const
type Word = (typeof WORDS)[number]
const HANG = { Cold: '-0.05em', Warm: '-0.03em', Hot: '-0.074em', Home: '-0.074em' }
const RING = ['#7d93ff', '#fbb263', '#ff5a3c']

type State = { found: PorchClue[]; near: 0 | 1 | 2; turns: number }
type Action = { type: 'near'; near: 0 | 1 | 2 } | { type: 'find'; id: PorchClue } | { type: 'swap' } | { type: 'again' }
function reduce(s: State, a: Action): State {
  if (a.type === 'near') return s.near === a.near ? s : { ...s, near: a.near }
  if (a.type === 'find') return s.found.includes(a.id) ? s : { ...s, found: [...s.found, a.id] }
  if (a.type === 'swap') return { ...s, turns: s.turns + 1, near: 0 }
  return { found: [], near: 0, turns: s.turns + 1 }
}

/** Where everything goes, from the section's own size. s: CSS pixels per photo pixel; x, y: the photo's corner. */
function layout(w: number, vh: number) {
  if (w < 768) {
    const s = Math.min(0.66, w / 780)
    return { phone: true, s, x: -8, y: 212 * s, h: undefined, r: 58, font: Math.min(148, w * 0.302), top: 84 }
  }
  const h = Math.min(980, Math.max(720, vh))
  const s = h * 0.00088
  const side = Math.max(24, (w - 1500) / 2)
  return { phone: false, s, x: Math.max(w * 0.3, w - PORCH.w * s - side), y: h * 0.19, h, r: 84, font: Math.min(w * 0.255, h * 0.4), top: 92 }
}

export function YouBeTheAI() {
  const root = React.useRef<HTMLElement>(null)
  const lens = React.useRef<HTMLDivElement>(null)
  const lensIn = React.useRef<HTMLDivElement>(null)
  const pool = React.useRef<HTMLDivElement>(null)
  const poolIn = React.useRef<HTMLDivElement>(null)
  const reduced = useReducedMotion()
  const [size, setSize] = React.useState({ w: 0, vh: 0 })
  const [state, dispatch] = React.useReducer(reduce, { found: [], near: 0, turns: 0 })
  const [said, setSaid] = React.useState('')
  const g = React.useMemo(() => layout(size.w, size.vh), [size])

  const swapped = state.turns % 2 === 1
  const all = state.found.length === CLUES.length
  const level = swapped ? 0 : all ? 3 : Math.max(state.near, state.found.length ? 1 : 0)

  React.useLayoutEffect(() => {
    const el = root.current
    if (!el) return
    const measure = () => setSize({ w: el.clientWidth, vh: window.innerHeight })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // The light, moved outside React: `at` eases toward `to`, both in the section's pixels.
  const live = React.useRef({ at: { x: 0, y: 0 }, to: { x: 0, y: 0 }, speed: 0.22, raf: 0, on: false, dwell: 0, g, state, swapped, all })
  live.current.g = g
  live.current.state = state
  live.current.swapped = swapped
  live.current.all = all

  const draw = React.useCallback(() => {
    const { at, g } = live.current
    const R = g.r
    const P = R * 3.1
    const put = (el: HTMLDivElement | null, inner: HTMLDivElement | null, half: number, zoom: number) => {
      if (!el || !inner) return
      el.style.transform = `translate3d(${at.x - half}px, ${at.y - half}px, 0)`
      const k = g.s * zoom
      inner.style.transform = `translate3d(${half - (at.x - g.x) * zoom}px, ${half - (at.y - g.y) * zoom}px, 0) scale(${k})`
    }
    put(lens.current, lensIn.current, R, 1.55)
    put(pool.current, poolIn.current, P, 1)
  }, [])

  const sense = React.useCallback((dt: number) => {
    const L = live.current
    const { at, g, state, swapped, all } = L
    const px = (at.x - g.x) / g.s
    const py = (at.y - g.y) / g.s
    let any = Infinity // to the nearest clue
    let best = Infinity // to the nearest one still to find
    let hit: Clue | undefined
    for (const c of CLUES) {
      const [x0, y0, x1, y1] = c.box
      const d = Math.hypot(Math.max(x0 - px, 0, px - x1), Math.max(y0 - py, 0, py - y1))
      any = Math.min(any, d)
      if (d < best && !state.found.includes(c.id)) {
        best = d
        hit = c
      }
    }
    // the ring warms smoothly with the distance; the word and the sky go in steps
    const heat = swapped ? 0 : all ? 1 : Math.max(0, 1 - any / 330)
    const mix = heat < 0.5 ? [RING[1], RING[0], heat * 2] : [RING[2], RING[1], heat * 2 - 1]
    lens.current?.style.setProperty('--lens', `color-mix(in oklab, ${mix[0]} ${(Number(mix[2]) * 100).toFixed(0)}%, ${mix[1]})`)
    if (swapped || all || !hit) return
    const was = state.near
    const near = best < (was === 2 ? 74 : 60) ? 2 : best < (was >= 1 ? 226 : 200) ? 1 : 0
    if (near !== was) dispatch({ type: 'near', near })
    L.dwell = best <= 4 ? L.dwell + dt : 0
    if (L.dwell > 150) {
      L.dwell = 0
      dispatch({ type: 'find', id: hit.id })
      setSaid(hit.said)
    }
  }, [])

  const run = React.useCallback(() => {
    const L = live.current
    if (L.raf) return
    let last = performance.now()
    const tick = (now: number) => {
      const dt = Math.min(120, now - last)
      last = now
      const k = 1 - Math.pow(1 - L.speed, dt / 16.7)
      L.at.x += (L.to.x - L.at.x) * k
      L.at.y += (L.to.y - L.at.y) * k
      draw()
      sense(dt)
      const still = Math.hypot(L.to.x - L.at.x, L.to.y - L.at.y) < 0.2
      L.raf = still && L.dwell === 0 ? 0 : requestAnimationFrame(tick)
    }
    L.raf = requestAnimationFrame(tick)
  }, [draw, sense])
  React.useEffect(() => () => cancelAnimationFrame(live.current.raf), [])
  // the ring follows the game too, not only the light: ember at "Home", cold after the swap
  React.useEffect(() => sense(0), [sense, swapped, all])

  // a resting place for the light, between the bushes and the porch, where it is still cold
  const placed = React.useRef(false)
  React.useLayoutEffect(() => {
    if (!size.w) return
    const L = live.current
    if (!placed.current) {
      L.at = { x: g.x + 436 * g.s, y: g.y + 650 * g.s }
      L.to = { ...L.at }
      placed.current = true
    }
    draw()
  }, [size, g, draw])

  const goTo = React.useCallback(
    (c: Clue) => {
      const L = live.current
      L.speed = 0.055
      L.to = { x: L.g.x + c.aim[0] * L.g.s, y: L.g.y + c.aim[1] * L.g.s }
      if (reduced) L.at = { ...L.to }
      run()
    },
    [reduced, run],
  )

  // the first time it is on screen the light finds the street sign by itself, once, to show how it works
  const shown = React.useRef(false)
  React.useEffect(() => {
    const el = root.current
    if (!el || reduced) return
    let t = 0
    const io = new IntersectionObserver(
      ([e]) => {
        window.clearTimeout(t)
        if (e.isIntersecting && !shown.current)
          t = window.setTimeout(() => {
            if (shown.current) return
            shown.current = true
            goTo(CLUES[0])
          }, 900)
      },
      { threshold: 0.55 },
    )
    io.observe(el)
    return () => {
      io.disconnect()
      window.clearTimeout(t)
    }
  }, [reduced, goTo])

  const follow = (e: React.PointerEvent) => {
    const el = root.current
    if (!el || (e.target as HTMLElement).closest('[data-still]')) return
    if (e.pointerType === 'mouse' || e.type === 'pointerdown' || e.buttons) {
      const b = el.getBoundingClientRect()
      const L = live.current
      shown.current = true
      L.speed = e.pointerType === 'mouse' ? 0.26 : 0.2
      L.to = { x: e.clientX - b.left, y: e.clientY - b.top }
      run()
    }
  }

  // the buttons change places as the game goes on, so the keyboard's focus is handed to the new first one
  const actions = React.useRef<HTMLDivElement>(null)
  const handOver = React.useRef(false)
  React.useLayoutEffect(() => {
    if (handOver.current) actions.current?.querySelector<HTMLElement>('a, button')?.focus({ preventScroll: true })
    handOver.current = false
  }, [swapped])

  const next = CLUES.find((c) => !state.found.includes(c.id))
  const swap = () => {
    handOver.current = true
    dispatch({ type: 'swap' })
    setSaid('The signs and the number now show stand-ins, and the sky is cold wherever you look')
  }
  const again = () => {
    handOver.current = true
    dispatch({ type: 'again' })
    setSaid('')
  }
  // a clue is as dark as the street until it is found; the number is only fully lit under the porch light
  const look = (id: PorchClue): React.CSSProperties => ({
    filter: !state.found.includes(id)
      ? id === 'door'
        ? 'brightness(0.2) saturate(0.35)'
        : 'brightness(0.17) saturate(0.6)'
      : id === 'door' && level !== 3
        ? 'brightness(0.62) saturate(0.5)'
        : 'brightness(1.16) saturate(1.05)',
    transition: 'filter 420ms var(--ease)',
  })
  const horizon = g.y + 566 * g.s

  return (
    <section
      ref={root}
      id="how"
      aria-labelledby="ai-title"
      data-nav-dark
      onPointerMove={follow}
      onPointerDown={follow}
      className="scheme-night relative isolate flex touch-pan-y select-none flex-col justify-end overflow-hidden bg-[#04080f] md:cursor-none"
      style={{ height: g.h, '--hz': `${horizon}px` } as React.CSSProperties}
    >
      {/* the sky, three of them, the warmer ones fading in over the cold one */}
      <div aria-hidden className="grain absolute inset-0 -z-10 [--grain:0.2]">
        <div className="night-sky absolute inset-0" data-sky="cold" />
        <div className="night-sky absolute inset-0" data-sky="warm" style={{ opacity: level === 1 ? 1 : 0 }} />
        <div className="night-sky absolute inset-0" data-sky="hot" style={{ opacity: level >= 2 ? 1 : 0 }} />
      </div>
      {size.w ? (
        <>
          <BigWord text={WORDS[level]} style={{ top: g.top, fontSize: g.font }} />
          <div
            aria-hidden
            className="pointer-events-none absolute left-0 top-0 origin-top-left"
            style={{ width: PORCH.w, height: PORCH.h, transform: `translate(${g.x}px, ${g.y}px) scale(${g.s})` }}
          >
            <img src={streetNight} alt="" loading="lazy" draggable={false} className="absolute max-w-none" style={{ left: -1500, top: -220, width: 3068, height: 1372 }} />
            <img
              src={streetLight}
              alt=""
              loading="lazy"
              draggable={false}
              className="absolute max-w-none"
              style={{ left: 443, top: 425, width: 637, height: 380, opacity: level === 3 ? 1 : 0, transition: 'opacity 700ms var(--ease)' }}
            />
            <PorchSigns turns={state.turns} look={look} />
          </div>
          {g.phone ? (
            // the ground goes on below the photo, and darkens under the words
            <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 bg-[linear-gradient(180deg,transparent,#04080f_7rem)]" style={{ top: g.y + 740 * g.s }} />
          ) : null}
          {/* the light: a soft pool of it, then the lens, both showing the photo as it was taken */}
          <Light innerRef={poolIn} ref={pool} size={g.r * 6.2} className="[mask-image:radial-gradient(closest-side,rgb(0_0_0/0.42)_24%,transparent)]">
            <img src={streetLit} alt="" loading="lazy" draggable={false} className="absolute inset-0 size-full max-w-none" />
          </Light>
          <Light
            innerRef={lensIn}
            ref={lens}
            size={g.r * 2}
            className="rounded-full"
            over={<span className="absolute inset-0 rounded-full shadow-[inset_0_0_0_4px_var(--lens,#7d93ff),inset_0_0_0_5px_rgb(4_8_15/0.5)]" />}
          >
            <img src={porch.photo!.original} alt="" loading="lazy" draggable={false} className="porch-edge absolute inset-0 size-full max-w-none" />
            <img
              src={porch.photo!.fixed}
              alt=""
              loading="lazy"
              draggable={false}
              className="porch-edge absolute inset-0 size-full max-w-none"
              style={{ opacity: swapped ? 1 : 0, transition: 'opacity 300ms var(--ease) 500ms' }}
            />
          </Light>
        </>
      ) : null}

      <div className="pointer-events-none relative z-10 w-full max-w-[1344px] self-center px-6 pb-10 md:px-12 md:pb-12" style={g.phone ? { paddingTop: g.y + 806 * g.s } : undefined}>
        <div data-still className="pointer-events-auto flex max-w-[27rem] cursor-auto flex-col items-start gap-5">
          <div className="flex flex-col gap-2">
            <h2 id="ai-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-white md:text-section md:leading-[44px]">
              You be the AI
            </h2>
            <p className="text-lead text-[#c9d6ff]">
              {swapped
                ? 'Same photo, new names. Look again: it leads nowhere.'
                : all
                  ? 'That’s all it takes. Now swap them.'
                  : 'Three things in this photo say where it was taken. Move the light to find them.'}
            </p>
          </div>
          <Address found={state.found} swapped={swapped} />
          <div ref={actions} className="flex flex-wrap items-center gap-x-6 gap-y-3">
            {swapped ? (
              <>
                <Button asChild>
                  <Link href="/check">Fix a photo</Link>
                </Button>
                <button type="button" onClick={again} className="rounded-sm text-body font-medium text-white transition-colors duration-[var(--dur-press)] hover:text-[#c9d6ff]">
                  Play again
                </button>
              </>
            ) : all ? (
              <Button onClick={swap}>Swap them</Button>
            ) : (
              <Button variant="secondary" onClick={() => next && ((shown.current = true), goTo(next))}>
                Show me
              </Button>
            )}
          </div>
          <p role="status" className="sr-only">
            {said ? `${said}. ${WORDS[level]}.` : ''}
          </p>
        </div>
      </div>
    </section>
  )
}

const Light = React.forwardRef<HTMLDivElement, { innerRef: React.Ref<HTMLDivElement>; size: number; className?: string; children: React.ReactNode; over?: React.ReactNode }>(
  function Light({ innerRef, size, className, children, over }, ref) {
    return (
      <div ref={ref} aria-hidden className={cn('pointer-events-none absolute left-0 top-0 overflow-hidden will-change-transform', className)} style={{ width: size, height: size }}>
        <div ref={innerRef} className="absolute left-0 top-0 origin-top-left will-change-transform" style={{ width: PORCH.w, height: PORCH.h }}>
          {children}
        </div>
        {over}
      </div>
    )
  },
)

/* The word in the sky. Letters rise from behind the rooftops one after another; the old word sinks back. */
function BigWord({ text, style }: { text: Word; style: React.CSSProperties }) {
  const [words, setWords] = React.useState([{ id: 0, text }])
  React.useEffect(() => {
    setWords((w) => (w[w.length - 1].text === text ? w : [w[w.length - 1], { id: w[w.length - 1].id + 1, text }]))
  }, [text])
  const last = words[words.length - 1].id
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-0 mx-auto w-full max-w-[1344px] px-6 md:px-12" style={style}>
      <div className="relative">
        {words.map((w) => (
          <div key={w.id} className="big-word absolute left-0 top-0 whitespace-nowrap font-semibold leading-[0.9] tracking-[-0.055em] text-white" data-out={w.id === last ? undefined : ''}>
            {[...w.text].map((ch, i) => (
              <span key={i} className="inline-block" style={{ animationDelay: `${i * 42}ms`, marginLeft: i ? undefined : HANG[w.text] }}>
                {ch}
              </span>
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

/* The address, piece by piece: what the photo has given away so far. */
function Address({ found, swapped }: { found: PorchClue[]; swapped: boolean }) {
  const order: PorchClue[] = ['door', 'street', 'corner']
  return (
    <dl className="flex w-full gap-3">
      {order.map((id) => {
        const c = CLUES.find((c) => c.id === id)!
        const has = found.includes(id)
        const text = has ? (swapped ? c.to : c.from) : ''
        return (
          <div key={id} className={cn('flex min-w-0 flex-col-reverse gap-1.5', id === 'door' ? 'basis-[4.5rem]' : id === 'street' ? 'grow' : 'basis-[5.5rem]')}>
            <dt className="text-small text-[#8fa3c8]">{c.slot}</dt>
            <dd className="relative h-8 border-b border-white/30 text-lead font-medium leading-7 text-white">
              <span key={text} className="big-slot block whitespace-nowrap">
                {text}
              </span>
              {has ? null : <span className="sr-only">not found yet</span>}
            </dd>
          </div>
        )
      })}
    </dl>
  )
}
