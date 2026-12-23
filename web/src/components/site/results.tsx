import { Reveal } from '@/components/site/reveal'
import { range, RESULTS, rowsOf } from '@/lib/results'
import { cn } from '@/lib/utils'

/*
  The main test, one dot for each photo: filled when the AI still found the place, a ring when it didn't, so
  nobody has to tell the two colours apart. The groups stand side by side, on one scale, and are never added up.
*/
const DOT = 'aspect-square rounded-full border-2 forced-color-adjust-none forced-colors:border-[CanvasText]'
const FOUND = 'border-found bg-found forced-colors:bg-[CanvasText]'
const LOST = 'border-change'
const ACROSS = Math.max(...RESULTS.groups.map((g) => g.photos))

export function Results() {
  return (
    <section id="results" aria-labelledby="results-title" className="mx-auto max-w-[1344px] scroll-mt-24 px-6 py-12 md:px-12 md:py-16">
      <Reveal data-stagger className="flex flex-col gap-4">
        <h2 id="results-title" className="max-w-[44rem] text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          After our fix, the AI found fewer places
        </h2>
        <p className="max-w-[44rem] text-lead text-ink-2">
          Real photos that a strong AI could place. A new copy of it looked at each one as taken, under blur boxes and
          with our fix.
        </p>
        <p aria-hidden className="flex flex-wrap gap-x-6 gap-y-2 text-body font-medium text-ink-1">
          <span className="flex items-center gap-2">
            <span className={cn(DOT, FOUND, 'w-4')} /> Still found
          </span>
          <span className="flex items-center gap-2">
            <span className={cn(DOT, LOST, 'w-4')} /> Not found any more
          </span>
        </p>
      </Reveal>
      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        {RESULTS.groups.map((g, i) => (
          <Reveal key={g.name} delay={i * 80} className="flex flex-col rounded-2xl bg-surface p-6 ring-1 ring-hairline md:p-8">
            <h3 className="text-lead font-semibold text-ink-1">
              {g.photos} {g.name}
            </h3>
            <p className="mt-0.5 text-body text-ink-2">{g.from}</p>
            <dl className="mt-5 flex flex-col">
              {rowsOf(g).map((row) => (
                <div key={row.name} className="flex flex-col gap-3 border-t border-hairline py-5">
                  <div className="flex items-baseline justify-between gap-4">
                    <dt className="text-body font-medium text-ink-1">{row.name}</dt>
                    <dd className="tabular text-lead font-semibold text-ink-1">
                      {row.placed} of {g.photos}
                      <span className="sr-only"> still found, </span>
                      <span className="ml-3 text-small font-normal text-ink-2">{range(row.placed, g.photos)}</span>
                    </dd>
                  </div>
                  <div aria-hidden className="grid gap-1.5 md:gap-2" style={{ gridTemplateColumns: `repeat(${ACROSS}, minmax(0, 1fr))` }}>
                    {Array.from({ length: g.photos }, (_, n) => (
                      <span key={n} className={cn(DOT, n < row.placed ? FOUND : LOST)} />
                    ))}
                  </div>
                </div>
              ))}
            </dl>
            <p className="mt-auto border-t border-hairline pt-5 text-body text-ink-2">
              Our own check passed {g.passed} of these fixes. The AI still found {g.passedButPlaced || 'none'} of them.
            </p>
          </Reveal>
        ))}
      </div>
      <Reveal className="mt-8 grid gap-4 lg:grid-cols-2 lg:gap-6">
        <p className="max-w-[34rem] text-lead text-ink-1">
          Our fix hid about as many places as blur boxes did, and those tell everyone that something is hidden. Neither
          hid every place, and some of our edits showed.
        </p>
        <p className="text-small text-ink-2">
          Tested on {RESULTS.on}, by rules we wrote before the first guess. The AI named three places for each picture,
          and the closest one counts. Found means the right town or closer. With this few photos, the true rate is likely
          somewhere in the range beside the count (95% interval).
        </p>
      </Reveal>
    </section>
  )
}
