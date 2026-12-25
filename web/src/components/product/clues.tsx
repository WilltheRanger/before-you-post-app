import * as React from 'react'
import { Check, FileText } from 'lucide-react'
import { cn } from '@/lib/utils'
import { LOOK_ALIKE } from '@/lib/api'
import { crop } from '@/lib/crop'
import type { Clue, Rect, Sample } from '@/lib/samples'
import { inView, kept, mayKeep, yours } from '@/lib/outcome'
import { Button } from '@/components/ui/button'
import { PhotoSlot } from './photo-slot'
import { CompactContext } from './layout-context'
import { useGuard } from './guard'

/*
  What gives a photo away, as close-ups cut from the photo itself. On a desktop the list has one layout
  from the first look to the answer: a frame for the original's close-up, one beside it for the fixed copy's,
  then the clue's name and what happened to it. The second frame waits empty, gets a tick when the clue
  has been swapped, and holds the close-up once there is a fixed copy. So nothing on the right of the
  photo moves about while the person waits: the frames fill in. A phone has no room for pairs under the
  photo while it waits, so there the clues sit in two columns and the pairs come with the answer.
*/

const size = (sample: Sample): [number, number] =>
  // the photos are 928 by 1152; the drawn screenshot is laid out at 390 by 844
  sample.screen ? [390, 844] : (sample.size ?? [928, 1152])

const SHAPE = 7 / 4
const PAIR = 2 * SHAPE + 0.0625 // two close-ups and the 4 px between them

/*
  How wide a close-up is on a desktop: as large as leaves the whole list in the window, with what is over and
  under it (`taken`: 465 px for a headline, two lines and the buttons, and 76 less in a short window, where the
  buttons share a row). The 17 and 13 px are a row's padding and its line. An answer is told by its pictures, so
  there they may grow to a third of the column each, as long as the names beside them keep 168 px.
*/
const shot = (rows: number, taken: number) =>
  ({
    '--tall': `calc(((100dvh - ${taken}px) / ${rows} - 17px) * ${SHAPE})`,
    '--short': `calc(((100dvh - ${taken - 76}px) / ${rows} - 13px) * ${SHAPE})`,
  }) as React.CSSProperties
const SHOT = '[--shot:min(23.5cqw,clamp(72px,var(--tall),128px))] [@media(max-height:720px)]:[--shot:min(23.5cqw,clamp(72px,var(--short),112px))]'
const LARGE =
  '[--shot:min(33cqw,(100cqw-192px)/2,clamp(72px,var(--tall),200px))] [@media(max-height:720px)]:[--shot:min(33cqw,(100cqw-192px)/2,clamp(72px,var(--short),200px))]'

/* A frame the size of a close-up, or of a pair. It is there before its picture is, so nothing moves when
   one comes in. */
function Frame({ wide = false, className, children }: { wide?: boolean; className?: string; children?: React.ReactNode }) {
  return (
    <div
      className={cn('relative shrink-0 rounded-md bg-hairline', wide ? 'w-[calc(2*var(--shot)+4px)]' : 'w-[var(--shot)]', className)}
      style={{ aspectRatio: wide ? PAIR : SHAPE }}
    >
      {children}
    </div>
  )
}

/** One close-up. `wide` is as long as a pair, for a clue that is the same in both copies. */
function CloseUp({
  sample,
  c,
  tone,
  wide = false,
  badge,
  arrives,
  wipe,
}: {
  sample: Sample
  c: Clue & { rect: Rect }
  tone: 'original' | 'fixed'
  wide?: boolean
  /** its number on the corner, as on the photo: white where it was found, and in the change colour once swapped */
  badge?: 'clue' | 'change'
  /** just found: it fades in over its empty frame after this many ms */
  arrives?: number
  /** the fixed copy wipes in after this many ms: over its empty frame, or over the original where that is all there is */
  wipe?: number
}) {
  const aspect = wide ? PAIR : SHAPE
  const at = { photo: sample.photo, screen: sample.screen, aspect: String(aspect), radius: 'rounded-md', view: crop(c.rect, size(sample), aspect) }
  return (
    <Frame wide={wide} className={sample.photo && 'on-photo'}>
      <div style={arrives === undefined ? undefined : fadeIn(arrives)}>
        {tone === 'fixed' && wipe !== undefined ? null : (
          <PhotoSlot {...at} slot={wide ? c.type : `${c.type}, ${tone}`} tone={tone} />
        )}
        {wipe === undefined ? null : (
          <div className="absolute inset-0" style={{ animation: `wipe-in 560ms var(--ease) ${wipe}ms both` }}>
            <PhotoSlot {...at} slot={`${c.type}, fixed`} tone="fixed" />
          </div>
        )}
        {badge ? (
          <span
            aria-hidden
            className={cn(
              'tabular absolute -left-1.5 -top-1.5 grid size-5 place-items-center rounded-full text-[11px] font-semibold leading-none shadow-[0_0_0_1.5px_var(--marker-halo)] transition-colors duration-300 max-lg:size-[18px]',
              badge === 'change' ? 'bg-change text-change-ink' : 'bg-marker text-marker-ink',
            )}
          >
            {c.n}
          </span>
        ) : null}
      </div>
    </Frame>
  )
}

const fadeIn = (ms: number): React.CSSProperties => ({ animation: `overlay-in 420ms var(--ease) ${ms}ms both` })

const located = (c: Clue): c is Clue & { rect: Rect } => !!c.rect

/* The place kept for the fixed copy's close-up. The tick says the server has swapped the clue. */
function Place({ done = false }: { done?: boolean }) {
  return (
    <Frame className="grid place-items-center">
      {done ? <Check aria-hidden className="size-[18px] animate-[fade-rise_420ms_var(--ease)_both] text-ink-1" strokeWidth={2} /> : null}
    </Frame>
  )
}

/* A name and, once there is one, a second line. It has its room from the start, so when it comes only the
   name moves, up into place. A line that the two close-ups already show (`seen`) is for screen readers only. */
function Words({ c, says, small = false, seen = false }: { c: Clue; says?: string; small?: boolean; seen?: boolean }) {
  if (seen)
    return (
      <span className="block text-body font-medium text-ink-1">
        {c.type}
        <span className="sr-only">. {says}</span>
      </span>
    )
  return (
    <span className={cn('block min-w-0 transition-transform duration-300 ease-[var(--ease)]', !says && 'translate-y-2.5')}>
      <span className={cn('block text-ink-1', small ? 'text-small' : 'text-body font-medium')}>{c.type}</span>
      <span className={cn('block text-small text-ink-3 transition-opacity duration-300', !says && 'invisible opacity-0')}>{says || 'Swapped'}</span>
    </span>
  )
}

export function Clues({
  sample,
  clues,
  final = false,
  waiting = false,
  wipes = false,
  taken = 465,
  action,
  onKeep,
  onHover,
}: {
  sample: Sample
  clues: Clue[]
  /** an ending: there is a fixed copy, and each clue says what happened to it */
  final?: boolean
  /** still looking: empty frames hold the list's place, fading as they go down, since there may be more or fewer */
  waiting?: boolean
  /** a sample being fixed: its fixed copy is already here, so each close-up wipes in, in front of you */
  wipes?: boolean
  /** a desktop: how much of the window's height is for everything around the list */
  taken?: number
  /** an ending's quiet extras ("Download", "Save to your account"), by the column heads */
  action?: React.ReactNode
  /** an ending: puts one clue back as it was, or its fix again */
  onKeep?: (c: Clue) => void
  onHover?: (n: number | null) => void
}) {
  const compact = React.useContext(CompactContext)
  // under screen security the fixed close-ups stand alone, also while the photo shows the original: nothing here moves
  const hidden = useGuard().on && final
  if (!clues.length && !waiting) return <p className="text-body text-ink-2">Nothing to swap so far</p>
  if (compact && !final)
    return (
      <ul aria-label="Clues" className="grid grid-cols-2 gap-x-4 gap-y-2.5 [--shot:60px] max-[379px]:[--shot:50px]">
        {clues.map((c, i) => (
          <li
            key={c.n}
            className="flex animate-[fade-rise_420ms_var(--ease)_both] items-center gap-2.5 last:odd:col-span-2"
            style={{ animationDelay: `${i * 50}ms` }}
          >
            {located(c) ? (
              <CloseUp sample={sample} c={c} tone="original" badge={c.changed ? 'change' : 'clue'} wipe={wipes && c.changed ? i * 140 : undefined} />
            ) : (
              // data in the file has no place in the picture: a file mark stands where the others have a close-up
              <span aria-hidden className="grid h-8 w-[var(--shot)] shrink-0 place-items-center text-ink-3">
                <FileText className="size-[18px]" strokeWidth={1.5} />
              </span>
            )}
            <Words small c={c} says={inView(c) ? c.fix : c.changed ? (c.rect ? 'Swapped' : 'Removed') : undefined} />
          </li>
        ))}
      </ul>
    )
  const pair = 'flex shrink-0 gap-1'
  const column = 'w-[var(--shot)] shrink-0'
  const seen = clues.filter(located)
  // while it waits, sized for four at least, like the empty frames, so a short list doesn't grow when it comes in
  const rows = final ? Math.max(2, seen.length) : Math.max(4, seen.length, sample.clues.filter(located).length)
  const words = final ? 48 * (clues.length - seen.length) : 0 // a row for data in the file has no picture
  const row = 'flex min-h-12 items-center gap-4 border-b border-hairline py-2 lg:gap-5 [@media(max-height:720px)]:py-1.5'
  return (
    <div className={compact ? '[--shot:84px]' : final ? LARGE : SHOT} style={compact ? undefined : shot(rows, taken + words)}>
      {/* where the two don't fit on one line, the action goes above the column heads. Two buttons have that line to
          themselves in a narrow column, or the list would move when their words change ("Saving…"). */}
      <div className={cn('flex flex-wrap-reverse items-center gap-x-4', action ? '-mt-2 @max-[600px]:has-[button+div]:-mt-4' : 'pb-2')}>
        <span aria-hidden className={cn(pair, 'text-small text-ink-3', action && 'py-2')}>
          {hidden ? null : <span className={column}>Original</span>}
          <span>Fixed</span>
        </span>
        {action ? <div className="ml-auto max-[360px]:ml-0 max-[340px]:w-full @max-[600px]:has-[button+div]:w-full">{action}</div> : null}
      </div>
      <div className="border-t border-hairline">
        <ol aria-label="Clues">
          {[...seen, ...clues.filter((c) => !located(c))].map((c, i) => (
            <li
              key={c.n}
              onMouseEnter={() => onHover?.(c.n)}
              onMouseLeave={() => onHover?.(null)}
              className={row}
            >
              {!located(c) ? (
                // data in the file has nothing to show, so its two columns say it in words
                <span aria-hidden className={cn(pair, 'text-small text-ink-2')}>
                  {hidden ? null : <span className={column}>Saved</span>}
                  <span className={column}>{final || c.changed ? 'Removed' : null}</span>
                </span>
              ) : (final && kept(c)) || inView(c) ? (
                // cut from the copy that gets posted: what was swapped beside it shows as swapped here too
                <CloseUp sample={sample} c={c} tone={final ? 'fixed' : 'original'} wide={!hidden} badge="clue" arrives={final ? undefined : i * 50} />
              ) : (
                <div className={pair}>
                  {hidden ? null : <CloseUp sample={sample} c={c} tone="original" badge={c.changed && !final ? 'change' : 'clue'} arrives={final ? undefined : i * 50} />}
                  {final || (wipes && c.changed) ? (
                    <CloseUp sample={sample} c={c} tone="fixed" badge={hidden ? 'clue' : undefined} wipe={final ? undefined : i * 140} />
                  ) : (
                    <Place done={c.changed} />
                  )}
                </div>
              )}
              <div className="min-w-0" style={final ? undefined : fadeIn(i * 50)}>
                {located(c) ? (
                  <Words c={c} says={final || inView(c) || (wipes && c.changed) ? c.fix : c.changed ? 'Swapped' : undefined} seen={final && c.fix === LOOK_ALIKE} />
                ) : (
                  <span className="text-body font-medium text-ink-1">
                    {c.type}
                    {final || c.changed ? <span className="sr-only">, removed</span> : null}
                  </span>
                )}
                {onKeep && mayKeep(c) ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="-mb-1 -ml-2 h-8 px-2 text-small max-lg:-mb-2.5 max-lg:-mt-1.5 max-lg:h-11"
                    aria-label={`${yours(c) ? 'Use the fix' : 'Keep original'}: ${c.type}, clue ${c.n}`}
                    onClick={() => onKeep(c)}
                  >
                    {yours(c) ? 'Use the fix' : 'Keep original'}
                  </Button>
                ) : null}
              </div>
            </li>
          ))}
        </ol>
        {waiting
          ? [1, 0.6, 0.3].slice(clues.length).map((opacity) => (
              <div key={opacity} aria-hidden className={row} style={{ opacity }}>
                <div className={pair}>
                  <Place />
                  <Place />
                </div>
              </div>
            ))
          : null}
      </div>
    </div>
  )
}
