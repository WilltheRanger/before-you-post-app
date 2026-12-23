import * as React from 'react'
import { Reveal } from '@/components/site/reveal'
import { range, RESULTS, rowsOf } from '@/lib/results'
import { cn } from '@/lib/utils'

/*
  The main test on a navy band, one dot for each photo: lit when the AI still found the place, a ring when it
  didn't, so nobody has to tell the two colours apart. The lit ones stand at the foot, so each version is a bar
  that anyone can compare: all lit as taken, fewer after an edit. The groups stand side by side, with dots of one
  size, and are never added up.
*/
const DOT = 'relative aspect-square rounded-full border-2 forced-color-adjust-none forced-colors:border-[CanvasText]'
const FOUND = 'border-found bg-found forced-colors:bg-[CanvasText]'
const LOST = 'border-change'
// it comes in lit like the photo as taken, and goes out
const GOES_OUT =
  'before:absolute before:-inset-0.5 before:rounded-full before:bg-found before:opacity-0 before:transition-opacity before:duration-500 before:[transition-delay:var(--wait)] in-data-[reveal=hidden]:before:opacity-100 print:before:hidden'

/* Three dots across on a wide screen; three lines on a phone, where the largest group sets the size of a dot. */
const inLines = (photos: number) => Math.ceil(photos / 3)
const MOST = Math.max(...RESULTS.groups.map((g) => inLines(g.photos)))

function Dots({ photos, placed }: { photos: number; placed: number }) {
  return (
    <span
      aria-hidden
      // drawn from the top and turned over, so the first ones stand at the foot
      className="grid -scale-y-100 grid-cols-[repeat(var(--n),calc((100%-(var(--most)-1)*5px)/var(--most)))] gap-[5px] md:max-w-[158px] md:grid-cols-3 md:gap-2 lg:gap-[11px]"
      style={{ '--n': inLines(photos), '--most': MOST } as React.CSSProperties}
    >
      {Array.from({ length: photos }, (_, i) => (
        <span
          key={i}
          className={cn(DOT, i < placed ? FOUND : [LOST, GOES_OUT])}
          style={{ '--wait': `${600 + (photos - i) * 60}ms` } as React.CSSProperties}
        />
      ))}
    </span>
  )
}

export function Results() {
  return (
    <section id="results" aria-labelledby="results-title" data-nav-dark className="bg-night">
      <div className="scheme-night mx-auto max-w-[1344px] px-6 py-14 md:px-12 md:py-24">
        <Reveal data-stagger className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
          <div className="flex flex-col gap-4">
            <h2 id="results-title" className="max-w-[44rem] text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
              After our fix, the AI found fewer places
            </h2>
            <p className="max-w-[44rem] text-pretty text-lead text-ink-2">
              Real photos that a strong AI could place. A new copy of it looked at each one as taken, under blur boxes and
              with our fix.
            </p>
          </div>
          <p aria-hidden className="flex shrink-0 flex-wrap gap-x-6 gap-y-2 text-body font-medium text-ink-1">
            <span className="flex items-center gap-2">
              <span className={cn(DOT, FOUND, 'w-4')} /> Still found
            </span>
            <span className="flex items-center gap-2">
              <span className={cn(DOT, LOST, 'w-4')} /> Not found any more
            </span>
          </p>
        </Reveal>
        <div className="mt-8 grid border-y border-hairline md:mt-12 md:grid-cols-2">
          {RESULTS.groups.map((g, i) => (
            <Reveal
              key={g.name}
              delay={i * 80}
              className={cn('flex flex-col py-7 md:py-10 print:break-inside-avoid', i ? 'border-t border-hairline md:border-l md:border-t-0 md:pl-8 lg:pl-12' : 'md:pr-8 lg:pr-12')}
            >
              <h3 className="text-lead font-semibold text-ink-1">
                {g.photos} {g.name}
              </h3>
              {/* on a phone the line may run a little past the column, which keeps it one line */}
              <p className="mt-0.5 text-balance text-body text-ink-2 max-md:-mr-3">{g.from}</p>
              {/* both groups stand on one line, however many lines of dots each has */}
              <dl className="mt-5 grid flex-1 grid-cols-3 items-end gap-x-[18px] md:mt-8 md:gap-x-6 lg:gap-x-10">
                {rowsOf(g).map((row) => (
                  <div key={row.name}>
                    <dt className="text-body font-medium text-ink-1">
                      <Dots photos={g.photos} placed={row.placed} />
                      <span className="mt-3 block whitespace-nowrap md:mt-5">{row.name}</span>
                    </dt>
                    <dd className="whitespace-nowrap text-body text-ink-2">
                      <span className="mr-1.5 text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 lg:text-section lg:leading-[46px]">
                        {row.placed}
                      </span>
                      of {g.photos}
                      <span className="sr-only"> still found, </span>
                      <span className="tabular block">{range(row.placed, g.photos)}</span>
                    </dd>
                  </div>
                ))}
              </dl>
              {/* a line for each sentence where they don't fit on one */}
              <p className="mt-5 text-lead text-ink-1 md:mt-6">
                <span className="inline-block">Our own check passed {g.passed} of these fixes.</span>{' '}
                <span className="inline-block">The AI still found {g.passedButPlaced || 'none'} of them.</span>
              </p>
            </Reveal>
          ))}
        </div>
        <Reveal className="grid gap-4 pt-7 md:pt-10 lg:grid-cols-2 lg:gap-24">
          <p className="max-w-[34rem] text-lead text-ink-1">
            Our fix hid about as many places as blur boxes did, and those tell everyone that something is hidden. Neither
            hid every place. Of 13 fixed photos that we looked at, 5 had a mistake that anybody would see.
          </p>
          <p className="text-small text-ink-2 md:text-body">
            Tested on {RESULTS.on}, by rules we wrote before the first guess. The AI named three places for each picture,
            and the closest one counts. Found means the right town or closer. We fixed as many of the photos it had found as
            we could pay for, in an order drawn by lot. With this few, the true rate is likely somewhere in the range under
            the count (95% interval).
          </p>
        </Reveal>
      </div>
    </section>
  )
}
