import * as React from 'react'
import { cn } from '@/lib/utils'
import type { Rect, Sample } from '@/lib/samples'
import { ScreenShot } from './ride-screen'
import { useGuard } from './guard'

/*
  A photo at its exact ratio. Sample photos show the real picture, the ride sample its drawn
  screenshot; anything without either keeps a single flat fill, so an empty slot reads as a frame
  waiting for a picture, not a loading skeleton. On a photo, marks switch to white with a navy halo
  (the .on-photo tokens), which reads on any picture; on the light screenshot they stay ink.

  A screen reader finds one image, named by `slot`, and after it what lies on the photo: the label with the
  answer can't be inside the image, where nobody would hear it.
*/
export function PhotoSlot({
  aspect = '4 / 5',
  slot,
  photo,
  screen,
  tone = 'original',
  className,
  children,
  radius = 'rounded-xl',
  eager = false,
  view,
}: {
  aspect?: string
  slot: string
  photo?: Sample['photo']
  screen?: Sample['screen']
  tone?: 'original' | 'fixed'
  className?: string
  children?: React.ReactNode
  radius?: string
  eager?: boolean
  /** A crop of the photo or the drawn screenshot, in its own pixels (x, y, w, h of W × H); the slot's aspect should be w / h. */
  view?: { x: number; y: number; w: number; h: number; W: number; H: number }
}) {
  const guard = useGuard()
  // with screen security on, an original is drawn only while held (guard.tsx); until then its frame stays empty
  const hidden = tone === 'original' && guard.on && !guard.shown
  const src = photo && !hidden ? photo[tone] : undefined
  // an original under screen security has no long-press menu, so it can't be saved from the page
  const locked = tone === 'original' && guard.on
  return (
    <div
      data-slot={slot}
      // a mouse that pulls at a photo marks no words, on it or beside it
      className={cn('relative w-full select-none overflow-hidden bg-slot', src && 'on-photo', screen && 'ring-1 ring-[var(--hairline-strong)]', radius, className)}
      style={{ aspectRatio: aspect }}
    >
      {slot ? <span role="img" aria-label={slot} className="absolute inset-0" /> : null}
      {src ? (
        <img
          src={src}
          alt=""
          draggable={false}
          decoding={eager ? 'sync' : 'async'} // the photo of a step comes with its frame, not a moment after it
          loading={eager ? 'eager' : 'lazy'}
          onContextMenu={locked ? (e) => e.preventDefault() : undefined}
          className={cn(
            'absolute select-none',
            view ? 'max-w-none' : 'inset-0 size-full object-cover',
            locked && '[-webkit-touch-callout:none]',
          )}
          style={
            view
              ? {
                  left: `${(-view.x / view.w) * 100}%`,
                  top: `${(-view.y / view.h) * 100}%`,
                  width: `${(view.W / view.w) * 100}%`,
                  height: `${(view.H / view.h) * 100}%`,
                }
              : undefined
          }
        />
      ) : screen === 'ride' && !hidden ? (
        view ? (
          <div
            className="absolute"
            style={{
              left: `${(-view.x / view.w) * 100}%`,
              top: `${(-view.y / view.h) * 100}%`,
              width: `${(view.W / view.w) * 100}%`,
              height: `${(view.H / view.h) * 100}%`,
            }}
          >
            <ScreenShot version={tone} />
          </div>
        ) : (
          <ScreenShot version={tone} />
        )
      ) : null}
      {/* an empty frame standing in for a hidden original carries no marks: boxes over nothing read as
          a broken picture, and the list beside it names the clues */}
      {hidden ? null : children}
    </div>
  )
}

// Where a clue's number badge sits on its box: a corner, centred on the left or right edge, or just
// past an edge when the box is small or sits in a run of text ('out' is the right one).
const BADGE_AT = {
  tl: 'left-[calc(var(--badge,20px)/-2.5)] top-[calc(var(--badge,20px)/-2.5)]',
  tr: 'right-[calc(var(--badge,20px)/-2.5)] top-[calc(var(--badge,20px)/-2.5)]',
  bl: 'left-[calc(var(--badge,20px)/-2.5)] bottom-[calc(var(--badge,20px)/-2.5)]',
  br: 'right-[calc(var(--badge,20px)/-2.5)] bottom-[calc(var(--badge,20px)/-2.5)]',
  l: 'left-[calc(var(--badge,20px)/-2)] top-1/2 -translate-y-1/2',
  r: 'right-[calc(var(--badge,20px)/-2)] top-1/2 -translate-y-1/2',
  out: 'left-[calc(100%+4px)] top-1/2 -translate-y-1/2',
  'out-top': 'left-[calc(100%+4px)] top-[calc(var(--badge,20px)/-2.5)]',
  before: 'right-[calc(100%+4px)] top-1/2 -translate-y-1/2',
  above: 'left-0 bottom-[calc(100%+4px)]',
  below: 'left-0 top-[calc(100%+4px)]',
}

/*
  A box close to the photo's edge would push its badge past it, where the photo cuts it off. So the
  side the badge hangs over stops 2px inside the photo: a box's own % of its width (or height) gives
  how far away the photo's edge is. Turned boxes sit well inside, so their badges never reach it.
*/
function keepInside(rect: Rect): React.CSSProperties {
  const at = rect.b ?? 'tl'
  const hang = at === 'l' || at === 'r' ? 'calc(var(--badge,20px)/-2)' : 'calc(var(--badge,20px)/-2.5)'
  const upTo = (gap: number, size: number) => `max(${hang}, calc(${((-gap / size) * 100).toFixed(2)}% + 2px))`
  const right = 100 - rect.x - rect.w
  const bottom = 100 - rect.y - rect.h
  const far = (gap: number, size: number) => `${((gap / size) * 100).toFixed(2)}%`
  if (at === 'above' || at === 'below')
    return { left: `min(0px, calc(${far(100 - rect.x, rect.w)} - var(--badge,20px) - 2px))` }
  if (at === 'out' || at === 'before') {
    const half = 'var(--badge,20px)/2 + 2px'
    return { top: `clamp(calc(${far(-rect.y, rect.h)} + ${half}), 50%, calc(${far(100 - rect.y, rect.h)} - ${half}))` }
  }
  return {
    left: at === 'tl' || at === 'bl' || at === 'l' ? upTo(rect.x, rect.w) : undefined,
    right: at === 'tr' || at === 'br' || at === 'r' ? upTo(right, rect.w) : undefined,
    top: at === 'tl' || at === 'tr' || at === 'out-top' ? upTo(rect.y, rect.h) : undefined,
    bottom: at === 'bl' || at === 'br' ? upTo(bottom, rect.h) : undefined,
  }
}

// Marks never use a verdict colour. Clues are solid, changes dashed, each with a halo for contrast.
const TONE = {
  clue: { stroke: 'var(--marker)', badge: 'bg-marker text-marker-ink', dash: false },
  change: { stroke: 'var(--change)', badge: 'bg-change text-change-ink', dash: true },
  scan: { stroke: 'var(--marker)', badge: 'bg-marker text-marker-ink', dash: false },
}

export function ClueOutline({
  rect,
  n,
  label,
  labelBelow = false,
  tone = 'clue',
  delay = 0,
  animate = false,
  highlight = false,
  labelStyle,
}: {
  rect: Rect
  n?: number
  label?: string
  labelBelow?: boolean
  tone?: keyof typeof TONE
  delay?: number
  animate?: boolean
  highlight?: boolean
  /** Lets a caller fade the label on its own, e.g. so a wipe never cuts it in half. */
  labelStyle?: React.CSSProperties
}) {
  const t = TONE[tone]
  // pointed at in the list, its lines get stronger and its fill stays as it is, so what it marks can still be read
  const line = highlight ? 2.5 : 1.5
  const halo = `0 0 0 ${highlight ? 3 : 1}px var(--marker-halo)`
  // a label sits above the box, flush with whichever side keeps it inside the photo
  const flushRight = rect.x + rect.w / 2 > 58
  // a box at the photo's edge (a skyline, say) takes its label inside: the frame would cut it off
  const inset = (gap: number, size: number) => `calc(${((-gap / size) * 100).toFixed(2)}% + 6px)`
  const labelAt: React.CSSProperties = {
    top: labelBelow ? undefined : `max(-30px, ${inset(rect.y, rect.h)})`,
    ...(flushRight
      ? { right: `max(0px, ${inset(100 - rect.x - rect.w, rect.w)})` }
      : { left: `max(0px, ${inset(rect.x, rect.w)})` }),
  }
  return (
    <div
      aria-hidden
      className="absolute select-none forced-color-adjust-none"
      style={{
        left: `${rect.x}%`,
        top: `${rect.y}%`,
        width: `${rect.w}%`,
        height: `${rect.h}%`,
        rotate: rect.r ? `${rect.r}deg` : undefined,
        animation: animate ? `outline-in 360ms var(--ease) ${delay}ms both` : undefined,
      }}
    >
      <div
        className="absolute inset-0 rounded-[6px] transition-[box-shadow] duration-[var(--dur-press)]"
        style={{
          boxShadow: t.dash ? halo : `inset 0 0 0 ${line}px ${t.stroke}, ${halo}`,
          outline: t.dash ? `${line}px dashed ${t.stroke}` : undefined,
          outlineOffset: t.dash ? `${-line}px` : undefined,
          background: `color-mix(in oklab, ${t.stroke} 8%, transparent)`,
        }}
      />
      {/* data-whole: the divider of a before and after keeps off it (compare-slider.tsx) */}
      {label ? (
        <span
          data-whole
          className={cn(
            'absolute inline-flex h-6 select-none items-center whitespace-nowrap rounded-[6px] px-2 text-small font-medium shadow-[0_1px_2px_var(--marker-halo),0_4px_12px_-4px_rgb(10_37_64/0.35)]',
            labelBelow && 'top-full mt-1.5',
            tone === 'change' ? 'bg-change text-change-ink' : 'bg-marker text-marker-ink',
          )}
          style={{ ...labelAt, ...labelStyle }}
        >
          {label}
        </span>
      ) : null}
      {n ? (
        <span
          data-whole
          className={cn(
            // size comes from --badge / --badge-text so scaled previews can keep the numbers readable
            'tabular absolute grid size-[var(--badge,20px)] place-items-center rounded-full text-[length:var(--badge-text,11px)] font-semibold leading-none shadow-[0_0_0_1.5px_var(--marker-halo)]',
            BADGE_AT[rect.b ?? 'tl'],
            t.badge,
          )}
          style={keepInside(rect)}
        >
          {/* digits stay upright when the box is turned */}
          <span style={{ rotate: rect.r ? `${-rect.r}deg` : undefined }}>{n}</span>
        </span>
      ) : null}
    </div>
  )
}
