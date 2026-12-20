import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { HeroPhone } from './hero-phones'

export type Direction = 'A' | 'B' | 'C'

/*
  Hero: an asymmetric split on a flat color block (signal.org), product view on the right,
  overflowing the block's bottom edge. One primary action plus one quiet text link.
  The three directions share the copy and content priority and differ in color, device pose and mood.
*/
export function Hero({ direction = 'B' }: { direction?: Direction }) {
  const dark = direction === 'C'
  return (
    <section
      aria-labelledby="hero-title"
      className={cn(
        'relative',
        direction === 'A' && 'bg-[#a9c1f5]',
        direction === 'B' && 'bg-sky',
        direction === 'C' && 'bg-[#172033]',
      )}
    >
      <div className="mx-auto grid max-w-[1344px] items-center gap-12 px-6 pb-0 pt-12 md:px-12 lg:min-h-[640px] lg:grid-cols-[minmax(0,560px)_1fr] lg:gap-8 lg:py-0">
        <div className="flex flex-col gap-6 animate-[fade-rise_var(--dur-enter)_var(--ease)_both] lg:py-24">
          <h1
            id="hero-title"
            className={cn(
              'text-[40px] font-semibold leading-[44px] tracking-[-0.02em] md:text-display md:leading-[64px] md:tracking-[-0.03em]',
              dark ? 'text-[#eef0f5]' : 'text-ink-1',
            )}
          >
            Post the photo, not your address
          </h1>
          <p className={cn('max-w-[30rem] text-lead', dark ? 'text-[#c3c9d6]' : 'text-ink-2')}>
            Before You Post checks your photo the way a stalker’s AI would, quietly fixes what gives your place away, then
            checks again.
          </p>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3 pt-2">
            <Button
              asChild
              size="lg"
              variant={dark ? 'primary' : 'onBlock'}
              className={cn(
                direction === 'A' && 'text-[#2c5bd8] hover:text-[#1f46b0]',
                dark && 'bg-[#e7a33e] text-[#172033] hover:bg-[#f0b65a]',
              )}
            >
              <Link href="/check">Check a photo</Link>
            </Button>
            <Link
              href="/check?sample=porch"
              className={cn(
                'rounded-sm text-body underline underline-offset-4 transition-colors duration-[var(--dur-press)]',
                dark
                  ? 'text-[#c3c9d6] decoration-[#c3c9d6]/40 hover:text-white'
                  : 'text-ink-1 decoration-[rgb(26_27_23/0.3)] hover:decoration-ink-1',
              )}
            >
              or try a sample photo
            </Link>
          </div>
        </div>
        <HeroVisual direction={direction} />
      </div>
    </section>
  )
}

function HeroVisual({ direction }: { direction: Direction }) {
  // The phones hang past the bottom edge of the block, like signal.org. The pair needs about
  // 640px beside the headline, so the column is a size container: narrower columns (small
  // laptops, the directions board) get one device instead of two that collide. On phones one
  // device rises from the bottom edge, cropped by it, so nothing runs into the next section.
  return (
    <div className="@container relative -mx-6 h-[440px] overflow-hidden sm:mx-0 sm:h-[480px] lg:h-[640px] lg:overflow-visible">
      <div className="absolute left-1/2 top-0 -translate-x-1/2 lg:top-[96px] lg:@min-[40rem]:hidden">
        <HeroPhone kind="after" scale={0.72} className={cn(direction === 'A' && 'lg:rotate-[6deg]')} />
      </div>
      <div className="absolute inset-0 hidden lg:@min-[40rem]:block">
        <HeroPhone
          kind="before"
          scale={0.72}
          className={cn(
            'absolute origin-bottom',
            direction === 'A' && 'left-[6%] top-[96px] -rotate-[14deg]',
            direction !== 'A' && 'left-0 top-[72px]',
          )}
        />
        <HeroPhone
          kind="after"
          scale={0.72}
          className={cn(
            'absolute origin-bottom',
            direction === 'A' && 'left-[40%] top-[64px] rotate-[10deg]',
            direction !== 'A' && 'left-[50%] top-[136px]',
          )}
        />
      </div>
    </div>
  )
}
