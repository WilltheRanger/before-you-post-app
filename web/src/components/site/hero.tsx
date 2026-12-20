import { Link } from 'wouter'
import { ShieldCheck } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { HoverArrow } from '@/components/ui/hover-arrow'
import { ClueOutline, PhotoSlot } from '@/components/product/photo-slot'
import { CompareSlider } from '@/components/product/compare-slider'
import { VerdictChip } from '@/components/product/verdict-chip'
import { getSample } from '@/lib/samples'
import { cn } from '@/lib/utils'

const porch = getSample('porch')
const shown = porch.clues.filter((c) => c.rect)
const card = 'rounded-2xl bg-surface p-3 shadow-[var(--shadow-deep)] ring-1 ring-hairline'

/*
  Hero: the copy on a pale wash, the product as layered cards on the right. Behind both, the signature
  gradient drifts slowly inside a band whose bottom edge is cut at 6 degrees; the cards straddle that
  edge. The band runs up behind the nav. The gradient appears nowhere else on the landing.
*/
export function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative isolate">
      <HeroMesh />
      <div className="mx-auto grid max-w-[1344px] items-center gap-14 px-6 pb-20 pt-8 md:px-12 md:pt-14 lg:min-h-[700px] lg:grid-cols-[minmax(0,540px)_1fr] lg:gap-10 lg:pb-28 lg:pt-6 xl:grid-cols-[minmax(0,620px)_1fr]">
        <div className="flex flex-col items-start gap-6">
          <span className="inline-flex h-8 items-center gap-2 rounded-full bg-surface pl-2.5 pr-3.5 text-small font-medium text-ink-1 shadow-[var(--shadow-card)] ring-1 ring-hairline">
            <ShieldCheck className="size-4 text-ink-2" strokeWidth={1.75} aria-hidden />
            Privacy check for photos
          </span>
          <h1
            id="hero-title"
            className="text-[40px] font-semibold leading-[44px] tracking-[-0.03em] text-ink-1 md:text-display md:leading-[62px] md:tracking-[-0.035em] xl:text-[72px] xl:leading-[74px] xl:tracking-[-0.04em]"
          >
            Post the photo, not your address
          </h1>
          <p className="max-w-[31rem] text-lead text-ink-2">
            Before You Post checks your photo the way a stalker’s AI would, quietly fixes what gives your place away, then
            checks again
          </p>
          <div className="flex flex-wrap items-center gap-x-7 gap-y-4 pt-2">
            <Button asChild size="lg" className="group gap-2.5 pr-5">
              <Link href="/check">
                Check a photo
                <HoverArrow />
              </Link>
            </Button>
            <Link
              href="/check?sample=porch"
              className="group inline-flex items-center gap-2 rounded-sm text-lead font-medium text-ink-1 transition-colors duration-[var(--dur-press)] hover:text-ink-2"
            >
              Try a sample photo
              <HoverArrow />
            </Link>
          </div>
        </div>
        <HeroStack />
      </div>
    </section>
  )
}

/*
  The signature gradient as a slow mesh: three hues drift over a pale base, 22 to 34 seconds a pass,
  only transform animates. The band's bottom edge rises 10.5vw across the page, a 6 degree cut, the
  same angle as the navy band further down. Still under reduced motion. The vivid hues sit low and
  right, behind the cards, so the copy always reads on the pale part.
*/
function HeroMesh() {
  const blob = 'absolute rounded-full motion-reduce:animate-none'
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-x-0 -top-20 -z-10 h-[calc(100%+80px-96px)] overflow-hidden [clip-path:polygon(0_0,100%_0,100%_calc(100%-10.5vw),0_100%)] lg:h-[calc(100%+80px-40px)]"
    >
      <div className="absolute inset-0 bg-[linear-gradient(170deg,var(--mesh-base-1)_20%,var(--mesh-base-2))]" />
      <div
        className={cn(
          blob,
          'right-[-25%] top-[38%] h-[70%] w-[110%] bg-[radial-gradient(closest-side,var(--mesh-cyan),transparent)] animate-[mesh-a_26s_ease-in-out_infinite_alternate]',
          'lg:right-[-20%] lg:top-[-6%] lg:h-[100%] lg:w-[54%] xl:right-[-12%] xl:top-[-8%] xl:h-[105%] xl:w-[58%]',
        )}
      />
      <div
        className={cn(
          blob,
          'right-[5%] top-[58%] h-[60%] w-[90%] bg-[radial-gradient(closest-side,var(--mesh-violet),transparent)] animate-[mesh-b_30s_ease-in-out_infinite_alternate]',
          'lg:right-[4%] lg:top-[46%] lg:h-[80%] lg:w-[40%] xl:right-[16%] xl:top-[34%] xl:h-[90%] xl:w-[44%]',
        )}
      />
      <div
        className={cn(
          blob,
          'right-[-30%] top-[70%] h-[55%] w-[100%] bg-[radial-gradient(closest-side,var(--mesh-blue),transparent)] animate-[mesh-c_22s_ease-in-out_infinite_alternate]',
          'lg:right-[-22%] lg:top-[52%] lg:h-[80%] lg:w-[48%] xl:right-[-14%] xl:top-[48%] xl:h-[85%] xl:w-[50%]',
        )}
      />
      <div
        className={cn(
          blob,
          'left-[-20%] top-[-10%] h-[70%] w-[90%] bg-[radial-gradient(closest-side,var(--mesh-soft),transparent)] animate-[mesh-b_34s_ease-in-out_infinite_alternate]',
          'lg:left-[-8%] lg:top-[4%] lg:h-[90%] lg:w-[52%]',
        )}
      />
    </div>
  )
}

/*
  The product as layered cards, each at real size so the type stays on the page's scale: the found
  screen at the back, the fixed result in front of it, offset down and right over the empty lower half
  of the photo (every clue sits in its upper half), and, where there is room, a small card for the
  hidden data. Positions come from the column's width (a size container).
*/
function HeroStack() {
  return (
    <div className="@container relative">
      <div className="relative mx-auto h-[calc(102cqw+128px)] max-w-[480px] @min-[36rem]:h-[580px] @min-[36rem]:w-[588px] @min-[36rem]:max-w-none">
        <FoundCard className="absolute left-0 top-0 w-[80cqw] @min-[36rem]:w-[340px]" />
        <FixedCard className="absolute left-[20cqw] top-[42cqw] w-[80cqw] @min-[36rem]:left-[228px] @min-[36rem]:top-[172px] @min-[36rem]:w-[360px]" />
        <HiddenDataCard className="absolute left-[-28px] top-[272px] hidden @min-[36rem]:flex" />
      </div>
    </div>
  )
}

function FoundCard({ className }: { className?: string }) {
  return (
    <div className={cn(card, className)} aria-hidden>
      <div className="flex items-center justify-between pl-1 pr-2">
        <VerdictChip state="block" size="sm" />
        <span className="text-small text-ink-3">3 clues</span>
      </div>
      <div className="mt-2.5">
        <PhotoSlot aspect="4 / 3" slot={porch.slot}>
          {shown.map((c) => (
            <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone="clue" />
          ))}
        </PhotoSlot>
      </div>
    </div>
  )
}

function FixedCard({ className }: { className?: string }) {
  return (
    <div className={cn(card, className)}>
      <div className="relative">
        <CompareSlider sample={{ ...porch, aspect: '4 / 3' }} showChanges initial={54} />
        <VerdictChip state="far" size="md" className="pointer-events-none absolute bottom-3 left-3" />
      </div>
      <div className="px-2 pb-1 pt-4" aria-hidden>
        <p className="text-body font-medium text-ink-1">After the fix</p>
        <dl className="mt-3 grid grid-cols-2 overflow-hidden rounded-xl ring-1 ring-hairline">
          <div className="flex flex-col gap-0.5 px-3 py-2.5">
            <dt className="text-small text-ink-3">Before</dt>
            <dd className="text-small font-medium text-block">Your block</dd>
          </div>
          <div className="flex flex-col gap-0.5 border-l border-hairline px-3 py-2.5">
            <dt className="text-small text-ink-3">After</dt>
            <dd className="text-small font-medium text-far">Far off</dd>
          </div>
        </dl>
      </div>
    </div>
  )
}

function HiddenDataCard({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={cn('flex items-center gap-3 rounded-xl bg-surface py-2.5 pl-2.5 pr-4 shadow-[var(--shadow-deep)] ring-1 ring-hairline', className)}
    >
      <span className="grid size-9 place-items-center rounded-lg bg-raised text-ink-1">
        <ShieldCheck className="size-[18px]" strokeWidth={1.75} />
      </span>
      <span className="flex flex-col">
        <span className="text-small text-ink-3">Location in the file</span>
        <span className="text-small font-medium text-ink-1">Removed before the check</span>
      </span>
    </div>
  )
}
