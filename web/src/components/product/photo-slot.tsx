import * as React from 'react'
import { cn } from '@/lib/utils'
import type { Rect } from '@/lib/samples'

/*
  Empty image slot: a plain surface step at the photo's exact ratio, no text inside.
  What belongs here is kept in data-slot (and in assets.md), never on the page.
*/
export function PhotoSlot({
  aspect = '4 / 5',
  slot,
  tone = 'original',
  className,
  children,
  radius = 'rounded-xl',
}: {
  aspect?: string
  slot: string
  tone?: 'original' | 'fixed'
  className?: string
  children?: React.ReactNode
  radius?: string
}) {
  return (
    <div
      data-slot={slot}
      role="img"
      aria-label={slot}
      className={cn('relative w-full overflow-hidden', radius, tone === 'fixed' ? 'bg-slot-fixed' : 'bg-slot', className)}
      style={{ aspectRatio: aspect }}
    >
      {children}
    </div>
  )
}

const TONE = {
  clue: { stroke: 'var(--band-block)', badge: 'bg-block text-white', dash: false },
  change: { stroke: 'var(--brand)', badge: 'bg-brand text-white', dash: true },
  scan: { stroke: 'var(--ink-1)', badge: 'bg-ink-1 text-white', dash: false },
}

export function ClueOutline({
  rect,
  n,
  tone = 'clue',
  delay = 0,
  animate = false,
  highlight = false,
}: {
  rect: Rect
  n?: number
  tone?: keyof typeof TONE
  delay?: number
  animate?: boolean
  highlight?: boolean
}) {
  const t = TONE[tone]
  return (
    <div
      aria-hidden
      className="absolute"
      style={{
        left: `${rect.x}%`,
        top: `${rect.y}%`,
        width: `${rect.w}%`,
        height: `${rect.h}%`,
        animation: animate ? `outline-in 360ms var(--ease) ${delay}ms both` : undefined,
      }}
    >
      <div
        className="absolute inset-0 rounded-[6px] transition-[box-shadow] duration-[var(--dur-press)]"
        style={{
          boxShadow: t.dash ? undefined : `inset 0 0 0 ${highlight ? 2.5 : 1.75}px ${t.stroke}`,
          outline: t.dash ? `1.75px dashed ${t.stroke}` : undefined,
          outlineOffset: t.dash ? '-1.75px' : undefined,
          background: highlight ? 'rgb(255 255 255 / 0.18)' : undefined,
        }}
      />
      {n ? (
        <span
          className={cn(
            // size comes from --badge / --badge-text so scaled previews can keep the numbers readable
            'tabular absolute left-[calc(var(--badge,20px)/-2.5)] top-[calc(var(--badge,20px)/-2.5)] grid size-[var(--badge,20px)] place-items-center rounded-full text-[length:var(--badge-text,11px)] font-semibold leading-none',
            t.badge,
          )}
        >
          {n}
        </span>
      ) : null}
    </div>
  )
}
