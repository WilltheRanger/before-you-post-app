import { Reveal } from '@/components/site/reveal'
import { ClueOutline, PhotoSlot } from '@/components/product/photo-slot'
import { VerdictChip } from '@/components/product/verdict-chip'
import { getSample, type Rect } from '@/lib/samples'
import { cn } from '@/lib/utils'
import porchBare from '@/assets/photos/check/porch-bare.webp'

/*
  What our server does with a photo, as five pictures of one corner of the porch. Under each, on blue, what
  the AI does, with a dot for every request, and on white what our own code does. The order and the counts
  are the server's (pilot/scripts/cost_of_a_fix.py prints them). The fourth picture is what the check sees:
  the server takes its own lettering off first (pilot/byp/fix/bare.py), because its rules fail every sign
  that can be read. It was made by that code from the recorded fix.
*/
const porch = getSample('porch')
const { original, fixed } = porch.photo!
const VIEW = { x: 0, y: 150, w: 465, h: 470, W: 928, H: 1152 }
const inView = (r: Rect): Rect => ({
  x: ((r.x / 100) * VIEW.W - VIEW.x) / (VIEW.w / 100),
  y: ((r.y / 100) * VIEW.H - VIEW.y) / (VIEW.h / 100),
  w: ((r.w / 100) * VIEW.W) / (VIEW.w / 100),
  h: ((r.h / 100) * VIEW.H) / (VIEW.h / 100),
})
const MARKS = porch.clues.flatMap((c) => (c.rect && c.type !== 'House number' ? [{ ...c, rect: inView(c.rect) }] : []))
// what each becomes, as the recorded fix wrote it
const PICKED: Record<string, string> = { 'Street sign': 'River St', 'Cross street': 'Grant Ln', Skyline: 'Trees' }

const STEPS: { name: string; shows: string; requests: number; ai: string; code: string }[] = [
  {
    name: 'Find',
    shows: 'A corner of the porch photo, with its two street signs and the skyline outlined',
    requests: 5,
    ai: 'Boxes every clue it can see.',
    code: 'Our own text and barcode readers look too.',
  },
  {
    name: 'Choose',
    shows: 'What each one becomes: River St, Grant Ln and trees',
    requests: 2,
    ai: 'Picks the ones that give the place away.',
    code: 'Picks street names the map doesn’t have near you.',
  },
  {
    name: 'Swap',
    shows: 'The same corner with the new street names, and trees in place of the skyline',
    requests: 3,
    ai: 'Paints a stand-in for each one.',
    code: 'Pastes back only those parts and proofreads them.',
  },
  {
    name: 'Attack again',
    shows: 'The copy that gets attacked: both street signs are blank',
    requests: 6,
    ai: 'Says whether a search could still find the place.',
    code: 'Takes our lettering off first, then looks up every name that’s left.',
  },
  {
    name: 'Decide',
    shows: 'The fixed photo with its answer',
    requests: 0,
    ai: 'Has no say.',
    code: 'If any original sign can still be read, the photo fails.',
  },
]

export function HowItWorks() {
  return (
    <section
      id="how"
      aria-labelledby="how-title"
      className="mx-auto max-w-[1344px] px-6 py-16 max-md:scroll-mt-10 md:px-12 md:py-24"
    >
      <Reveal data-stagger className="flex flex-col gap-4">
        <h2 id="how-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          The AI attacks, the code decides
        </h2>
        <p className="text-lead text-ink-2">
          Fixing this photo takes 16 requests to three AI models. None of them has the last word.
        </p>
      </Reveal>
      <Reveal delay={80} data-settle className="mt-10 overflow-hidden rounded-2xl bg-surface ring-1 ring-hairline">
        <ol className="lg:grid lg:grid-cols-5 lg:grid-rows-[auto_auto_1fr_auto]">
          {STEPS.map((step, i) => (
            <li
              key={step.name}
              className={cn(
                'grid grid-cols-[7rem_1fr] grid-rows-[auto_auto_1fr] gap-x-4 p-4 md:grid-cols-[12rem_1fr] md:gap-x-6 md:p-6',
                'lg:row-span-4 lg:grid-cols-1 lg:grid-rows-subgrid lg:gap-0 lg:p-0',
                i > 0 && 'border-t border-hairline lg:border-0',
              )}
            >
              {/* a white line between two pictures, drawn over the edge so that all five stay the same size */}
              <div className={cn('relative row-span-3 lg:row-span-1', i > 0 && 'after:absolute after:inset-y-0 after:left-0 after:w-[3px] after:bg-surface max-lg:after:hidden')}>
                <Picture step={i} />
              </div>
              <h3 className="text-lead font-medium text-ink-1 lg:px-5 lg:pb-4 lg:pt-5">{step.name}</h3>
              <div className="mt-2 flex flex-col gap-1 rounded-lg bg-panel-blue px-3 py-2.5 lg:mt-0 lg:rounded-none lg:px-5 lg:py-5">
                <p className="flex h-5 items-center gap-2 text-small font-medium text-ink-1">
                  AI
                  <span role="img" aria-label={step.requests ? `${step.requests} requests` : 'No requests'} className="flex gap-1">
                    {Array.from({ length: step.requests }, (_, n) => (
                      <span key={n} className="size-2 rounded-full bg-ink-1" />
                    ))}
                  </span>
                </p>
                <p className="text-body text-ink-1">{step.ai}</p>
              </div>
              <div className="flex flex-col gap-1 px-3 pt-2.5 lg:px-5 lg:pb-6 lg:pt-5">
                <p className="h-5 text-small font-medium leading-5 text-ink-1">Our code</p>
                <p className="text-body text-ink-2">{step.code}</p>
              </div>
            </li>
          ))}
        </ol>
      </Reveal>
      <p className="mt-4 text-small text-ink-2">
        Each dot is one request. If the photo still leaks, it goes round again from Choose, twice at most.
      </p>
    </section>
  )
}

/* One corner of the porch as each step leaves it. On a phone the pictures are too small for the names, and on a
   small laptop for the one in the middle. */
function Picture({ step }: { step: number }) {
  const photo = step < 2 ? original : step === 3 ? porchBare : fixed
  const bare = step === 3
  return (
    <PhotoSlot
      slot={STEPS[step].shows}
      aspect={`${VIEW.w} / ${VIEW.h}`}
      radius="rounded-lg lg:rounded-none"
      photo={{ original: photo, fixed: photo }}
      tone="fixed"
      view={bare ? undefined : VIEW}
    >
      {step < 2 ? (
        <div className="absolute inset-0 max-lg:[&_span]:hidden">
          {MARKS.map((c) => (
            <div key={c.n} className={cn('contents', c.type === 'Cross street' && 'max-xl:[&_span]:hidden')}>
              <ClueOutline
                rect={c.rect}
                label={step === 0 ? c.type : PICKED[c.type]}
                tone={step === 0 ? 'clue' : 'change'}
                labelBelow={c.type === 'Cross street'}
              />
            </div>
          ))}
        </div>
      ) : null}
      {step === 4 ? <VerdictChip state={porch.after} size="hero" corner="bl" radius="none" live={false} className="absolute bottom-0 left-0" /> : null}
    </PhotoSlot>
  )
}
