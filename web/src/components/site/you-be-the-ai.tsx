import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { BigWord } from '@/components/site/big-word'
import { PORCH, PorchSigns, type PorchClue } from '@/components/site/porch-signs'
import { along, closing, lowest, nearest, round, SLIP, wantsLight, type Spot } from '@/lib/light'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import streetNight from '@/assets/photos/night/street-night.webp'
import streetDay from '@/assets/photos/night/street-day.webp'
import streetRound from '@/assets/photos/night/street-round.webp'
import skyDay from '@/assets/photos/night/sky-day.webp'
import streetLight from '@/assets/photos/night/street-light.webp'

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
  who only look, and it goes on with that when the mouse leaves. A mouse has it wherever it doesn't touch
  the words; there the arrow is back. A finger pulls it anywhere above them, or has it come by moving
  sideways or tapping, so the page still scrolls. Its ring turns highlighter yellow near a clue.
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
/** How tall the strip above the page's header is, in CSS pixels: a mouse there is on its way out of the window, or in. */
const EDGE = 12
/** How far beside the light, in CSS pixels, a finger still gets hold of it: fingers are wide. */
const GRIP = 12
/** How far clear of the words, in CSS pixels, a light that went out there has to be to come back, or it would flicker along their edge. */
const CLEAR = 12
/** How fast it goes up beside the words on its way round them, in CSS pixels a ms. */
const RISE = 0.9

/** The street goes on beside the photo and above it, by night, and by day inside the lens, which never sees its foot. */
const STREET = { left: -1500, top: -220, width: 3068 }
const NIGHT = { src: streetNight, height: 1372 }
const DAY = { src: streetRound, height: 1148 }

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
  // any further right and the house number leaves the screen of an upright tablet
  const x = Math.min(Math.max(w * 0.3, w - PORCH.w * s - side), w - 790 * s)
  // it waits beside the words, or above them where the window is too narrow for that
  const rest = x + 436 * s - 84 > 520 ? [436, 650] : [520, 424]
  return { phone: false, s, x, y: h * 0.19, h, r: 84, font: Math.min(w * 0.137, h * 0.25), top: 96, rest }
}

type Layout = ReturnType<typeof layout>
/** Whether the window is wider than the picture of the street. */
const beyond = ({ x, s }: Layout, w: number) => x + STREET.left * s > 0 || x + (STREET.left + STREET.width) * s < w
const NONE: Spot = { x: 0, y: 0 }
/** A place in the section as one in the photo, and back. */
const inPhoto = ({ x, y }: Spot, g: Layout): Spot => ({ x: (x - g.x) / g.s, y: (y - g.y) / g.s })
const onPage = ({ x, y }: Spot, g: Layout): Spot => ({ x: g.x + x * g.s, y: g.y + y * g.s })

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
  const [street, setStreet] = React.useState(false) // whether its picture has loaded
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
    ro.observe(words.current!) // they grow with the browser's font size, and the light stays off them
    // not on a tablet, whose address bar comes and goes while the page scrolls
    const desk = window.matchMedia('(pointer: fine)').matches
    if (desk) window.addEventListener('resize', measure)
    return () => {
      ro.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [])

  // The light, moved outside React, in the section's own pixels: where it was sent, and the gap still to close.
  const live = React.useRef({
    to: NONE,
    gap: NONE,
    at: 'rest' as 'rest' | Clue | null, // what it was sent to, if not to a hand
    held: false,
    round: true, // on its way it goes round the words
    hand: null as Spot | null, // where the hand that has it is, in the window
    on: NONE, // and in the section, when it last moved the light
    seen: null as Spot | null, // where a mouse was that doesn't have it yet
    showing: false, // on its way because "Show me" was pressed
    slid: -Infinity, // when the page last moved
    spot: NONE, // where it was sent, in the photo: that stays when the window changes size
    phone: undefined as boolean | undefined, // which of the two layouts that was in
    raf: 0,
    dwell: 0,
    g,
    state,
  })
  live.current.g = g
  live.current.state = state

  /** How far down the light can be at x, in the section's pixels, before its ring touches the words, or comes as near to them as `clear`. */
  const low = (x: number, clear = 0) => {
    const b = root.current!.getBoundingClientRect()
    const boxes = [...words.current!.querySelectorAll('h2, p > span, dl, a, button')].flatMap((el) => [...el.getClientRects()])
    return lowest(x + b.left, live.current.g.r + clear, boxes) - b.top
  }
  const clueAt = (at: Spot) => nearest(inPhoto(at, live.current.g), CLUES)
  /** Whether it has to go out at a place, or stay out, for the words. A clue there comes first: it stays on for one, and comes back for one still to be found. */
  const onWords = ({ x, y }: Spot, out = false) => {
    if (y <= low(x, out ? CLEAR : 0)) return false
    const { clue, away } = clueAt({ x, y })
    return away > REACH || (out && live.current.state.found.includes(clue.id))
  }
  /** The place, or one above it that is off the words. For a clue still to be found it goes down to the top of that. */
  const above = ({ x, y }: Spot): Spot => {
    const { g, state } = live.current
    const { clue, away } = clueAt({ x, y })
    const top = away <= REACH && !state.found.includes(clue.id) ? g.y + clue.box[1] * g.s : -Infinity
    return { x, y: Math.min(y, Math.max(low(x), top)) }
  }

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
    const { to, gap, state } = L
    const { clue, away } = clueAt({ x: to.x + gap.x, y: to.y + gap.y })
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
      const was = L.gap
      L.gap = closing(was, dt, L.held)
      if (L.round) L.gap = round(was, L.gap, low(L.to.x + L.gap.x) - L.to.y, RISE * dt)
      const there = Math.hypot(L.gap.x, L.gap.y) < 0.2
      if (there) L.gap = NONE
      draw()
      L.raf = sense(dt) || !there ? requestAnimationFrame(tick) : 0
      if (!L.raf) L.showing = false
    }
    L.raf = requestAnimationFrame(tick)
  }, [draw, sense])
  React.useEffect(
    () => () => {
      cancelAnimationFrame(live.current.raf)
      live.current.raf = 0
    },
    [],
  )
  // the ring follows the game too, not only the light
  React.useEffect(() => void sense(0), [sense, state.fix, state.round])

  /** Its resting place, or where it finds a clue: in a low window that is a little higher than the clue, off the words. */
  const place = React.useCallback((at: 'rest' | Clue): Spot => {
    const { g } = live.current
    const [x, y] = at === 'rest' ? g.rest : at.aim
    return above(onPage({ x, y }, g))
  }, [])

  /** Sends the light to a place. `by` is how far the hand that has it moved it: that much it goes along with at once. */
  const send = React.useCallback(
    (x: number, y: number, by?: Spot) => {
      const L = live.current
      const was = { x: L.to.x + L.gap.x - x, y: L.to.y + L.gap.y - y }
      const own = by ?? NONE
      L.gap = reduced ? NONE : { x: was.x + own.x, y: was.y + own.y }
      L.to = { x, y }
      L.spot = inPhoto(L.to, L.g)
      L.held = !!by
      L.round = y <= low(x) + 0.1
      // a hand can have moved it over the words
      if (by && L.round && !reduced) L.gap = round(was, L.gap, low(x + L.gap.x) - y, RISE * 16)
      run()
    },
    [reduced, run],
  )
  /** Has it go to where a hand holds it now, along with the hand. What is left of the way, as when the words push it up, closes like any gap. */
  const carry = React.useCallback(
    ({ x, y }: Spot, hand: Spot) => {
      const L = live.current
      const b = root.current!.getBoundingClientRect()
      const on = { x: hand.x - b.left, y: hand.y - b.top }
      const by = L.hand ? { x: along(x - L.to.x, on.x - L.on.x), y: along(y - L.to.y, on.y - L.on.y) } : NONE
      L.hand = hand
      L.on = on
      send(x, y, by)
    },
    [send],
  )
  /** In a mouse's hand the light is its arrow ('held'); on the words the arrow is back and the light gone ('aside'). */
  const show = (as: 'held' | 'aside' | 'alone') => root.current?.setAttribute('data-light', as)
  /** The mouse has the light, until it would touch the words: there it goes out where it is, and later comes back at the mouse. */
  const hold = React.useCallback(
    (mouse: Spot) => {
      const L = live.current
      const b = root.current!.getBoundingClientRect()
      const at = { x: mouse.x - b.left, y: mouse.y - b.top }
      const out = root.current!.dataset.light === 'aside'
      if (onWords(at, out)) {
        L.hand = mouse
        return show('aside')
      }
      show('held')
      if (out) L.hand = null
      carry(above(at), mouse)
      if (out) L.gap = NONE
    },
    [carry],
  )

  React.useLayoutEffect(() => {
    if (!size.w) return
    const L = live.current
    // in a window that changes size it stays where it was sent, with the mouse, or on the same part of the photo, within the window
    const on = onPage(L.spot, g)
    L.to = L.at || L.phone !== g.phone ? place((L.at ??= 'rest')) : above({ x: Math.max(0, Math.min(size.w, on.x)), y: on.y })
    L.phone = g.phone
    if (L.hand && !finger.current) hold(L.hand)
    draw()
  }, [size, g, draw, place, hold])

  const goTo = React.useCallback(
    (at: 'rest' | Clue) => {
      const L = live.current
      // gone on the words, all of it, it comes back at its resting place
      if (root.current?.dataset.light === 'aside') {
        for (const el of [lens.current, pool.current]) el?.getAnimations().forEach((fade) => fade.finish())
        ;[L.to, L.gap] = [place('rest'), NONE]
      }
      L.hand = L.seen = null
      L.at = at
      show('alone')
      const { x, y } = place(at)
      send(x, y)
    },
    [place, send],
  )

  React.useEffect(() => {
    const el = root.current
    if (!el) return
    // on screen: it fills at least half of the window, or four fifths of it show in a window too tall to half fill
    const io = new IntersectionObserver(
      (seen) => {
        const e = seen[seen.length - 1]
        setOnScreen(e.intersectionRect.height >= window.innerHeight / 2 || e.intersectionRatio >= 0.8)
      },
      { threshold: [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8] },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])

  // while nobody has the light, it walks from clue to clue by itself, but not from under a finger that lies on it
  const next = CLUES.find((c) => !state.found.includes(c.id))
  React.useEffect(() => {
    if (!onScreen || !street || reduced || !next || taken) return
    const t = window.setInterval(() => finger.current?.on || goTo(next), next === CLUES[0] ? START : WALK)
    return () => window.clearInterval(t)
  }, [onScreen, street, reduced, next, taken, goTo])

  // with all three found the address stands for a moment, then the fix comes by itself; once it crosses, it also arrives
  const crossing = state.fix === 'crossing'
  const playing = onScreen || crossing
  React.useEffect(() => {
    if (!all || !playing || fixed) return
    const t = window.setTimeout(
      () => {
        if (crossing) pass()
        dispatch({ type: 'fix', to: crossing ? 'done' : 'crossing' })
        if (crossing) setSaid(`The signs and the number now show stand-ins. How close you are: ${GUESS[0]}`)
      },
      crossing ? (reduced ? 50 : FIX) : STAND,
    )
    return () => window.clearTimeout(t)
  }, [all, playing, fixed, crossing, reduced])

  // A finger that has just come down may be about to scroll the page: it has the light once it shows that it wants it.
  // Until it has gone further than a tap that rolls, the light stays where it is.
  const finger = React.useRef<{ x: number; y: number; at: number; on: boolean; has: boolean; far: boolean } | null>(null)
  const wants = (at: { clientX: number; clientY: number }, now: number) => {
    const f = finger.current
    if (!f) return false
    const [dx, dy] = [at.clientX - f.x, at.clientY - f.y]
    f.has ||= wantsLight(dx, dy, now - f.at, f.on, root.current?.hasAttribute('data-zoomed'))
    f.far ||= Math.hypot(dx, dy) > SLIP
    return f.has
  }
  // pulling the light up or down must not scroll the page as well; Chrome only heeds this on the section itself
  React.useEffect(() => {
    const el = root.current
    const holdPage = (e: TouchEvent) => void (wants(e.touches[0], e.timeStamp) && e.cancelable && e.preventDefault())
    el?.addEventListener('touchmove', holdPage, { passive: false })
    // zoomed in, a finger has to be able to push the page sideways too
    const view = window.visualViewport
    const zoom = () => el?.toggleAttribute('data-zoomed', !!view && view.scale > 1.01)
    zoom()
    view?.addEventListener('resize', zoom)
    view?.addEventListener('scroll', letGo) // it is pushed about under the mouse
    return () => {
      el?.removeEventListener('touchmove', holdPage)
      view?.removeEventListener('resize', zoom)
      view?.removeEventListener('scroll', letGo)
    }
  }, [])

  /** Nobody has the light any more, and the mouse has its arrow back until it moves. */
  const letGo = () => {
    finger.current = null
    live.current.hand = null
    if (root.current?.dataset.light === 'held') show('alone')
  }

  const take = () => {
    live.current.at = null
    live.current.showing = false
    setTaken(true)
  }

  const follow = (e: React.PointerEvent) => {
    const el = root.current
    // a second finger zooms the page
    if (!e.isPrimary && e.type === 'pointerdown') letGo()
    if (!el || !e.isPrimary) return
    const L = live.current
    const at = { x: e.clientX, y: e.clientY }
    const b = el.getBoundingClientRect()
    let x = at.x - b.left
    let y = at.y - b.top
    if (e.pointerType === 'mouse') {
      if (!L.hand) {
        // on the words, above the header, after "Show me" and when the mouse was only nudged, the light goes on by itself
        const from = (L.seen ??= at)
        if (L.showing || at.y < EDGE || (e.type === 'pointermove' && Math.hypot(at.x - from.x, at.y - from.y) < NUDGE) || onWords({ x, y })) return
      }
      take()
      return hold(at)
    }
    // a finger, or a pen
    if (e.type === 'pointerdown') {
      letGo()
      const on = el.dataset.light !== 'aside' && Math.hypot(x - L.to.x - L.gap.x, y - L.to.y - L.gap.y) < L.g.r + GRIP
      // one that comes down on a page that is still gliding only stops it, which is no tap
      const far = e.timeStamp - L.slid < 100
      if (on || !words.current!.contains(e.target as Node)) finger.current = { ...at, at: e.timeStamp, on, has: false, far }
      return
    }
    const f = finger.current
    const up = e.type === 'pointerup'
    // lifted without having gone far, it has tapped. The second of two quick taps on "Show me" can miss the button, when the first has scrolled the page
    if (up ? f && !f.far && !L.showing : wants(e, e.timeStamp) && f?.far) {
      take()
      show('alone')
      x = Math.max(0, Math.min(b.width, x))
      if (!up) y -= L.g.r + 10 // above a finger that pulls it, which would cover what it shows
      // not up under the page's header, and not down over the words
      carry(above({ x, y: Math.min(b.height, Math.max(L.g.top - Math.min(0, b.top), y)) }), at)
    }
    if (up) letGo()
  }
  // while the page scrolls under a mouse that has the light, it stays with the mouse
  React.useEffect(() => {
    const scrolled = (e: Event) => {
      const L = live.current
      L.slid = e.timeStamp
      if (L.hand && root.current && !finger.current) hold(L.hand)
    }
    window.addEventListener('scroll', scrolled, { passive: true })
    return () => window.removeEventListener('scroll', scrolled)
  }, [hold])
  // when the mouse goes, the light goes back to its place, and on with its walk
  const leave = (e: React.PointerEvent) => {
    if (e.pointerType !== 'mouse' || !root.current) return // "Fix a photo" takes the section away under the mouse
    live.current.seen = null
    setTaken(false)
    if (root.current.dataset.light !== 'alone') goTo('rest')
  }

  // The buttons change as the game goes on. If the one in use goes away, the keyboard's focus is
  // handed to the next one, unless it has moved on by itself.
  const actions = React.useRef<HTMLDivElement>(null)
  const handOver = React.useRef(false)
  const pass = () => (handOver.current = !!actions.current?.contains(document.activeElement))
  React.useLayoutEffect(() => {
    if (!handOver.current || (all && !fixed)) return
    handOver.current = false
    if (document.activeElement === document.body) actions.current?.querySelector<HTMLElement>('a, button')?.focus({ preventScroll: true })
  }, [all, fixed])

  const showMe = () => {
    if (!next || !root.current) return
    setTaken(true)
    goTo(next)
    live.current.showing = true
    // on a small screen the photo may have scrolled away above the button: all of the section comes back, or as much as shows the clue
    const b = root.current.getBoundingClientRect()
    // zoomed in, only a part of the window is on the screen
    const { offsetTop, height } = window.visualViewport ?? { offsetTop: 0, height: window.innerHeight }
    const top = b.top - offsetTop
    const y = top + live.current.to.y
    const off = Math.min(0, y - 180) + Math.max(0, y + g.r + 16 - height)
    if (off) window.scrollBy({ top: b.height > height ? off : top, behavior: reduced ? 'auto' : 'smooth' })
  }
  const again = () => {
    pass()
    dispatch({ type: 'again' })
    setSaid('')
    goTo('rest')
    live.current.gap = NONE // on its way there it could find something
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
      className="night group/night scheme-night relative isolate flex touch-pan-y touch-pinch-zoom select-none flex-col justify-end overflow-hidden bg-[#04080f] data-zoomed:touch-manipulation data-[light=held]:cursor-none"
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
              <Street {...NIGHT} on={beyond(g, size.w)} onLoad={() => setStreet(true)} onError={() => setStreet(true)} />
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
              <Street {...DAY} on={beyond(g, size.w)} />
              <img src={streetDay} alt="" loading="lazy" draggable={false} className="absolute inset-0 size-full max-w-none" />
            </Scene>
            <LitSigns g={g} />
          </Light>
          <Light
            innerRef={lensIn}
            ref={lens}
            r={g.r}
            size={size}
            className="[clip-path:circle(50%)]"
            over={
              <span
                ref={ring}
                className="absolute inset-0 rounded-full forced-color-adjust-none shadow-[inset_0_0_0_1px_rgb(4_8_15/0.5),inset_0_0_0_5px_var(--lens,var(--ink-1)),inset_0_0_0_6px_rgb(4_8_15/0.5)]"
              />
            }
          >
            <div className="night-day absolute inset-0" />
            <Scene g={g}>
              <img src={skyDay} alt="" loading="lazy" draggable={false} className="absolute left-0 top-0 max-w-none" style={{ width: PORCH.w, height: 656 }} />
            </Scene>
            {/* the word stands before the sky and behind the trees, as it does outside */}
            <Answer g={g} level={level} />
            <Scene g={g}>
              <Street {...DAY} on={beyond(g, size.w)} />
              <img src={streetDay} alt="" loading="lazy" draggable={false} className="absolute inset-0 size-full max-w-none" />
            </Scene>
            <LitSigns g={g} />
          </Light>
        </>
      ) : null}

      <div className="pointer-events-none relative z-10 w-full max-w-[1344px] self-center px-6 pb-8 md:px-12 md:pb-12" style={g.phone ? { paddingTop: g.y + 670 * g.s } : undefined}>
        <div ref={words} className="pointer-events-auto flex max-w-[27rem] flex-col items-start gap-4 md:gap-5">
          <div className="flex flex-col gap-2">
            <h2 id="ai-title" className="w-fit text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-white md:text-section md:leading-[44px]">
              You be the AI
            </h2>
            {/* in a narrow window its end lies on the sky, which turns orange */}
            <p className="min-h-[2lh] text-lead text-dusk-ink [text-shadow:0_0_2px_#04080f,0_0_8px_#04080f,0_0_14px_#04080f] max-[360px]:min-h-[3lh]">
              {/* a sentence to a line where there is room for it */}
              <span className="md:block md:w-fit">{line} </span>
              <span className="md:block md:w-fit">{then}</span>
            </p>
          </div>
          <Address found={state.found} fixed={fixed} />
          <div ref={actions} className="flex min-h-11 flex-wrap items-center gap-x-6 gap-y-3">
            {fixed ? (
              <>
                <Button asChild className="animate-[hear-late_1ms_700ms_backwards]">
                  {/* it has the keyboard's focus at once, and hears a key no sooner than a press */}
                  <Link href="/check" onClick={(e) => getComputedStyle(e.currentTarget).pointerEvents === 'none' && e.preventDefault()}>
                    Fix a photo
                  </Link>
                </Button>
                <button type="button" onClick={again} className="animate-[hear-late_1ms_700ms_backwards] rounded-sm text-body font-medium text-white transition-colors duration-[var(--dur-press)] hover:text-dusk-ink">
                  Play again
                </button>
              </>
            ) : (
              // while the fix comes there is nothing to press, but the keyboard's focus stays here
              <Button variant="secondary" onClick={showMe} aria-disabled={all} className="aria-disabled:pointer-events-none aria-disabled:opacity-0 aria-disabled:focus-visible:opacity-50">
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

/* The street round the photo. In a very wide window it goes `on`, mirrored, past both of its ends. */
function Street({ on, height, ...img }: { on: boolean; height: number } & Omit<React.ComponentProps<'img'>, 'height'>) {
  const { left, width } = STREET
  return (
    <>
      {on ? [-1, 1].map((side) => <img key={side} {...img} alt="" loading="lazy" draggable={false} className="absolute max-w-none -scale-x-100" style={{ ...STREET, height, left: left + side * (width - 2) }} />) : null}
      <img {...img} alt="" loading="lazy" draggable={false} className="absolute max-w-none" style={{ ...STREET, height }} />
    </>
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
/*
  A window, and in it the whole section once more, which `draw` keeps in step with where the window is.
  Not made round with rounded corners: Firefox would cut every picture in it anew in each frame.
*/
const Light = React.forwardRef<HTMLDivElement, LightProps>(
  function Light({ innerRef, r, size, className, children, over }, ref) {
    return (
      <div
        ref={ref}
        aria-hidden
        className={cn(
          'pointer-events-none absolute left-0 top-0 overflow-hidden transition-[opacity,scale] duration-[var(--dur-press)] ease-[var(--ease)] will-change-[translate,scale,opacity]',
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
