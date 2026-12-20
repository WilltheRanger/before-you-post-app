import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { HeroPhone } from './hero-phones'

/*
  Hero: an asymmetric split on a flat colour block (signal.org), the product on the right,
  hanging past the block's bottom edge. One primary action plus one quiet text link.
*/
export function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative bg-hero">
      <div className="mx-auto grid max-w-[1344px] items-center gap-12 px-6 pb-0 pt-12 md:px-12 lg:min-h-[640px] lg:grid-cols-[minmax(0,560px)_1fr] lg:gap-8 lg:py-0">
        <div className="flex flex-col gap-6 lg:py-24">
          <h1
            id="hero-title"
            className="text-[40px] font-semibold leading-[44px] tracking-[-0.02em] text-ink-1 md:text-display md:leading-[64px] md:tracking-[-0.03em]"
          >
            Post the photo, not your address
          </h1>
          <p className="max-w-[30rem] text-lead text-ink-2">
            Before You Post checks your photo the way a stalker’s AI would, quietly fixes what gives your place away, then
            checks again
          </p>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3 pt-2">
            <Button asChild size="lg">
              <Link href="/check">Check a photo</Link>
            </Button>
            <Link
              href="/check?sample=porch"
              className="rounded-sm text-body text-ink-1 underline decoration-[var(--hairline-strong)] underline-offset-4 transition-colors duration-[var(--dur-press)] hover:decoration-ink-1"
            >
              or try a sample photo
            </Link>
          </div>
        </div>
        <HeroVisual />
      </div>
    </section>
  )
}

/*
  The phones hang past the block's bottom edge, like signal.org. The pair needs a 640px column, so
  the column is a size container: from tablet width up the pair shows when it fits and one phone when
  it doesn't. On phones one device rises from the block and is cut on a row line, never through a row.
*/
function HeroVisual() {
  return (
    <div className="@container relative -mx-6 h-[437px] overflow-hidden sm:mx-0 md:h-[560px] md:overflow-visible lg:h-[640px]">
      <div className="absolute left-6 top-0 sm:left-0 md:@min-[40rem]:hidden lg:left-1/2 lg:top-[96px] lg:-translate-x-1/2">
        <HeroPhone kind="after" scale={0.72} />
      </div>
      <div className="absolute inset-0 hidden md:@min-[40rem]:block">
        <HeroPhone kind="before" scale={0.72} className="absolute left-0 top-0 lg:top-[72px]" />
        <HeroPhone kind="after" scale={0.72} className="absolute left-[322px] top-16 lg:left-1/2 lg:top-[136px]" />
      </div>
    </div>
  )
}
