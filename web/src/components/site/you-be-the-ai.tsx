import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { BigWord } from '@/components/site/big-word'
import { getSample } from '@/lib/samples'
import { LEVELS, clueAt, corners, left, level, nothingAt, score, tells, warmth, won as isWon, type Box, type GameClue, type Level } from '@/lib/find-it'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  "You be the AI": a game with one goal, to find where a photo was taken. You tap what gives the place
  away; each clue says what it tells, and the big word says how close you are, in orange once it is close.
  The house number and its street together are the front door, so two good taps can win. Then, by itself, the
  photo moves in on each clue and swaps it, and every swap takes the word a step back (the owner, Dec 24:
  people should see the swap before they scroll on). The same taps on the fixed photo lead nowhere. "Next
  photo" goes on to a boarding pass, where the goal is a stranger's booking.

  The photo is a plain, bright photo, because looking at it is the game, and the ground is plain navy. A
  mouse gets a lens whose ring turns highlighter yellow near a clue; a finger just taps. If nobody does
  anything for a while, the first clue is found for them, to show how it goes, and the rest is left to them.

  The rules and every line about a clue are in lib/find-it.ts.
*/
type Photo = { original: string; fixed: string }
const photoOf = (l: Level): Photo => getSample(l.id).photo!
/** Where a phone looks: how much larger than its frame the photo is, and which of its pixels is in the corner. */
const PHONE = { porch: '[--z:1] [--left:0] [--top:90]', pass: '[--z:1.4] [--left:0] [--top:395]' }
const [W, H] = [928, 1152]
const TALL = H / W

/** In ms: nobody has played, so one clue is shown · the address stands before the swap · the photo moves in on a
 *  clue · the clue changes and stands · the photo moves back out. */
const IDLE = 5000
const STAND = 2400
const LOOK = 700
const SWAP = 1300
const BACK = 900
const LENS = 148
const ZOOM = 2

type Said = { title?: string; text: string }
type State = { at: number; found: string[]; fix: 'no' | 'swapping' | 'done'; step: number; said: Said; missed: number; again?: string; shown?: boolean }
type Action = { type: 'find'; id: string; shown?: boolean } | { type: 'miss'; text: string } | { type: 'on' } | { type: 'go'; at: number }

const start = (at: number): State => ({ at, found: [], fix: 'no', step: 0, said: { text: '' }, missed: 0 })
// These come where "Show me one" was, and whoever is still pressing that hasn't read them yet (globals.css)
const LATE = 'animate-[hear-late_1ms_700ms_backwards]'
// playing is the first thing on offer, so the buttons beside it are only words
const quiet = 'min-h-11 rounded-sm text-body font-medium text-white transition-colors duration-[var(--dur-press)] hover:text-dusk-ink'

function reduce(s: State, a: Action): State {
  const l = LEVELS[s.at]
  if (a.type === 'go') return start(a.at)
  if (a.type === 'on') {
    // two steps to a stop, the way there and the swap, and one to move back out
    if (s.fix === 'no') return { ...s, fix: 'swapping', step: 0, missed: 0, said: { text: '' } }
    if (s.step < l.swaps.length * 2) return { ...s, step: s.step + 1 }
    return { ...s, fix: 'done', said: { text: 'Now tap the clues again.' } }
  }
  // the address is out, or the fix is on its way: nothing to tap until it is done
  if (s.fix === 'swapping' || (s.fix === 'no' && isWon(l, s.found))) return s
  if (a.type === 'miss') {
    const missed = s.missed + 1
    return { ...s, missed, again: undefined, said: { text: s.fix === 'no' && missed % 3 === 0 ? `${a.text} Try words and numbers.` : a.text } }
  }
  const c = l.clues.find((c) => c.id === a.id)!
  if (s.fix === 'done') return { ...s, again: a.id, said: { title: c.to, text: c.after } }
  if (s.found.includes(a.id)) return { ...s, said: { title: c.from, text: 'You have this one. Find another.' } }
  const text = tells(c, s.found)
  return { ...s, missed: 0, shown: a.shown ?? s.shown, found: [...s.found, a.id], said: { title: c.from, text } }
}

export function YouBeTheAI() {
  const reduced = useReducedMotion()
  const root = React.useRef<HTMLElement>(null)
  const frame = React.useRef<HTMLDivElement>(null)
  const photo = React.useRef<HTMLDivElement>(null)
  const lens = React.useRef<HTMLDivElement>(null)
  const [state, dispatch] = React.useReducer(reduce, 0, start)
  const [onScreen, setOnScreen] = React.useState(false)
  const [taken, setTaken] = React.useState(false) // somebody plays
  const [lensOn, setLensOn] = React.useState(false)
  const [tap, setTap] = React.useState<{ x: number; y: number; n: number } | null>(null)

  const [camera, setCamera] = React.useState<{ x: number; y: number; z: number } | null>(null)

  const { found, fix, step, said } = state
  const l = LEVELS[state.at]
  const { clues } = l
  const pictures = photoOf(l)
  const next = LEVELS[state.at + 1]
  const fixed = fix === 'done'
  const won = !fixed && isWon(l, found)
  const swapping = fix === 'swapping'
  // the stop the photo is at, and the clues that have changed so far
  const stop = swapping ? l.swaps[step >> 1] : undefined
  const swapped = fixed ? clues.map((c) => c.id) : swapping ? l.swaps.slice(0, (step + 1) >> 1).flatMap((s) => s.ids) : []
  const close = swapped.length ? left(l, swapped) : level(l, found)
  // the end shouldn't look like the start: the fix took you back
  const answer = swapped.length && !close ? l.back : l.close[close]

  React.useEffect(() => {
    if (!frame.current) return
    const io = new IntersectionObserver(([e]) => setOnScreen(e.intersectionRatio >= 0.6), { threshold: [0.6] })
    io.observe(frame.current)
    return () => io.disconnect()
  }, [])

  // nobody has played yet: show one, so that it is clear what to do
  React.useEffect(() => {
    if (!onScreen || taken || reduced || state.at || found.length) return
    const t = window.setTimeout(() => dispatch({ type: 'find', id: LEVELS[0].clues[0].id, shown: true }), IDLE)
    return () => window.clearTimeout(t)
  }, [onScreen, taken, reduced, state.at, found.length])

  // the address stands for a moment, then the swap comes by itself; it waits while the photo is out of view
  React.useEffect(() => {
    if (!won || !onScreen) return
    const move = step >= l.swaps.length * 2 ? BACK : step % 2 ? SWAP : LOOK
    const t = window.setTimeout(() => dispatch({ type: 'on' }), fix === 'no' ? STAND : reduced && move !== SWAP ? 50 : move)
    return () => window.clearTimeout(t)
  }, [won, onScreen, fix, step, reduced, l])

  // the photo moves in on the clues of this stop, as far as its own edges let it; with less motion it stays where it is
  React.useLayoutEffect(() => {
    const [f, p] = [frame.current, photo.current]
    if (!stop || reduced || !f || !p) return setCamera(null)
    const boxes = clues.filter((c) => stop.ids.includes(c.id)).flatMap((c) => corners(c.box, 1, TALL))
    const [xs, ys] = [boxes.map(([x]) => (x / 100) * p.offsetWidth), boxes.map(([, y]) => (y / 100) * p.offsetHeight)]
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
    const z = Math.max(1.1, Math.min(2.6, (0.72 * f.clientWidth) / (x1 - x0), (0.6 * f.clientHeight) / (y1 - y0)))
    const shift = (view: number, size: number, off: number, middle: number) => Math.min(0, Math.max(view - z * size, view / 2 - z * middle)) - off
    setCamera({ x: shift(f.clientWidth, p.offsetWidth, p.offsetLeft, (x0 + x1) / 2), y: shift(f.clientHeight, p.offsetHeight, p.offsetTop, (y0 + y1) / 2), z })
  }, [stop, reduced, clues])

  // the next photo is fetched while this one's address stands, so that it is there when it is asked for
  React.useEffect(() => {
    if (won && next) for (const src of Object.values(photoOf(next))) new Image().src = src
  }, [won, next])

  /** Where the pointer is, in percent of the whole photo. */
  const at = (e: React.MouseEvent) => {
    const b = photo.current!.getBoundingClientRect()
    return { x: ((e.clientX - b.left) / b.width) * 100, y: ((e.clientY - b.top) / b.height) * 100, w: b.width }
  }
  const look = (e: React.PointerEvent) => {
    if (e.pointerType !== 'mouse') return
    const { x, y, w } = at(e)
    const px = (share: number, of: number) => `${LENS / 2 - (share / 100) * of * ZOOM}px`
    const set = { '--x': `${x}%`, '--y': `${y}%`, '--w': `${w * ZOOM}px`, '--at': `${px(x, w)} ${px(y, w * TALL)}`, '--warm': `${Math.round((fixed ? 0 : warmth(l, x, y, TALL)) * 100)}%` }
    for (const [name, value] of Object.entries(set)) lens.current?.style.setProperty(name, value)
    setLensOn(true)
    setTaken(true)
  }
  const pick = (e: React.MouseEvent) => {
    const { x, y, w } = at(e)
    setTaken(true)
    setTap((t) => ({ x, y, n: (t?.n ?? 0) + 1 }))
    // 22 px either way makes the smallest clue a full-size target
    const c = clueAt(l, x, y, Math.min(5, (22 / w) * 100), TALL)
    dispatch(c ? { type: 'find', id: c.id } : { type: 'miss', text: nothingAt(l, x, y) })
  }

  // The buttons change as the game goes on. If the one in use goes away, the keyboard's focus is
  // handed to the next one, unless it has moved on by itself.
  const actions = React.useRef<HTMLDivElement>(null)
  const handOver = React.useRef(false)
  React.useLayoutEffect(() => {
    if (!handOver.current || won) return
    handOver.current = false
    if (document.activeElement === document.body) actions.current?.querySelector<HTMLElement>('a, button')?.focus({ preventScroll: true })
  }, [won, fixed])

  const showOne = () => {
    const c = clues.find((c) => !found.includes(c.id))
    if (!c) return
    setTaken(true)
    handOver.current = true
    dispatch({ type: 'find', id: c.id })
  }
  const go = (to: number) => {
    handOver.current = true
    setTap(null)
    dispatch({ type: 'go', at: to })
    // on a small screen the button is far below the new goal. In one step: a glide of the browser's own fights the page's
    if (root.current && root.current.getBoundingClientRect().top < -8) root.current.scrollIntoView({ behavior: 'instant' })
  }

  // the frames fill in the order the clues are found; at the end the ones that were missed join them
  const over = won || fixed
  const frames = [...found.map((id) => clues.find((c) => c.id === id)!), ...(over ? clues.filter((c) => !found.includes(c.id)) : [])]
  // the second line of the task moves on where the big word doesn't say enough
  const nudge = !found.length ? l.hint : state.shown && found.length === 1 ? 'Your turn: find the rest.' : !close ? 'That one needs a second clue.' : l.hint
  const [line, then] = fixed ? ['Same photo, with the clues swapped.', l.retry] : swapping ? [l.recorded ? 'Now the app swaps the clues.' : 'Now the clues get swapped.', (step % 2 ? stop : l.swaps[(step >> 1) - 1])?.says] : won ? [l.won, score(l, found)] : [l.goal, nudge]

  return (
    <section
      ref={root}
      id="game"
      aria-labelledby="ai-title"
      data-nav-dark
      data-fix={fix}
      onKeyDown={() => setTaken(true)}
      className="find-it bg-night"
    >
      <div className="scheme-night mx-auto grid max-w-[1344px] gap-x-16 px-6 pb-12 pt-24 md:px-12 lg:grid-cols-[minmax(0,1fr)_auto] lg:grid-rows-[1fr_auto] lg:pb-20 lg:pt-28 lg:[@media(max-height:44rem)]:pt-20">
        <div className="[container-type:inline-size]">
          <h2 id="ai-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-white md:text-section md:leading-[44px]">
            You be the AI
          </h2>
          <p role="status" className="mt-4 min-h-[2lh] text-lead text-dusk-ink">
            <span className={cn('block', over && 'font-medium text-white')}>{line}</span>
            <span className="block">{then}</span>
          </p>
          <p className="mt-4 text-body font-medium text-white md:mt-6 lg:mt-12 lg:[@media(max-height:44rem)]:mt-5">
            How close you are<span className="sr-only">{`: ${answer}`}</span>
          </p>
          <div aria-hidden className="mt-1 h-[0.98em] text-[17cqw]">
            <BigWord text={answer} hang={close ? '-0.06em' : '-0.07em'} className={close ? 'text-town-tint' : undefined} />
          </div>
        </div>

        <div className="mt-6 w-full max-w-[36rem] self-start overflow-hidden rounded-2xl lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:mt-0 lg:w-[clamp(26rem,(100svh-17rem)*0.92,36rem)]">
          <div ref={frame} className="relative overflow-hidden [--view:860] [aspect-ratio:928/var(--view)] lg:[--view:1152]">
            <div
              key={l.id}
              ref={photo}
              onPointerMove={look}
              onPointerLeave={() => setLensOn(false)}
              onClick={pick}
              className={cn('find-photo absolute select-none', PHONE[l.id], 'lg:[--z:1] lg:[--left:0] lg:[--top:0]', lensOn ? 'cursor-none' : 'cursor-pointer')}
              style={{ aspectRatio: `${W} / ${H}`, transform: camera ? `translate(${camera.x}px, ${camera.y}px) scale(${camera.z})` : undefined, '--in': camera?.z } as React.CSSProperties}
            >
              <img src={pictures.original} alt={getSample(l.id).slot} loading="lazy" draggable={false} className="absolute inset-0 size-full max-w-none" />
              <img src={pictures.fixed} alt="" loading="lazy" draggable={false} className="find-fixed absolute inset-0 size-full max-w-none" />
              {over ? clues.map((c) => <Swap key={c.id} src={pictures.fixed} clue={c} on={swapped.includes(c.id)} />) : null}
              {clues.map((c) => (
                <Spot
                  key={c.id}
                  clue={c}
                  marked={fixed ? state.again === c.id : stop ? stop.ids.includes(c.id) : won ? !swapping : found.includes(c.id)}
                  missed={won && !swapping && !found.includes(c.id)}
                  gone={swapping && swapped.includes(c.id)}
                  onPick={() => {
                    setTaken(true)
                    dispatch({ type: 'find', id: c.id })
                  }}
                />
              ))}
              {tap ? <span key={tap.n} aria-hidden className="find-tap pointer-events-none absolute size-11 rounded-full" style={{ left: `${tap.x}%`, top: `${tap.y}%` }} /> : null}
              <div
                ref={lens}
                aria-hidden
                className={cn(
                  'find-lens pointer-events-none absolute overflow-hidden rounded-full transition-opacity duration-[var(--dur-press)]',
                  lensOn && !swapping ? 'opacity-100' : 'opacity-0',
                )}
                // a background is fetched at once, wherever it is: not before somebody plays
                style={{ width: LENS, height: LENS, '--photo': taken ? `url(${fixed ? pictures.fixed : pictures.original})` : undefined } as React.CSSProperties}
              />
            </div>
          </div>
          {/* a tap is answered by the outline, the close-up and the big word; no words on the photo (the
              owner, Dec 24). What it told is still read out */}
          <p role="status" className="sr-only">
            {/* one text: a browser that translates the page puts its own in place of it, and two would lose each other */}
            {said.title ? `${said.title}. ${said.text}` : said.text}
          </p>
        </div>

        <div className="mt-6 flex flex-col gap-6 lg:mt-12 lg:[@media(max-height:44rem)]:mt-5 lg:[@media(max-height:44rem)]:gap-3">
          <div className="flex flex-col gap-3">
            <p className="text-body font-medium text-white">{swapping || fixed ? (l.recorded ? 'What we changed' : 'A prepared example. On your own pass, the app leaves these blank.') : `Clues found: ${found.length} of ${clues.length}`}</p>
            <ul className={cn('grid gap-2 lg:gap-3', clues.length === 4 ? 'grid-cols-4' : 'grid-cols-5')}>
              {clues.map((_, i) => {
                const c = frames[i]
                return (
                  <li key={`${l.id} ${i}`} className="flex min-w-0 flex-col gap-2">
                    <CloseUp photo={pictures} clue={c} swapped={!!c && swapped.includes(c.id)} faded={won && !swapping && !!c && !found.includes(c.id)} />
                    <span className="min-h-10 text-small sm:min-h-5 text-dusk-ink">{!c ? '' : swapped.includes(c.id) ? c.to : won && !swapping && !found.includes(c.id) ? 'Missed' : c.from}</span>
                  </li>
                )
              })}
            </ul>
          </div>
          <div ref={actions} className="flex min-h-11 flex-wrap items-center gap-x-6 gap-y-3">
            {fixed ? (
              <>
                <Button asChild className={LATE}>
                  {/* the keyboard is handed to it, and Enter doesn't ask whether a link hears presses */}
                  <Link href="/check" onClick={(e) => getComputedStyle(e.currentTarget).pointerEvents === 'none' && e.preventDefault()}>
                    Fix a photo
                  </Link>
                </Button>
                <button type="button" onClick={() => go(next ? state.at + 1 : 0)} className={cn(quiet, LATE)}>
                  {next ? 'Next photo' : 'Play again'}
                </button>
              </>
            ) : swapping ? null : won ? (
              <p className="text-body text-dusk-ink">Now watch the clues change.</p>
            ) : (
              <button type="button" onClick={showOne} className={quiet}>
                Show me one
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}

/** The outline's room round a clue. */
const grown = (b: Box): Box => ({ ...b, x: b.x - 0.8, y: b.y - 0.6, w: b.w + 1.6, h: b.h + 1.2 })
const place = (b: Box) => ({ left: `${b.x}%`, top: `${b.y}%`, width: `${b.w}%`, height: `${b.h}%`, rotate: b.r ? `${b.r}deg` : undefined })

/* One clue's swap: the fixed copy, let in over the clue alone, from left to right behind a white line. */
function Swap({ src, clue: { box, patch = grown(box) }, on }: { src: string; clue: GameClue; on: boolean }) {
  const cut = (share: number) => `polygon(${corners(patch, share, TALL).map(([x, y]) => `${x.toFixed(2)}% ${y.toFixed(2)}%`).join(', ')})`
  return (
    <span aria-hidden className="find-swap pointer-events-none" data-on={on ? '' : undefined}>
      <img src={src} alt="" draggable={false} className="absolute inset-0 size-full max-w-none" style={{ clipPath: cut(on ? 1 : 0) }} />
      <span className="absolute" style={place(grown(box))}>
        <span className="find-line absolute inset-y-0 bg-white" />
      </span>
    </span>
  )
}

/*
  A clue's place in the photo. The photo takes the taps, so this only draws the outline once the clue is
  found; it is a button for the keyboard and for screen readers, and its name doesn't give the clue away.
*/
function Spot({ clue: { box, spot, from }, marked, missed, gone, onPick }: { clue: GameClue; marked: boolean; missed: boolean; gone: boolean; onPick: () => void }) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation()
        onPick()
      }}
      aria-label={marked && !missed ? `${spot}: found, ${from}` : spot}
      className="pointer-events-none absolute rounded-md outline-none focus-visible:shadow-[0_0_0_3px_var(--focus),0_0_0_5px_var(--night)]"
      style={place(grown(box))}
    >
      {marked ? <span className={cn('find-mark absolute inset-0 rounded-md', missed && 'find-mark-missed')} data-gone={gone ? '' : undefined} /> : null}
    </button>
  )
}

/* A clue's close-up: the original, and the fixed copy wiped in over it with the photo's. */
function CloseUp({ photo, clue: c, swapped, faded }: { photo: Photo; clue?: GameClue; swapped: boolean; faded: boolean }) {
  if (!c) return <span className="block aspect-[4/3] rounded-lg shadow-[inset_0_0_0_1px_rgb(255_255_255/0.28)]" />
  const across = (c.near / 100) * W
  const down = across * 0.75
  const style = {
    width: `${(W / across) * 100}%`,
    left: `${-((((c.box.x + c.box.w / 2) / 100) * W - across / 2) / across) * 100}%`,
    top: `${-((((c.box.y + c.box.h / 2) / 100) * H - down / 2) / down) * 100}%`,
  }
  return (
    <span aria-hidden className={cn('find-close-up relative block aspect-[4/3] overflow-hidden rounded-lg bg-slot', faded && 'opacity-60')}>
      <img src={photo.original} alt="" draggable={false} className="absolute max-w-none" style={style} />
      <span className="find-wipe absolute inset-0" data-on={swapped ? '' : undefined}>
        <img src={photo.fixed} alt="" draggable={false} className="absolute max-w-none" style={style} />
      </span>
    </span>
  )
}
