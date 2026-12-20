import { Check, CircleDashed } from 'lucide-react'
import { Dots } from './dots'
import { BAND_LABEL, BandMark, type Band } from '@/components/brand/band'
import { RollText } from '@/components/brand/roll-text'
import { cn } from '@/lib/utils'

export type ChipState = Band | 'checking' | 'fixing' | 'unknown'

const FILL: Record<ChipState, string> = {
  block: 'bg-block text-white',
  town: 'bg-town text-white',
  far: 'bg-far text-white',
  checking: 'bg-ink-1 text-white',
  fixing: 'bg-ink-1 text-white',
  unknown: 'bg-surface text-ink-1 shadow-[inset_0_0_0_1.5px_var(--hairline-strong)]',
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
        'inline-flex items-center gap-2 rounded-full font-medium transition-colors duration-[var(--dur-menu)] ease-[var(--ease)]',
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
