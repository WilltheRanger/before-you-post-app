import * as React from 'react'
import { flushSync } from 'react-dom'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { HoverArrow } from '@/components/ui/hover-arrow'
import { ClueOutline } from '@/components/product/photo-slot'
import type { CompareHandle } from '@/components/product/compare-handle'
import { PinComma } from '@/components/site/pin-comma'
import { opening } from '@/lib/place'
import { getSample, type Rect } from '@/lib/samples'
import { useReducedMotion } from '@/lib/use-media'
import { cn } from '@/lib/utils'

/*
  The first screen: what the app does, in one line and one photo. The words stand on flat navy, and the photo
  fills the other half from edge to edge, as it does in the app. Both end on one edge that rises 6 degrees, the
  closing's too (nav.tsx). No drawn sky and no card: the photo is the one colourful thing here.
*/
export function Hero() {
  const [first] = React.useState(opening) // on the way back nothing comes in a second time
  return (
    // it starts behind the bar, which is 76 px tall
    <section aria-labelledby="hero-title" data-seen={first ? undefined : ''} className="relative -mt-[76px]">
      {/* the bar keeps its dark glass until the edge passes it, halfway across */}
      <div aria-hidden data-nav-dark className="pointer-events-none absolute inset-x-0 bottom-[5.25vw] top-0" />
      <div className="bg-night lg:grid lg:h-[clamp(36rem,min(62vw,100svh-1.5rem),55rem)] lg:grid-cols-[minmax(0,1fr)_minmax(0,min(50vw,1100px))]">
        <div className="scheme-night flex flex-col items-start justify-center gap-5 px-6 pb-8 pt-[104px] md:gap-6 md:px-12 md:pb-12 md:pt-36 lg:pb-0 lg:pl-[max(48px,calc((100vw-1344px)/2+48px))] lg:pt-[76px]">
          <h1
            id="hero-title"
            className="intro text-[40px] font-semibold leading-[44px] tracking-[-0.03em] text-white md:text-display md:leading-[62px] md:tracking-[-0.035em] lg:text-[54px] lg:leading-[58px] min-[68.75rem]:text-display min-[68.75rem]:leading-[62px] xl:text-[72px] xl:leading-[74px] xl:tracking-[-0.04em]"
          >
            Post the{' '}
            <span className="whitespace-nowrap">
              photo
              <PinComma still={!first} />
            </span>{' '}
            hide the address
          </h1>
          <p className="intro max-w-[29rem] text-lead text-night-ink-2 [--i:1]">
            Before You Post finds the clues to where you live, and swaps them for{' '}
            <span className="whitespace-nowrap">made-up ones.</span>
          </p>
          <div className="intro flex flex-wrap items-center gap-x-7 gap-y-4 pt-2 [--i:2]">
            <Button asChild size="lg">
              <Link href="/check">Fix a photo</Link>
            </Button>
            <Link
              href="/check?sample=porch"
              draggable={false} // or the browser starts to drag it when the hand slips
              className="group -my-2.5 inline-flex select-none items-center gap-2 rounded-sm py-2.5 text-lead font-medium text-white transition-colors duration-[var(--dur-press)] hover:text-dusk-ink"
            >
              Try this photo
              <HoverArrow />
            </Link>
          </div>
        </div>
        <BeforeAfter />
      </div>
      {/* the page's paper, laid over the lower end. Cutting the photo itself there leaves Chrome to forget parts of it */}
      <div className="relative">
        <div aria-hidden className="absolute inset-x-0 -bottom-px h-[calc(10.5vw+1px)] bg-page [clip-path:polygon(0_calc(100%-1px),100%_0,100%_100%,0_100%)]" />
        <p className="absolute top-3 whitespace-nowrap px-6 text-small text-ink-2 max-lg:left-0 md:px-12 lg:-top-8 lg:right-[max(0px,calc((100vw-1344px)/2))]">
          A made-up house, fixed by our own server
        </p>
      </div>
    </section>
  )
}

/* The porch as it was and as our server fixed it (lib/recording.ts). Each outline keeps its place, and its name says
   what it is, then what it has become. The cross street hangs on the same pole, so it goes without a name. */
const porch = getSample('porch')
const NAMES: Record<string, { was: string; now: string; below?: boolean }> = {
  'Street sign': { was: 'Street sign', now: 'Made-up name' },
  'House number': { was: 'House number', now: 'Made-up number' },
  Skyline: { was: 'Skyline', now: 'Trees', below: true },
}
// the recorded box of the cross street runs through its letters, which shows at this size
const WHOLE: Record<string, Rect> = { 'Cross street': { x: 14.6, y: 26, w: 9.2, h: 10.4 } }
const MARKS = porch.clues.flatMap((c) => (c.rect ? [{ rect: WHOLE[c.type] ?? c.rect, type: c.type }] : []))
// the number is near the right edge, where a phone has no room for its name
const AT: Record<string, React.CSSProperties> = { 'House number': { right: 'auto', left: 'min(0px, 29.4cqw - 136px)' } }

const REST = 54 // percent: between the skyline and the house number, with room for both names on a phone
const ROOM = 22 // px that the line keeps from a name before it goes
const TAG_GAP = 12 // px between the line and the words "Before" and "After"
// in ms: the clues stand and can be read · the line crosses · the fixed photo stands · the line comes to rest
const PLAY = { before: 2600, cross: 1500, after: 2600, back: 1000 }

/*
  Before and after on one photo, behind a line that anybody can drag. It plays once by itself: the clues, the line
  crossing the photo, the fixed photo. Then the line comes to rest between the clues, so that some of both can be
  seen, in a still picture too. With less motion it only stands there.
*/
function BeforeAfter() {
  const reduced = useReducedMotion()
  const frame = React.useRef<HTMLDivElement>(null)
  const [pos, setPos] = React.useState(100)
  const [stage, setStage] = React.useState<'before' | 'cross' | 'after' | 'back' | 'rest'>('before')
  const [here, setHere] = React.useState(false) // the photo, or word that it won't come
  const [inView, setInView] = React.useState(false)
  const [names, setNames] = React.useState<Record<string, [left: number, right: number]>>({})
  const [Handle, setHandle] = React.useState<typeof CompareHandle>()
  const still = reduced || stage === 'rest'
  const at = reduced && stage !== 'rest' ? REST : pos

  React.useEffect(() => {
    import('@/components/product/compare-handle').then((m) => setHandle(() => m.CompareHandle), () => {})
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.4 })
    io.observe(frame.current!)
    return () => io.disconnect()
  }, [])

  React.useEffect(() => {
    if (still || !here || !inView) return
    if (stage === 'before' || stage === 'after') {
      const t = setTimeout(() => setStage(stage === 'before' ? 'cross' : 'back'), PLAY[stage])
      return () => clearTimeout(t)
    }
    const [from, to] = stage === 'cross' ? [100, 0] : [0, REST]
    let raf = 0
    const start = performance.now()
    const tick = (now: number) => {
      const t = Math.min(1, Math.max(0, (now - start) / PLAY[stage]))
      const eased = stage === 'cross' ? (1 - Math.cos(Math.PI * t)) / 2 : 1 - (1 - t) ** 4
      setPos(from + (to - from) * eased)
      if (t < 1) raf = requestAnimationFrame(tick)
      else setStage(stage === 'cross' ? 'after' : 'rest')
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [stage, still, here, inView])

  // where each name begins and ends, so that the line never cuts one in half: it goes as the line comes near. The
  // two tags go with the line, and each stays away while there is no room for all of it
  React.useLayoutEffect(() => {
    const el = frame.current!
    const measure = () => {
      const box = el.getBoundingClientRect()
      const found = Array.from(el.querySelectorAll<HTMLElement>('[data-whole]'), (name): [string, [number, number]] => {
        const r = name.getBoundingClientRect()
        return [name.textContent!, [((r.left - ROOM - box.left) / box.width) * 100, ((r.right + ROOM - box.left) / box.width) * 100]]
      })
      for (const tag of el.querySelectorAll<HTMLElement>('[data-tag]')) {
        const room = ((tag.offsetWidth + 2 * TAG_GAP) / box.width) * 100
        found.push([tag.textContent!, [100 - room, room]])
      }
      setNames(Object.fromEntries(found))
    }
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    void document.fonts?.ready.then(measure)
    return () => ro.disconnect()
  }, [])
  const shows = (name: string, side: 'was' | 'now') => {
    const [left, right] = names[name] ?? [0, 100]
    return side === 'was' ? at >= Math.min(right, 100) : at <= Math.max(left, 0)
  }

  const copy = (side: 'was' | 'now') => (
    // as large as fills the frame, and so high in it that the signs stay clear of the bar
    <div className="absolute left-1/2 top-[22%] aspect-[928/1152] w-[max(100cqw,80.56cqh)] -translate-x-1/2 -translate-y-[22%]">
      <img
        src={side === 'was' ? porch.photo!.original : porch.photo!.fixed}
        alt=""
        draggable={false}
        fetchPriority={side === 'was' ? 'high' : undefined}
        onLoad={() => side === 'was' && setHere(true)}
        onError={() => side === 'was' && setHere(true)}
        className="absolute inset-0 size-full select-none"
      />
      {/* no marks on a photo that is still on its way */}
      <div className={cn('absolute inset-0 transition-opacity duration-[var(--dur-menu)]', !here && 'opacity-0')}>
        {MARKS.map(({ rect, type }) => {
          const name = NAMES[type]?.[side]
          return (
            <ClueOutline
              key={type}
              rect={rect}
              label={name}
              labelBelow={NAMES[type]?.below}
              tone={side === 'was' ? 'clue' : 'change'}
              labelStyle={{ ...AT[type], opacity: name && shows(name, side) ? 1 : 0, transition: 'opacity 160ms var(--ease)' }}
            />
          )
        })}
      </div>
    </div>
  )
  // above the paper, which is highest at the right edge
  const tag = (word: string, side: 'was' | 'now') => (
    <span
      data-tag
      className={cn(
        'absolute bottom-[calc(10.5vw+16px)] whitespace-nowrap rounded-[6px] px-3 py-1.5 text-body font-semibold leading-5',
        side === 'was' ? 'bg-marker text-marker-ink' : 'bg-change text-change-ink',
      )}
      style={{ [side === 'was' ? 'right' : 'left']: TAG_GAP, opacity: here && shows(word, side) ? 1 : 0, transition: 'opacity 160ms var(--ease)' }}
    >
      {word}
    </span>
  )

  return (
    <div
      ref={frame}
      data-hero-photo
      className="on-photo relative aspect-square w-full select-none overflow-hidden bg-slot [container-type:size] md:aspect-[6/5] lg:aspect-auto"
    >
      <span
        role="img"
        aria-label="A sample photo of a front porch. Two street signs, the house number and the skyline tell where it is. In the fixed photo the signs and the number are made up, and trees stand where the skyline was."
        className="absolute inset-0"
      />
      <div aria-hidden>{copy('was')}</div>
      <div aria-hidden className="absolute inset-0" style={{ clipPath: `inset(0 0 0 ${at}%)` }}>
        {copy('now')}
      </div>
      <div aria-hidden className={cn('pointer-events-none absolute inset-y-0 w-0', !here && 'opacity-0')} style={{ left: `${at}%` }}>
        <span className="absolute inset-y-0 -left-px w-0.5 bg-white shadow-[0_0_0_1px_rgb(10_37_64/0.18)]" />
        {tag('Before', 'was')}
        {tag('After', 'now')}
      </div>
      {Handle ? (
        <Handle
          pos={at}
          wait={!still && stage !== 'back'}
          take={(to) => {
            if (reduced && stage !== 'rest') setPos(REST)
            setStage('rest')
            if (to !== undefined) flushSync(() => setPos(to)) // in time for the next frame, so that the line is under the hand
          }}
        />
      ) : null}
    </div>
  )
}
