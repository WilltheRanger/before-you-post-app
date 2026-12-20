import { Check, CircleDashed } from 'lucide-react'
import { Dots } from './dots'
import { BAND_LABEL, BandMark, type Band } from '@/components/brand/band'
import { RollText } from '@/components/brand/roll-text'
import { cn } from '@/lib/utils'

export type ChipState = Band | 'checking' | 'fixing' | 'unknown'

// Quiet tinted chips: a soft fill with dark text in the same hue, so the photo stays the hero.
// Shape and words carry the meaning; colour only backs it up.
const FILL: Record<ChipState, string> = {
  block: 'bg-block-tint text-block ring-block/25',
  town: 'bg-town-tint text-town ring-town/25',
  far: 'bg-far-tint text-far ring-far/25',
  checking: 'bg-ink-1 text-page ring-transparent',
  fixing: 'bg-ink-1 text-page ring-transparent',
  unknown: 'bg-surface text-ink-1 ring-hairline-strong',
}
const TEXT: Record<ChipState, string> = {
  ...BAND_LABEL,
  checking: 'Checking',
  fixing: 'Fixing quietly',
  unknown: 'Couldn’t check',
}

/* The verdict chip: a solid pill like Signal's message chip. Its words roll when the band changes. */
export function VerdictChip({
  state,
  size = 'md',
  className,
}: {
  state: ChipState
  size?: 'sm' | 'md' | 'lg'
  className?: string
}) {
  const busy = state === 'checking' || state === 'fixing'
  return (
    <span
      role="status"
      className={cn(
        'inline-flex items-center gap-2 whitespace-nowrap rounded-full font-medium ring-1 ring-inset',
        busy
          ? 'shadow-[inset_0_1px_0_rgb(255_255_255/0.14),0_1px_2px_var(--shadow-1),0_4px_10px_-4px_var(--shadow-2)]'
          : 'shadow-[inset_0_1px_0_var(--chip-highlight),0_1px_2px_var(--shadow-1),0_4px_10px_-4px_var(--shadow-2)]',
        'transition-colors duration-[var(--dur-menu)] ease-[var(--ease)]',
        size === 'sm' && 'h-7 pl-2 pr-3 text-small',
        size === 'md' && 'h-9 pl-2.5 pr-4 text-body',
        size === 'lg' && 'h-11 pl-3 pr-5 text-lead',
        FILL[state],
        className,
      )}
    >
      {busy ? (
        <span className={cn('grid place-items-center', size === 'lg' ? 'size-6' : 'size-5')}>
          <Dots />
        </span>
      ) : state === 'far' ? (
        <Check className={size === 'lg' ? 'size-5' : 'size-4'} strokeWidth={2.25} aria-hidden />
      ) : state === 'unknown' ? (
        <CircleDashed className={size === 'lg' ? 'size-5' : 'size-4'} strokeWidth={2.25} aria-hidden />
      ) : (
        <BandMark band={state} tone="current" className={size === 'lg' ? 'size-6' : 'size-5'} />
      )}
      <RollText text={TEXT[state]} />
    </span>
  )
}
