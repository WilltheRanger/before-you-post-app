import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { BigWord } from '@/components/site/big-word'
import { PORCH, PorchSigns, type PorchClue } from '@/components/site/porch-signs'
import { away, grip } from '@/lib/light'
import { getSample } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import streetNight from '@/assets/photos/night/street-night.webp'
import streetLight from '@/assets/photos/night/street-light.webp'
import streetLit from '@/assets/photos/night/street-lit.webp'

const porch = getSample('porch')

/*
  "You be the AI": the porch photo at night, and a light to look round it with. Three things in it give
  the address away. Each one found fills in a piece of the address and moves the AI's guess closer, in
  the same words the app uses: "Far off", "Your town", "Your block", and with the last one the porch
  light comes on: "Your door". The sky goes with the guess, from the verdicts' indigo through orange to
  ember. Then the fix crosses the street by itself, one line from left to right as on the hero's photo;
  behind it the signs show stand-ins, and the guess is far off again.

  The giant word stands in the sky behind the trees and the house: the photo's own sky was cut out,
  so what shows through every gap in the leaves is this section's.

  Until someone takes the light it walks from clue to clue by itself, so the story also reaches people
  who only look. A mouse moves it, and lets go of it on the words and off the street; then it goes back
  to where it waits. A finger drags it sideways or taps, so the page still scrolls. Its ring turns
  highlighter yellow near a clue. "Show me" sends it to the next one, which is also how it
  is played with a keyboard.
*/
type Clue = { id: PorchClue; box: [number, number, number, number]; aim: [number, number]; from: string; to: string; slot: string; said: string }
export const CLUES: Clue[] = [
  { id: 'street', box: [25, 237, 352, 319], aim: [258, 276], from: 'Wrenfield Ln', to: 'River St', slot: 'Street', said: 'Found the street sign' },
  { id: 'corner', box: [139, 334, 219, 417], aim: [181, 372], from: 'Oak St', to: 'Grant Ln', slot: 'Corner', said: 'Found the cross street' },
  { id: 'door', box: [663, 555, 729, 585], aim: [696, 570], from: '2817', to: '5746', slot: 'Number', said: 'Found the house number' },
]
// the guess, by how many clues are found
const GUESS = ['Far off', 'Your town', 'Your block', 'Your door']

/** In ms: the light sets off · it moves on by itself · the address stands before the fix · the fix crosses. */
const START = 900
const WALK = 3400
const STAND = 2400
const FIX = 1400

type Spot = { x: number; y: number }
type State = { found: PorchClue[]; fix: 'no' | 'crossing' | 'done'; round: number }
type Action = { type: 'find'; id: PorchClue } | { type: 'fix'; to: 'crossing' | 'done' } | { type: 'again' }
function reduce(s: State, a: Action): State {
  if (a.type === 'find') return s.found.includes(a.id) ? s : { ...s, found: [...s.found, a.id] }
  if (a.type === 'fix') return { ...s, fix: a.to }
  return { found: [], fix: 'no', round: s.round + 1 }
}

/** On a clue, or close enough, in photo pixels. */
const NEAR = 4
/** How much larger the lens shows the photo. */
const ZOOM = 1.55

/**
 * Where everything goes, from the section's own size. s: CSS pixels per photo pixel; x, y: the photo's
 * corner; rest: where the light waits, in photo pixels, away from the clues and the words.
 */
export function layout(w: number, vh: number) {
  if (w < 768) {
    const s = Math.min(0.66, w / 780)
    return { phone: true, s, x: -8, y: 172 * s, h: undefined, r: 58, font: (w - 48) / 5.9, top: 84, rest: [520, 424] }
  }
  const h = Math.min(980, Math.max(720, vh))
  const s = h * 0.00088
  const side = Math.max(24, (w - 1500) / 2)
  const x = Math.max(w * 0.3, w - PORCH.w * s - side)
  // any further right and the house number leaves the screen of an upright tablet
  const left = Math.min(x, w - 790 * s)
  // the light waits beside the words, which end at 480, or above them where its ring would lie on them
  const rest = left + 436 * s < 480 + 84 ? [520, 424] : [436, 650]
  return { phone: false, s, x: left, y: h * 0.19, h, r: 84, font: Math.min(w * 0.137, h * 0.25), top: 96, rest }
}

/** How far a place in the section is from a clue, in photo pixels. */
const far = (c: Clue, { x, y }: Spot, g: ReturnType<typeof layout>) => away((x - g.x) / g.s, (y - g.y) / g.s, c.box)

/** Where the light goes when the window's width changes, and with it where everything lies: it stays on its clue, or it waits. */
export const moved = (from: Spot, was: ReturnType<typeof layout>, g: ReturnType<typeof layout>) => CLUES.find((c) => far(c, from, was) <= NEAR)?.aim ?? g.rest

export function YouBeTheAI() {
  const root = React.useRef<HTMLElement>(null)
  const lens = React.useRef<HTMLDivElement>(null)
  const lensIn = React.useRef<HTMLDivElement>(null)
  const pool = React.useRef<HTMLDivElement>(null)
  const poolIn = React.useRef<HTMLDivElement>(null)
  const reduced = useReducedMotion()
  const [size, setSize] = React.useState({ w: 0, vh: 0 })
  const [state, dispatch] = React.useReducer(reduce, { found: [], fix: 'no', round: 0 })
  const [said, setSaid] = React.useState('')
  const [onScreen, setOnScreen] = React.useState(false)
  const g = React.useMemo(() => layout(size.w, size.vh), [size])

  const all = state.found.length === CLUES.length
  const fixed = state.fix === 'done'
  const level = fixed ? 0 : state.found.length

  React.useLayoutEffect(() => {
    const el = root.current
    if (!el) return
    const measure = () => setSize({ w: el.clientWidth, vh: window.innerHeight })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // The light, moved outside React: `at` eases toward `to`, both in the section's pixels. `home`: it goes back to where it waits.
  const live = React.useRef({ at: { x: 0, y: 0 }, to: { x: 0, y: 0 }, home: true, speed: 0.22, raf: 0, dwell: 0, g, state })
  live.current.g = g
  live.current.state = state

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
    put(lens.current, lensIn.current, R, ZOOM)
    put(pool.current, poolIn.current, P, 1)
    // from the street's pixels to the photo's inside the lens, for the line of the fix
    lens.current?.style.setProperty('--lens-shift', `${(at.x - g.x) * ZOOM - at.x}px`)
  }, [])

  const sense = React.useCallback((dt: number) => {
    const L = live.current
    const { at, g, state } = L
    let any = Infinity // to the nearest clue
    let hit: Clue | undefined // the one still to find that the light is on, unless it only passes on its way home
    for (const c of CLUES) {
      const d = far(c, at, g)
      any = Math.min(any, d)
      if (d <= NEAR && !L.home && !state.found.includes(c.id)) hit = c
    }
    // the ring is the highlighter near a clue, and plain white once the clues are gone
    const near = state.fix === 'no' ? Math.max(0, Math.min(1, 1.35 - any / 170)) : 0
    lens.current?.style.setProperty('--lens', `color-mix(in oklab, var(--highlight) ${(near * 100).toFixed(0)}%, var(--ink-1))`)
    L.dwell = hit ? L.dwell + dt : 0
    if (hit && L.dwell > 150) {
      L.dwell = 0
      dispatch({ type: 'find', id: hit.id })
      setSaid(`${hit.said}. How close you are: ${GUESS[state.found.length + 1]}`)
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
  // the ring follows the game too, not only the light
  React.useEffect(() => sense(0), [sense, state.fix, state.round])

  const placed = React.useRef({ w: 0, g }) // the width it was placed for, and where everything lay
  React.useLayoutEffect(() => {
    if (!size.w) return
    const L = live.current
    const was = placed.current
    placed.current = { w: size.w, g }
    if (was.w !== size.w) {
      const spot = was.w ? moved(L.to, was.g, g) : g.rest
      L.at = { x: g.x + spot[0] * g.s, y: g.y + spot[1] * g.s }
      L.to = { ...L.at }
      L.home = spot === g.rest
      run()
    }
    draw()
  }, [size, g, draw, run])

  const send = React.useCallback(
    (to: Spot, speed: number, home = false) => {
      const L = live.current
      Object.assign(L, { to, speed, home })
      if (reduced) L.at = { ...to }
      run()
    },
    [reduced, run],
  )
  // to a place in the photo
  const goTo = React.useCallback(
    (spot: number[]) => {
      const { g } = live.current
      send({ x: g.x + spot[0] * g.s, y: g.y + spot[1] * g.s }, 0.055, spot === g.rest)
    },
    [send],
  )

  React.useEffect(() => {
    const el = root.current
    if (!el) return
    // on screen: it fills at least half of the window, or four fifths of it show in a window too tall to half fill
    const io = new IntersectionObserver(([e]) => setOnScreen(e.intersectionRect.height >= window.innerHeight / 2 || e.intersectionRatio >= 0.8), {
      threshold: [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
    })
    io.observe(el)
    return () => io.disconnect()
  }, [])

  // until someone takes the light, it walks from clue to clue by itself
  const taken = React.useRef(false)
  const next = CLUES.find((c) => !state.found.includes(c.id))
  React.useEffect(() => {
    if (!onScreen || reduced || !next || taken.current) return
    const t = window.setTimeout(() => !taken.current && goTo(next.aim), next === CLUES[0] ? START : WALK)
    return () => window.clearTimeout(t)
  }, [onScreen, reduced, next, goTo])

  // with all three found the address stands for a moment, then the fix comes by itself
  React.useEffect(() => {
    if (!all || !onScreen || fixed) return
    const crossing = state.fix === 'crossing'
    const t = window.setTimeout(
      () => {
        dispatch({ type: 'fix', to: crossing ? 'done' : 'crossing' })
        if (crossing) setSaid(`The signs and the number now show stand-ins. How close you are: ${GUESS[0]}`)
      },
      crossing ? (reduced ? 50 : FIX) : STAND,
    )
    return () => window.clearTimeout(t)
  }, [all, onScreen, fixed, state.fix, reduced])

  const [light] = React.useState(grip)
  const follow = (e: React.PointerEvent) => {
    const el = root.current
    if (!el) return
    const b = el.getBoundingClientRect()
    const mouse = e.pointerType === 'mouse'
    const at = { x: e.clientX - b.left, y: e.clientY - b.top }
    const does = light(e, () => {
      if (mouse || e.type === 'pointerdown') return !!(e.target as Element).closest('[data-still]')
      // A finger leaves the light behind, so there its whole ring keeps off the words, unless it stands on a clue. A
      // finger that is taken away doesn't say where it was.
      const { x, y } = e.type === 'pointerup' ? at : live.current.to
      if (CLUES.some((c) => far(c, { x, y }, g) <= NEAR)) return false
      const ring = [...el.querySelectorAll('[data-still] :is(h2, p, dl, a, button)')].some((words) => {
        const w = words.getBoundingClientRect()
        return away(x + b.left, y + b.top, [w.left, w.top, w.right, w.bottom]) < g.r
      })
      return ring || away(x, y, [0, 0, b.width, b.height]) > 0
    })
    if (does === 'rest') return goTo(g.rest)
    if (!does) return
    taken.current = true
    send(at, mouse ? 0.26 : 0.2)
  }

  // The buttons change as the game goes on. If the one in use goes away, the keyboard's focus is
  // handed to the next one, unless it has moved on by itself.
  const actions = React.useRef<HTMLDivElement>(null)
  const handOver = React.useRef(false)
  React.useLayoutEffect(() => {
    if (!handOver.current || (all && !fixed)) return
    handOver.current = false
    if (document.activeElement === document.body) actions.current?.querySelector<HTMLElement>('a, button')?.focus({ preventScroll: true })
  }, [all, fixed])

  const showMe = () => {
    if (!next || !root.current) return
    taken.current = true
    handOver.current = true
    // on a small screen the photo may have scrolled away above the button
    const y = root.current.getBoundingClientRect().top + g.y + next.aim[1] * g.s
    if (y < 140 || y > window.innerHeight - 60) root.current.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' })
    goTo(next.aim)
  }
  const again = () => {
    handOver.current = true
    dispatch({ type: 'again' })
    setSaid('')
    goTo(g.rest)
  }
  // a clue is as dark as the street until it is found; the number is only fully lit under the porch light
  const look = (id: PorchClue): React.CSSProperties => ({
    filter: !state.found.includes(id)
      ? id === 'door'
        ? 'brightness(0.2) saturate(0.35)'
        : 'brightness(0.17) saturate(0.6)'
      : id === 'door' && !(level === 3)
        ? 'brightness(0.62) saturate(0.5)'
        : 'brightness(1.16) saturate(1.05)',
    transition: 'filter 420ms var(--ease)',
  })
  const horizon = g.y + 566 * g.s
  const [line, then] = fixed
    ? ['Same photo, new signs.', 'Look again: they lead nowhere.']
    : all
      ? ['That’s the full address.', 'Now watch the fix.']
      : ['Three things here give the address away.', 'Find them with the light.']

  return (
    <section
      ref={root}
      id="game"
      aria-labelledby="ai-title"
      data-nav-dark
      data-fix={state.fix}
      onPointerMove={follow}
      onPointerDown={follow}
      onPointerUp={follow}
      onPointerCancel={follow}
      onPointerLeave={follow}
      className="night scheme-night relative isolate flex touch-pan-y select-none flex-col justify-end overflow-hidden bg-[#04080f] md:cursor-none"
      style={{ height: g.h, '--hz': `${horizon}px`, '--fix': `${FIX}ms`, '--night-w': `${size.w}px` } as React.CSSProperties}
    >
      {/* the sky, three of them, the warmer ones fading in over the cold one */}
      <div aria-hidden className="grain absolute inset-0 -z-10 [--grain:0.2]">
        <div className="night-sky absolute inset-0" data-sky="cold" />
        <div className="night-sky absolute inset-0" data-sky="warm" style={{ opacity: level === 1 ? 1 : 0 }} />
        <div key={state.round} className="night-sky night-ahead absolute inset-0" data-sky="hot" style={{ opacity: state.found.length >= 2 ? 1 : 0 }} />
      </div>
      {size.w ? (
        <>
          <div aria-hidden className="pointer-events-none absolute inset-x-0 mx-auto flex w-full max-w-[1344px] flex-col gap-2 px-6 md:gap-3 md:px-12" style={{ top: g.top }}>
            <p className="text-lead font-medium leading-6 text-white">How close you are</p>
            <div style={{ fontSize: g.font }}>
              <BigWord text={GUESS[level]} hang={level ? '-0.012em' : '-0.07em'} />
            </div>
          </div>
          <div aria-hidden className="pointer-events-none absolute inset-0">
            <Scene g={g}>
              <img src={streetNight} alt="" loading="lazy" draggable={false} className="absolute max-w-none" style={{ left: -1500, top: -220, width: 3068, height: 1372 }} />
            </Scene>
            {/* the porch light, on for as long as the guess is the door */}
            <div className="night-ahead absolute inset-0">
              <Scene g={g}>
                <img
                  key={state.round}
                  src={streetLight}
                  alt=""
                  loading="lazy"
                  draggable={false}
                  className="absolute max-w-none"
                  style={{ left: 443, top: 425, width: 637, height: 380, opacity: all ? 1 : 0, transition: 'opacity 700ms var(--ease)' }}
                />
              </Scene>
            </div>
            <Scene g={g}>
              <PorchSigns look={look} />
            </Scene>
            {/* the fix: a line from left to right, with the stand-ins behind it */}
            <div className="night-behind absolute inset-0">
              <Scene g={g}>
                <PorchSigns fixed look={look} />
              </Scene>
            </div>
            <span className="night-line absolute inset-y-0 w-0.5 -translate-x-1/2 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.18)]" />
          </div>
          {g.phone ? (
            // the ground goes on below the photo, and darkens under the words
            <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 bg-[linear-gradient(180deg,transparent,#04080f_5rem)]" style={{ top: g.y + 600 * g.s }} />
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
            style={{ '--lens-k': g.s * ZOOM } as React.CSSProperties}
            over={<span className="absolute inset-0 rounded-full shadow-[inset_0_0_0_4px_var(--lens,var(--ink-1)),inset_0_0_0_5px_rgb(4_8_15/0.5)]" />}
          >
            <img src={porch.photo!.original} alt="" loading="lazy" draggable={false} className="porch-edge absolute inset-0 size-full max-w-none" />
            <div className="night-behind-lens absolute inset-0">
              <img src={porch.photo!.fixed} alt="" loading="lazy" draggable={false} className="porch-edge absolute inset-0 size-full max-w-none" />
            </div>
          </Light>
        </>
      ) : null}

      <div className="pointer-events-none relative z-10 w-full max-w-[1344px] self-center px-6 pb-8 md:px-12 md:pb-12" style={g.phone ? { paddingTop: g.y + 670 * g.s } : undefined}>
        <div data-still className="pointer-events-auto flex max-w-[27rem] cursor-auto flex-col items-start gap-4 md:gap-5">
          <div className="flex flex-col gap-2">
            <h2 id="ai-title" className="w-fit text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-white md:text-section md:leading-[44px]">
              You be the AI
            </h2>
            <p className="min-h-[2lh] text-lead text-dusk-ink">
              {/* a sentence to a line where there is room for it */}
              <span className="md:block">{line} </span>
              <span className="md:block">{then}</span>
            </p>
          </div>
          <Address found={state.found} fixed={fixed} />
          <div ref={actions} className="flex min-h-11 flex-wrap items-center gap-x-6 gap-y-3">
            {fixed ? (
              <>
                <Button asChild>
                  <Link href="/check">Fix a photo</Link>
                </Button>
                <button type="button" onClick={again} className="rounded-sm text-body font-medium text-white transition-colors duration-[var(--dur-press)] hover:text-dusk-ink">
                  Play again
                </button>
              </>
            ) : all ? null : (
              <Button variant="secondary" onClick={showMe}>
                Show me
              </Button>
            )}
          </div>
          <p role="status" className="sr-only">
            {said}
          </p>
        </div>
      </div>
    </section>
  )
}

/* A box in the photo's own pixels, laid over the street. */
function Scene({ g, children }: { g: ReturnType<typeof layout>; children: React.ReactNode }) {
  return (
    <div className="absolute left-0 top-0 origin-top-left" style={{ width: PORCH.w, height: PORCH.h, transform: `translate(${g.x}px, ${g.y}px) scale(${g.s})` }}>
      {children}
    </div>
  )
}

type LightProps = { innerRef: React.Ref<HTMLDivElement>; size: number; className?: string; style?: React.CSSProperties; children: React.ReactNode; over?: React.ReactNode }
const Light = React.forwardRef<HTMLDivElement, LightProps>(
  function Light({ innerRef, size, className, style, children, over }, ref) {
    return (
      <div ref={ref} aria-hidden className={cn('pointer-events-none absolute left-0 top-0 overflow-hidden will-change-transform', className)} style={{ ...style, width: size, height: size }}>
        <div ref={innerRef} className="absolute left-0 top-0 origin-top-left will-change-transform" style={{ width: PORCH.w, height: PORCH.h }}>
          {children}
        </div>
        {over}
      </div>
    )
  },
)

/* The address, piece by piece: what the photo has given away so far. */
function Address({ found, fixed }: { found: PorchClue[]; fixed: boolean }) {
  const order: PorchClue[] = ['door', 'street', 'corner']
  return (
    <dl className="flex w-full gap-3">
      {order.map((id) => {
        const c = CLUES.find((c) => c.id === id)!
        const has = found.includes(id)
        const text = has ? (fixed ? c.to : c.from) : ''
        return (
          <div key={id} className={cn('flex min-w-0 flex-col-reverse gap-1.5', id === 'door' ? 'basis-[4.5rem]' : id === 'street' ? 'grow' : 'basis-[5.5rem]')}>
            <dt className="text-small text-ink-3">{c.slot}</dt>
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
