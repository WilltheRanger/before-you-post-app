import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { BigWord } from '@/components/site/big-word'
import { PORCH, PorchSigns, type PorchClue } from '@/components/site/porch-signs'
import { closing, nearest, wantsLight, type Spot } from '@/lib/light'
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

  The lens shows all of it by day and closer, the word too, so nothing in it is cut off at an edge.

  Until someone takes the light it walks from clue to clue by itself, so the story also reaches people
  who only look, and it goes on with that when the mouse leaves. A mouse has it everywhere but on the
  words, where the arrow is back. A finger pulls it anywhere, or has it come by moving sideways or
  tapping, so the page still scrolls. Its ring turns highlighter yellow near a clue.
  "Show me" sends it to the next one, which is also how it is played with a keyboard.
*/
type Clue = { id: PorchClue; box: [number, number, number, number]; aim: [number, number]; from: string; to: string; slot: string; said: string }
const CLUES: Clue[] = [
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

type State = { found: PorchClue[]; fix: 'no' | 'crossing' | 'done'; round: number }
type Action = { type: 'find'; id: PorchClue } | { type: 'fix'; to: 'crossing' | 'done' } | { type: 'again' }
function reduce(s: State, a: Action): State {
  if (a.type === 'find') return s.found.includes(a.id) ? s : { ...s, found: [...s.found, a.id] }
  if (a.type === 'fix') return { ...s, fix: a.to }
  return { found: [], fix: 'no', round: s.round + 1 }
}

/** How much larger the lens shows the street, and how much wider than the lens its soft light is. */
const ZOOM = 1.55
const POOL = 3.1
/** How close the middle of the light has to come to a clue, in photo pixels: the lens shows all of it by then. */
const REACH = 18
/** How far a mouse moves, in CSS pixels, before it takes the light out of its walk. */
const NUDGE = 6
/** How far beside the light, in CSS pixels, a finger still gets hold of it: fingers are wide. */
const GRIP = 12

/** The street by night, which goes on beside the photo and above it, and the photo cut out the same way: without its sky. */
const STREET = { left: -1500, top: -220, width: 3068, height: 1372 }
const SKYLESS: React.CSSProperties = {
  maskImage: `url(${streetNight})`,
  maskPosition: `${STREET.left}px ${STREET.top}px`,
  maskSize: `${STREET.width}px ${STREET.height}px`,
  maskRepeat: 'no-repeat',
}

/**
 * Where everything goes, from the section's own size. s: CSS pixels per photo pixel; x, y: the photo's
 * corner; rest: where the light waits, in photo pixels, away from the clues and the words.
 */
function layout(w: number, vh: number) {
  if (w < 768) {
    const s = Math.min(0.66, w / 780)
    return { phone: true, s, x: -8, y: 172 * s, h: undefined, r: 58, font: (w - 48) / 5.9, top: 84, rest: [520, 424] }
  }
  const h = Math.min(980, Math.max(720, vh))
  const s = h * 0.00088
  const side = Math.max(24, (w - 1500) / 2)
  const x = Math.max(w * 0.3, w - PORCH.w * s - side)
  // any further right and the house number leaves the screen of an upright tablet; there the light waits above the words
  const edge = w - 790 * s
  return { phone: false, s, x: Math.min(x, edge), y: h * 0.19, h, r: 84, font: Math.min(w * 0.137, h * 0.25), top: 96, rest: x > edge ? [520, 424] : [436, 650] }
}

type Layout = ReturnType<typeof layout>
const NONE: Spot = { x: 0, y: 0 }

export function YouBeTheAI() {
  const root = React.useRef<HTMLElement>(null)
  const words = React.useRef<HTMLDivElement>(null)
  const lens = React.useRef<HTMLDivElement>(null)
  const lensIn = React.useRef<HTMLDivElement>(null)
  const ring = React.useRef<HTMLSpanElement>(null)
  const pool = React.useRef<HTMLDivElement>(null)
  const poolIn = React.useRef<HTMLDivElement>(null)
  const reduced = useReducedMotion()
  const [size, setSize] = React.useState({ w: 0, h: 0, vh: 0 })
  const [state, dispatch] = React.useReducer(reduce, { found: [], fix: 'no', round: 0 })
  const [said, setSaid] = React.useState('')
  const [onScreen, setOnScreen] = React.useState(false)
  const [taken, setTaken] = React.useState(false)
  const g = React.useMemo(() => layout(size.w, size.vh), [size])

  const all = state.found.length === CLUES.length
  const fixed = state.fix === 'done'
  const level = fixed ? 0 : state.found.length

  React.useLayoutEffect(() => {
    const el = root.current
    if (!el) return
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight, vh: window.innerHeight })
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // The light, moved outside React, in the section's own pixels: where it was sent, and the gap still to close.
  const live = React.useRef({
    to: NONE,
    gap: NONE,
    held: false,
    hand: null as Spot | null, // where the hand that has it last was, in the window
    seen: null as Spot | null, // where a mouse was that doesn't have it yet
    showing: false, // on its way because "Show me" was pressed
    laid: null as Layout | null, // the layout its place was worked out for
    raf: 0,
    dwell: 0,
    g,
    state,
  })
  live.current.g = g
  live.current.state = state

  const draw = React.useCallback(() => {
    const { to, gap, g } = live.current
    const x = to.x + gap.x
    const y = to.y + gap.y
    const put = (el: HTMLDivElement | null, inner: HTMLDivElement | null, half: number, zoom: number) => {
      if (!el || !inner) return
      el.style.translate = `${x - half}px ${y - half}px`
      inner.style.transform = `translate3d(${half - x * zoom}px, ${half - y * zoom}px, 0) scale(${zoom})`
    }
    put(lens.current, lensIn.current, g.r, ZOOM)
    put(pool.current, poolIn.current, g.r * POOL, 1)
  }, [])

  /** Looks what the light is on, and says whether that is a clue still to find. */
  const sense = React.useCallback((dt: number) => {
    const L = live.current
    const { to, gap, g, state } = L
    const { clue, away } = nearest({ x: (to.x + gap.x - g.x) / g.s, y: (to.y + gap.y - g.y) / g.s }, CLUES)
    // the ring is the highlighter near a clue, and plain white once the clues are gone
    const near = state.fix === 'no' ? Math.max(0, Math.min(1, 1.35 - away / 170)) : 0
    ring.current?.style.setProperty('--lens', `color-mix(in oklab, var(--highlight) ${(near * 100).toFixed(0)}%, var(--ink-1))`)
    const hit = away <= REACH && !state.found.includes(clue.id) && root.current?.dataset.light !== 'aside'
    L.dwell = hit ? L.dwell + dt : 0
    if (L.dwell > 150) {
      L.dwell = 0
      L.showing = false
      dispatch({ type: 'find', id: clue.id })
      setSaid(`${clue.said}. How close you are: ${GUESS[state.found.length + 1]}`)
    }
    return hit
  }, [])

  const run = React.useCallback(() => {
    const L = live.current
    if (L.raf) return
    let last = performance.now()
    const tick = (now: number) => {
      const dt = Math.max(0, Math.min(120, now - last))
      last = now
      L.gap = closing(L.gap, dt, L.held)
      const there = Math.hypot(L.gap.x, L.gap.y) < 0.2
      if (there) L.gap = NONE
      draw()
      L.raf = sense(dt) || !there ? requestAnimationFrame(tick) : 0
    }
    L.raf = requestAnimationFrame(tick)
  }, [draw, sense])
  React.useEffect(() => () => cancelAnimationFrame(live.current.raf), [])
  // the ring follows the game too, not only the light
  React.useEffect(() => void sense(0), [sense, state.fix, state.round])

  React.useLayoutEffect(() => {
    if (!size.w) return
    const L = live.current
    const was = L.laid
    // at first it waits at its own place; in a window that changes size it stays on the same part of the photo
    const [x, y] = was?.phone === g.phone ? [(L.to.x - was.x) / was.s, (L.to.y - was.y) / was.s] : g.rest
    L.to = { x: g.x + x * g.s, y: g.y + y * g.s }
    L.laid = g
    draw()
  }, [size, g, draw])

  /** Sends the light to a place. `by` is how far the hand that has it moved: that much it goes along with at once. */
  const send = React.useCallback(
    (x: number, y: number, by?: Spot) => {
      const L = live.current
      const own = by ?? NONE
      L.gap = reduced ? NONE : { x: L.to.x + L.gap.x + own.x - x, y: L.to.y + L.gap.y + own.y - y }
      L.to = { x, y }
      L.held = !!by
      run()
    },
    [reduced, run],
  )
  /** In a hand the light is the mouse's arrow ('held'); on the words the arrow is back and the light gone ('aside'). */
  const show = (as: 'held' | 'aside' | 'alone') => root.current?.setAttribute('data-light', as)

  const goTo = React.useCallback(
    ([x, y]: number[]) => {
      const L = live.current
      L.hand = L.seen = null
      show('alone')
      send(L.g.x + x * L.g.s, L.g.y + y * L.g.s)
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

  // while nobody has the light, it walks from clue to clue by itself
  const next = CLUES.find((c) => !state.found.includes(c.id))
  React.useEffect(() => {
    if (!onScreen || reduced || !next || taken) return
    const t = window.setTimeout(() => goTo(next.aim), next === CLUES[0] ? START : WALK)
    return () => window.clearTimeout(t)
  }, [onScreen, reduced, next, taken, goTo])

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

  // A finger that has just come down may be about to scroll the page: it has the light once it shows that it wants it.
  const finger = React.useRef<{ x: number; y: number; at: number; on: boolean; has: boolean } | null>(null)
  const wants = (at: { clientX: number; clientY: number }, now: number) => {
    const f = finger.current
    if (f) f.has ||= wantsLight(at.clientX - f.x, at.clientY - f.y, now - f.at, f.on)
    return !!f?.has
  }
  // pulling the light up or down must not scroll the page as well; Chrome only heeds this on the section itself
  React.useEffect(() => {
    const el = root.current
    const holdPage = (e: TouchEvent) => void (wants(e.touches[0], e.timeStamp) && e.cancelable && e.preventDefault())
    el?.addEventListener('touchmove', holdPage, { passive: false })
    return () => el?.removeEventListener('touchmove', holdPage)
  }, [])

  const letGo = () => {
    finger.current = null
    live.current.hand = null
  }

  /** Whether a place is on the words or in the corner beside them. It takes a little more to leave, or the light would flicker along their edge. */
  const onWords = (x: number, y: number) => {
    const b = words.current!.getBoundingClientRect()
    const more = root.current!.dataset.light === 'aside' ? 24 : 0
    return x < b.right + more && y > b.top - more
  }

  const follow = (e: React.PointerEvent) => {
    const el = root.current
    // a second finger zooms the page
    if (!e.isPrimary && e.type === 'pointerdown') letGo()
    if (!el || !e.isPrimary) return
    const L = live.current
    const aside = onWords(e.clientX, e.clientY)
    const b = el.getBoundingClientRect()
    let x = e.clientX - b.left
    let y = e.clientY - b.top
    const touch = e.pointerType === 'touch'
    if (touch) {
      const f = finger.current
      if (e.type === 'pointerdown') {
        const on = Math.hypot(x - L.to.x - L.gap.x, y - L.to.y - L.gap.y) < L.g.r + GRIP
        finger.current = aside && !on ? null : { x: e.clientX, y: e.clientY, at: e.timeStamp, on, has: false }
        return
      }
      if (e.type === 'pointerup') {
        letGo()
        if (!f || f.has) return
      } else if (wants(e, e.timeStamp)) y -= L.g.r + 10 // above the finger, which would cover what it shows
      else return
      x = Math.max(0, Math.min(b.width, x))
      // not up under the page's header, and on a phone not down over the words
      y = Math.max(L.g.top, Math.min(L.g.phone ? L.g.y + 600 * L.g.s : b.height, y))
    } else if (!L.hand) {
      // on the words, after "Show me" and when the mouse was only nudged, the light goes on by itself
      const from = (L.seen ??= { x: e.clientX, y: e.clientY })
      if (aside || (e.type === 'pointermove' && (L.showing || Math.hypot(e.clientX - from.x, e.clientY - from.y) < NUDGE))) return
    }
    const by = L.hand ? { x: e.clientX - L.hand.x, y: e.clientY - L.hand.y } : NONE
    if (!touch || finger.current) L.hand = { x: e.clientX, y: e.clientY }
    L.showing = false
    setTaken(true)
    show(aside && !touch ? 'aside' : 'held')
    send(x, y, by)
  }
  // the page was scrolled under a mouse that has the light: it comes back to the mouse once the page rests
  React.useEffect(() => {
    let t = 0
    const rested = () => {
      const { hand } = live.current
      const b = root.current?.getBoundingClientRect()
      if (!hand || !b) return
      show(onWords(hand.x, hand.y) ? 'aside' : 'held')
      send(hand.x - b.left, hand.y - b.top, NONE)
    }
    const scrolled = () => {
      window.clearTimeout(t)
      t = window.setTimeout(rested, 90)
    }
    window.addEventListener('scroll', scrolled, { passive: true })
    return () => {
      window.clearTimeout(t)
      window.removeEventListener('scroll', scrolled)
    }
  }, [send])
  // when the mouse goes, the light goes back to its place, and on with its walk
  const leave = (e: React.PointerEvent) => {
    const L = live.current
    L.seen = null
    if (e.pointerType === 'touch' || !L.hand) return
    setTaken(false)
    goTo(L.g.rest)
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
    setTaken(true)
    handOver.current = true
    // on a small screen the photo may have scrolled away above the button
    const y = root.current.getBoundingClientRect().top + g.y + next.aim[1] * g.s
    if (y < 140 || y > window.innerHeight - 60) root.current.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth' })
    goTo(next.aim)
    live.current.showing = true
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
      onPointerLeave={leave}
      onPointerCancel={letGo}
      className="night group/night scheme-night relative isolate flex touch-pan-y touch-pinch-zoom select-none flex-col justify-end overflow-hidden bg-[#04080f] data-[light=held]:cursor-none"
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
          <Answer g={g} level={level} />
          <div aria-hidden className="pointer-events-none absolute inset-0">
            <Scene g={g}>
              <img src={streetNight} alt="" loading="lazy" draggable={false} className="absolute max-w-none" style={STREET} />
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
          {g.phone ? <Ground g={g} /> : null}
          {/* the light: a soft pool of it, then the lens */}
          <Light innerRef={poolIn} ref={pool} r={g.r * POOL} size={size} className="[mask-image:radial-gradient(closest-side,rgb(0_0_0/0.42)_24%,transparent)]">
            <Scene g={g}>
              <img src={streetLit} alt="" loading="lazy" draggable={false} className="porch-edge absolute inset-0 size-full max-w-none" />
            </Scene>
            <LitSigns g={g} />
          </Light>
          <Light
            innerRef={lensIn}
            ref={lens}
            r={g.r}
            size={size}
            className="shadow-[0_0_0_1px_rgb(4_8_15/0.5)]"
            over={
              <span
                ref={ring}
                className="absolute inset-0 rounded-full shadow-[inset_0_0_0_4px_var(--lens,var(--ink-1)),inset_0_0_0_5px_rgb(4_8_15/0.5)]"
              />
            }
          >
            <div className="night-day absolute inset-0" />
            <Scene g={g}>
              <img src={porch.photo!.original} alt="" loading="lazy" draggable={false} className="porch-edge absolute inset-0 size-full max-w-none" />
            </Scene>
            {/* the word stands before the sky and behind the trees, as it does outside */}
            <Answer g={g} level={level} />
            <Scene g={g}>
              <img src={streetNight} alt="" loading="lazy" draggable={false} className="absolute max-w-none" style={STREET} />
              <div className="porch-edge absolute inset-0">
                <img src={porch.photo!.original} alt="" loading="lazy" draggable={false} className="absolute inset-0 size-full max-w-none" style={SKYLESS} />
              </div>
            </Scene>
            <LitSigns g={g} />
            {g.phone ? <Ground g={g} /> : null}
          </Light>
        </>
      ) : null}

      <div className="pointer-events-none relative z-10 w-full max-w-[1344px] self-center px-6 pb-8 md:px-12 md:pb-12" style={g.phone ? { paddingTop: g.y + 670 * g.s } : undefined}>
        <div ref={words} className="pointer-events-auto flex max-w-[27rem] flex-col items-start gap-4 md:gap-5">
          <div className="flex flex-col gap-2">
            <h2 id="ai-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-white md:text-section md:leading-[44px]">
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
function Scene({ g, children }: { g: Layout; children: React.ReactNode }) {
  return (
    <div className="absolute left-0 top-0 origin-top-left" style={{ width: PORCH.w, height: PORCH.h, transform: `translate(${g.x}px, ${g.y}px) scale(${g.s})` }}>
      {children}
    </div>
  )
}

/* The three clues in full light, and their stand-ins once the fix has crossed them. */
function LitSigns({ g }: { g: Layout }) {
  return (
    <>
      <Scene g={g}>
        <PorchSigns />
      </Scene>
      <div className="night-behind absolute inset-0">
        <Scene g={g}>
          <PorchSigns fixed />
        </Scene>
      </div>
    </>
  )
}

/* The answer in the sky: once in the street, and once more in the lens. */
function Answer({ g, level }: { g: Layout; level: number }) {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-0 mx-auto flex w-full max-w-[1344px] flex-col gap-2 px-6 md:gap-3 md:px-12" style={{ top: g.top }}>
      <p className="text-lead font-medium leading-6 text-white">How close you are</p>
      <div style={{ fontSize: g.font }}>
        <BigWord text={GUESS[level]} hang={level ? '-0.012em' : '-0.07em'} />
      </div>
    </div>
  )
}

/* On a phone the ground goes on below the photo, and darkens under the words. */
function Ground({ g }: { g: Layout }) {
  return <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 bg-[linear-gradient(180deg,transparent,#04080f_5rem)]" style={{ top: g.y + 600 * g.s }} />
}

type LightProps = { innerRef: React.Ref<HTMLDivElement>; r: number; size: { w: number; h: number }; className?: string; children: React.ReactNode; over?: React.ReactNode }
/* A round window, and in it the whole section once more, which `draw` keeps in step with where the window is. */
const Light = React.forwardRef<HTMLDivElement, LightProps>(
  function Light({ innerRef, r, size, className, children, over }, ref) {
    return (
      <div
        ref={ref}
        aria-hidden
        className={cn(
          'pointer-events-none absolute left-0 top-0 overflow-hidden rounded-full transition-[opacity,scale] duration-[var(--dur-press)] ease-[var(--ease)] will-change-[translate,scale,opacity]',
          'group-data-[light=aside]/night:scale-75 group-data-[light=aside]/night:opacity-0',
          className,
        )}
        style={{ width: r * 2, height: r * 2 }}
      >
        <div ref={innerRef} className="absolute left-0 top-0 origin-top-left will-change-transform" style={{ width: size.w, height: size.h }}>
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
