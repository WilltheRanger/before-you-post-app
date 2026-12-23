import { Dots } from './dots'
import { BAND_LABEL, type Band } from '@/components/brand/band'
import { RollText } from '@/components/brand/roll-text'
import { cn } from '@/lib/utils'

export type ChipState = Band | 'checking' | 'fixing' | 'unscored' | 'unknown'

// A solid fill from the dusk sky, warmer as the guess lands closer: indigo, orange, red. The words
// carry the meaning; colour backs them up.
const FILL: Record<ChipState, string> = {
  block: 'bg-block-tint text-block',
  town: 'bg-town-tint text-town',
  far: 'bg-far-tint text-far',
  checking: 'bg-ink-1 text-page',
  fixing: 'bg-ink-1 text-page',
  unscored: 'bg-surface text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)]',
  unknown: 'bg-surface text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)]',
}
const TEXT: Record<ChipState, string> = {
  ...BAND_LABEL,
  checking: 'Checking',
  fixing: 'Fixing',
  unscored: 'Not scored',
  unknown: 'Couldn’t check',
}
// Exactly two sizes, which follow the photo's: 'hero' for the large ones (the landing page's, and the
// app's where it fills half a desktop window), 'app' for the rest.
const SIZE = {
  hero: 'gap-2 px-4 py-2.5 text-[15px] leading-5',
  app: 'gap-1.5 px-3 py-1.5 text-[13px] leading-[18px]',
} as const
/*
  Where the label sits. In a photo's corner it is flush with both edges: its outer corner follows
  the photo's own radius (2xl on landing photos, xl in the app, none on the app's full-bleed endings)
  and its inner corner is softer.
  'br' sits over the fixed half of a before and after slider. 'b' is the middle of a photo's bottom
  edge, for a phone screenshot narrower than the label.
  Without a corner it stands on its own, as a plain rounded label.

  With a line `over` it, which says whose answer it is, the words are a size larger: on the landing page,
  where nothing has explained the label yet.
*/
type Corner = 'tl' | 'bl' | 'br' | 'b'
const SHAPE: Record<Corner, Record<'none' | 'xl' | '2xl', string>> = {
  tl: { none: 'rounded-br-[10px]', xl: 'rounded-tl-xl rounded-br-[10px]', '2xl': 'rounded-tl-2xl rounded-br-[10px]' },
  bl: { none: 'rounded-tr-[10px]', xl: 'rounded-bl-xl rounded-tr-[10px]', '2xl': 'rounded-bl-2xl rounded-tr-[10px]' },
  br: { none: 'rounded-tl-[10px]', xl: 'rounded-br-xl rounded-tl-[10px]', '2xl': 'rounded-br-2xl rounded-tl-[10px]' },
  b: { none: 'rounded-t-[10px]', xl: 'rounded-t-[10px]', '2xl': 'rounded-t-[10px]' },
}

/*
  The verdict: a flat tinted label, flush in the photo's corner like a label on a print. No pill,
  no status dot, no shadow (the owner found the floating pill AI-looking and picked this, Dec 20).
  While a check or a fix runs it turns ink and shows Signal's typing dots. Its words roll when the
  answer changes.
*/
export function VerdictChip({
  state,
  size = 'app',
  over,
  corner,
  radius = '2xl',
  live = true,
  className,
}: {
  state: ChipState
  size?: keyof typeof SIZE
  over?: string
  corner?: Corner
  radius?: 'none' | 'xl' | '2xl'
  /** a status that can change (the flow); a grid of saved photos shows still labels instead */
  live?: boolean
  className?: string
}) {
  const busy = state === 'checking' || state === 'fixing'
  const words = (
    <>
      {busy ? <Dots className="opacity-80" /> : null}
      <RollText text={TEXT[state]} />
    </>
  )
  return (
    <span
      role={live ? 'status' : undefined}
      className={cn(
        'whitespace-nowrap font-semibold transition-colors duration-[var(--dur-menu)] ease-[var(--ease)]',
        // as wide as its longest words, so it holds still while they change
        over ? 'flex min-w-[10.75rem] flex-col px-4 pb-2.5 pt-2.5' : cn('inline-flex items-center tracking-[-0.005em]', SIZE[size]),
        corner ? SHAPE[corner][radius] : 'rounded-lg',
        FILL[state],
        className,
      )}
    >
      {over ? (
        <>
          <span className="text-small font-medium leading-5">{over}</span>
          <span className="flex items-center gap-2 text-lead leading-7 tracking-[-0.01em]">{words}</span>
        </>
      ) : (
        words
      )}
    </span>
  )
}
