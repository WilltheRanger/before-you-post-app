import { ClueOutline, PhotoSlot } from '@/components/product/photo-slot'
import { VerdictChip } from '@/components/product/verdict-chip'
import { RESULTS } from '@/lib/results'
import { getSample } from '@/lib/samples'
import { cn } from '@/lib/utils'

/*
  What happens to a photo, as four pictures of one street sign: the clue, what it became, the check and the answer.
  The labels are the app's own. The whole order, with every request, is in docs/photo-fixer.md.
*/
const porch = getSample('porch')
const { original, fixed } = porch.photo!
const VIEW = { x: 0, y: 140, w: 400, h: 328, W: 928, H: 1152 }
const sign = porch.clues.find((c) => c.type === 'Street sign')!.rect!
const SIGN = {
  x: ((sign.x / 100) * VIEW.W - VIEW.x) / (VIEW.w / 100),
  y: ((sign.y / 100) * VIEW.H - VIEW.y) / (VIEW.h / 100),
  w: ((sign.w / 100) * VIEW.W) / (VIEW.w / 100),
  h: ((sign.h / 100) * VIEW.H) / (VIEW.h / 100),
}

const STEPS: { name: string; says: string; shows: string }[] = [
  {
    name: 'Find',
    says: 'An AI marks what gives the place away: signs, house numbers, skylines, barcodes.',
    shows: 'The street sign in the porch photo, outlined',
  },
  {
    name: 'Swap',
    says: 'Each clue becomes a made-up one. The rest of the photo stays as it was.',
    shows: 'The same sign with a made-up street name',
  },
  {
    name: 'Check again',
    says: 'An AI tries to find the place again, and our code looks up every name that is left on a map.',
    shows: 'The fixed photo while it is checked',
  },
  {
    name: 'Decide',
    says: 'Our own code decides, not the AI. If a real address can still be read, the photo fails.',
    shows: 'The fixed photo with the answer: far off',
  },
]

// the test in which a photo passed and was found all the same
const missed = RESULTS.groups.find((g) => g.passedButPlaced)!

export function HowItWorks() {
  return (
    <section
      id="how"
      aria-labelledby="how-title"
      className="mx-auto max-w-[1344px] scroll-mt-4 px-6 py-16 max-md:scroll-mt-10 md:px-12 md:py-24"
    >
      <h2 id="how-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
        How it works
      </h2>
      <p className="mt-4 text-lead text-ink-2 max-lg:text-balance">The same four steps for every photo.</p>
      <ol className="mt-8 grid gap-x-6 gap-y-6 md:mt-10 md:grid-cols-2 md:gap-y-12 lg:grid-cols-4">
        {STEPS.map((step, i) => (
          <li key={step.name} className="max-md:grid max-md:grid-cols-[8.5rem_minmax(0,1fr)] max-md:gap-x-4">
            <Picture step={i} />
            <div>
              <h3 className="text-lead font-semibold text-ink-1 md:mt-4">{step.name}</h3>
              <p className="mt-1 max-w-[24rem] text-body text-ink-2">{step.says}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="mt-10 max-w-[44rem] text-lead text-ink-2 md:mt-12">
        “Far off” means the photo passed our check. It isn’t a distance or a promise: in one of our two tests, a strong AI
        still found {missed.passedButPlaced} of the {missed.passed} photos that had passed.
      </p>
    </section>
  )
}

/* The sign as each step leaves it. The dots of "Checking" stand still, because nothing is being checked here. */
function Picture({ step }: { step: number }) {
  const photo = step ? fixed : original
  const corner = 'absolute bottom-0 left-0'
  return (
    <PhotoSlot slot={STEPS[step].shows} aspect={`${VIEW.w} / ${VIEW.h}`} photo={{ original: photo, fixed: photo }} tone="fixed" view={VIEW}>
      {step < 2 ? <ClueOutline rect={SIGN} label={step ? 'Made-up name' : 'Street sign'} tone={step ? 'change' : 'clue'} /> : null}
      {step === 2 ? <VerdictChip state="checking" size="hero" corner="bl" radius="xl" className={cn(corner, '[--run:paused] max-md:px-3 max-md:py-1.5')} /> : null}
      {step === 3 ? (
        <>
          <VerdictChip state={porch.after} over="How close an AI gets" corner="bl" radius="xl" className={cn(corner, 'max-md:hidden')} />
          <VerdictChip state={porch.after} size="app" corner="bl" radius="xl" className={cn(corner, 'md:hidden')} />
        </>
      ) : null}
    </PhotoSlot>
  )
}
