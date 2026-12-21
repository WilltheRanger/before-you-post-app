import * as React from 'react'
import { Button } from '@/components/ui/button'
import { useReducedMotion } from '@/lib/use-media'

/*
  "Believable stand-ins", as a thing you can touch: a signpost whose signs spin when the mouse brushes
  past them (or a finger flicks them), and every half turn brings round another made-up name or
  number. Real CSS 3D: each sign is two plates, one on either side of the pole, so you see the pole and
  the bare metal of the far plate as it goes round.

  All sizes are in em, and one em is the stage's --em, so the whole post scales as one drawing. The
  spin runs outside React: a turn, a speed, a little friction, and a spring that settles on the nearest
  face. The letters are Overpass, the open cousin of the road-sign face (assets/fonts, SIL OFL 1.1).

  Every name here is invented, like the stand-ins themselves.
*/
type Sign = {
  id: string
  /** street names as [name, suffix], numbers as [number] */
  faces: [string, string?][]
  w: number
  h: number
  /** the resting turn, degrees */
  rest: number
  /** where the pole passes through it, 0 to 1 */
  at: number
  look: 'green' | 'blue' | 'white'
}
const SIGNS: Sign[] = [
  { id: 'a', look: 'green', w: 45, h: 10, rest: -17, at: 0.5, faces: [['ASHCOMBE', 'ST'], ['LARKMOOR', 'RD'], ['PELLBROOK', 'DR'], ['TAMSIN', 'WAY']] },
  { id: 'b', look: 'blue', w: 20.5, h: 12.4, rest: 21, at: 0.5, faces: [['4352'], ['1906'], ['775'], ['2140']] },
  { id: 'c', look: 'green', w: 38, h: 8.8, rest: 27, at: 0.4, faces: [['HOLLIN', 'TER'], ['QUILLAN', 'AVE'], ['WEXLEY', 'CT'], ['ODDMEAD', 'LN']] },
  { id: 'd', look: 'white', w: 16.5, h: 11, rest: -24, at: 0.5, faces: [['88'], ['317'], ['6021'], ['59']] },
  { id: 'e', look: 'green', w: 40, h: 8.8, rest: -9, at: 0.58, faces: [['MARLBECK', 'PL'], ['FENWOLD', 'ST'], ['JUNIPER', 'CT'], ['STOWICK', 'RD']] },
]
const GAP = 2.1
const TOP = 5.4 // the cap and the bare pole above the first sign
const tops = SIGNS.map((_, i) => TOP + SIGNS.slice(0, i).reduce((y, s) => y + s.h + GAP, 0))
const HEIGHT = TOP + SIGNS.reduce((y, s) => y + s.h + GAP, 0)

type Spin = { turn: number; speed: number; face: number }

export function Signpost() {
  const stage = React.useRef<HTMLDivElement>(null)
  const heads = React.useRef<(HTMLDivElement | null)[]>([])
  const shadows = React.useRef<(HTMLDivElement | null)[]>([])
  const reduced = useReducedMotion()
  // the face each sign shows, counted in half turns; the text on the far side is always the next one along
  const [faces, setFaces] = React.useState(() => SIGNS.map(() => 0))
  const [said, setSaid] = React.useState('')
  const live = React.useRef({ spins: SIGNS.map((): Spin => ({ turn: 0, speed: 0, face: 0 })), raf: 0, last: 0, timers: [] as number[], x: 0, tell: false })

  const draw = React.useCallback(() => {
    live.current.spins.forEach((p, i) => {
      const a = SIGNS[i].rest + p.turn
      const head = heads.current[i]
      const shadow = shadows.current[i]
      const cos = Math.cos((a * Math.PI) / 180)
      if (head) {
        head.style.transform = `rotateY(${a.toFixed(2)}deg)`
        // the light comes from the upper left: a face is brightest turned a little that way
        const lit = Math.cos(((a + 24) * Math.PI) / 180)
        head.style.setProperty('--front', Math.max(0, 0.46 - lit * 0.5).toFixed(3))
        head.style.setProperty('--back', Math.max(0, 0.46 + lit * 0.5).toFixed(3))
        head.style.setProperty('--sheen', `${((((a * 1.6) % 200) + 200) % 200).toFixed(1)}%`)
      }
      if (shadow) shadow.style.transform = `scaleX(${Math.max(0.09, Math.abs(cos)).toFixed(3)})`
    })
  }, [])

  const run = React.useCallback(() => {
    const L = live.current
    if (L.raf) return
    L.last = performance.now()
    const tick = (now: number) => {
      const dt = Math.min(0.032, (now - L.last) / 1000)
      L.last = now
      let moving = false
      let turned = false
      for (const p of L.spins) {
        const slow = Math.abs(p.speed) < 420
        if (slow) {
          // close enough to stop: spring to the face it is heading for
          const goal = 180 * Math.round((p.turn + p.speed * 0.09) / 180)
          p.speed += (-58 * (p.turn - goal) - 5.4 * p.speed) * dt
        } else p.speed *= Math.exp(-1.15 * dt)
        p.turn += p.speed * dt
        const goal = 180 * Math.round(p.turn / 180)
        if (slow && Math.abs(p.speed) < 1.2 && Math.abs(p.turn - goal) < 0.08) {
          p.turn = goal
          p.speed = 0
        } else moving = true
        const face = Math.round(p.turn / 180)
        if (face !== p.face) {
          p.face = face
          turned = true
        }
      }
      draw()
      if (turned) setFaces(L.spins.map((p) => p.face))
      if (!moving && L.tell) {
        L.tell = false
        setSaid(readOut(L.spins))
      }
      L.raf = moving ? requestAnimationFrame(tick) : 0
    }
    L.raf = requestAnimationFrame(tick)
  }, [draw])
  React.useEffect(() => {
    const L = live.current
    return () => {
      cancelAnimationFrame(L.raf)
      L.timers.forEach(window.clearTimeout)
    }
  }, [])

  const push = React.useCallback(
    (i: number, speed: number) => {
      const p = live.current.spins[i]
      p.speed = Math.max(-1500, Math.min(1500, p.speed + speed))
      run()
    },
    [run],
  )

  const spinAll = React.useCallback(() => {
    if (reduced) {
      live.current.spins.forEach((p) => {
        p.turn += 180
        p.face += 1
      })
      draw()
      setFaces(live.current.spins.map((p) => p.face))
      setSaid(readOut(live.current.spins))
      return
    }
    live.current.timers = SIGNS.map((_, i) => window.setTimeout(() => push(i, (i % 2 ? -1 : 1) * (760 + 90 * i)), i * 70))
  }, [draw, push, reduced])

  // it is given one spin the first time it comes into view, so it is plain that it turns
  React.useLayoutEffect(() => {
    draw()
    const el = stage.current
    if (!el || reduced) return
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return
        io.disconnect()
        spinAll()
      },
      { threshold: 0.45 },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [draw, reduced, spinAll])

  // how fast the pointer goes by is how hard it pushes (measured here: iOS leaves movementX empty)
  const brush = (i: number) => (e: React.PointerEvent) => {
    const L = live.current
    const dx = e.clientX - L.x
    L.x = e.clientX
    if (reduced || (e.pointerType !== 'mouse' && !e.buttons)) return
    if (Math.abs(dx) > 1 && Math.abs(dx) < 160) push(i, dx * 9)
  }
  const meet = (e: React.PointerEvent) => void (live.current.x = e.clientX)

  return (
    <section aria-labelledby="signs-title" className="overflow-hidden">
      <div className="mx-auto grid max-w-[1344px] gap-x-12 gap-y-4 px-6 pt-20 md:px-12 md:pt-28 lg:grid-cols-3">
        <div className="flex flex-col items-start gap-4 lg:self-center lg:pb-28">
          <h2 id="signs-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
            Believable stand-ins
          </h2>
          <p className="max-w-[28rem] text-lead text-ink-2">
            Each clue is swapped for a believable stand-in, like another house number or a street that isn’t near you. Only the
            pixels inside each clue change.
          </p>
          <Button
            variant="secondary"
            className="mt-2"
            onClick={() => {
              live.current.tell = true
              spinAll()
            }}
          >
            Spin the signs
          </Button>
          <p role="status" className="sr-only">
            {said}
          </p>
        </div>
        <div ref={stage} aria-hidden className="signpost relative select-none lg:col-span-2">
          <div className="signpost-post relative mx-auto touch-pan-y" style={{ height: `${HEIGHT + 6.5}em` }}>
            {/* what it casts on the paper behind it */}
            {SIGNS.map((s, i) => (
              <div
                key={s.id}
                ref={(el) => void (shadows.current[i] = el)}
                className="signpost-shadow"
                style={{ left: `calc(50% - ${s.w * s.at}em + 3.4em)`, top: `${tops[i] + 4.6}em`, width: `${s.w}em`, height: `${s.h}em`, transformOrigin: `${s.at * 100}% 50%` }}
              />
            ))}
            <div className="signpost-shadow" style={{ left: 'calc(50% + 2.4em)', top: '3em', width: '2em', bottom: 0 }} />
            <div className="signpost-pole" />
            <div className="signpost-cap" />
            {SIGNS.map((s, i) => (
              <div
                key={s.id}
                ref={(el) => void (heads.current[i] = el)}
                onPointerEnter={meet}
                onPointerDown={meet}
                onPointerMove={brush(i)}
                onClick={() => (reduced ? undefined : push(i, 560))}
                className="signpost-head cursor-grab"
                style={{ left: `calc(50% - ${s.w * s.at}em)`, top: `${tops[i]}em`, width: `${s.w}em`, height: `${s.h}em`, transformOrigin: `${s.at * 100}% 50%` }}
              >
                <Plate sign={s} face={even(faces[i])} side="front" />
                <Plate sign={s} face={odd(faces[i])} side="back" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}

const nameOf = (s: Sign, face: number) => s.faces[((face % s.faces.length) + s.faces.length) % s.faces.length].join(' ')
const readOut = (spins: Spin[]) => `The signs now read ${SIGNS.map((s, i) => nameOf(s, spins[i].face)).join(', ')}.`

// the front carries the even faces and the back the odd ones; the one out of sight is already the next
const even = (n: number) => (n % 2 === 0 ? n : n + 1)
const odd = (n: number) => (n % 2 === 0 ? n + 1 : n)

function Plate({ sign, face, side }: { sign: Sign; face: number; side: 'front' | 'back' }) {
  const [name, suffix] = nameOf(sign, face).split(' ')
  return (
    <div className="signpost-plate" data-side={side}>
      <div className="signpost-face" data-look={sign.look}>
        <span className="signpost-name" style={{ fontSize: `${sign.h * (suffix ? 0.66 : 0.72)}em` }}>
          {name}
          {suffix ? <span className="signpost-suffix">{suffix}</span> : null}
        </span>
        <span className="signpost-light" />
        <span className="signpost-dark" />
      </div>
      <div className="signpost-metal" />
    </div>
  )
}
