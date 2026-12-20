import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  The privacy level: how hard the fix works. Three words in a soft pill, and a white knob slides
  between them (the owner's pick, Dec 20, after chatcn's reasoning-effort control on 21st.dev).
  Like a model's effort picker it names the level and nothing else: it never lists what a level
  changes or hides. Normal is the default; Max is opt-in in the plan and warns before it runs.

  A radio group with roving focus: Tab lands on the chosen level, the arrow keys move the choice.
  The knob is one transform, so it slides on the compositor; under reduced motion it jumps.
*/

export const LEVELS = ['normal', 'strong', 'max'] as const
export type Level = (typeof LEVELS)[number]
export const LEVEL_NAME: Record<Level, string> = { normal: 'Normal', strong: 'Strong', max: 'Max' }

export const isLevel = (v: string | null | undefined): v is Level => (LEVELS as readonly string[]).includes(v ?? '')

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
  const buttons = React.useRef<(HTMLButtonElement | null)[]>([])

  const step = (by: number) => {
    const next = Math.min(LEVELS.length - 1, Math.max(0, index + by))
    onChange(LEVELS[next])
    buttons.current[next]?.focus()
  }

  return (
    <div
      role="radiogroup"
      aria-label="Privacy level"
      className={cn('relative grid grid-cols-3 rounded-full bg-pill-track p-[3px]', className)}
      onKeyDown={(e) => {
        if (e.key === 'ArrowRight' || e.key === 'ArrowDown') step(1)
        else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') step(-1)
        else if (e.key === 'Home') step(-LEVELS.length)
        else if (e.key === 'End') step(LEVELS.length)
        else return
        e.preventDefault()
      }}
    >
      <span
        aria-hidden
        className="absolute inset-y-[3px] left-[3px] w-[calc((100%-6px)/3)] rounded-full bg-card shadow-[0_1px_2px_rgb(10_37_64/0.12),0_2px_8px_-2px_rgb(10_37_64/0.18)] transition-transform duration-[340ms] ease-[var(--ease)] motion-reduce:transition-none"
        style={{ transform: `translateX(${index * 100}%)` }}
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
            'relative h-10 cursor-pointer rounded-full text-[15px] font-medium transition-colors duration-200',
            i === index ? 'text-ink-1' : 'text-ink-3 hover:text-ink-2',
          )}
        >
          {LEVEL_NAME[level]}
        </button>
      ))}
    </div>
  )
}
