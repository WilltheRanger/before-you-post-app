import { Reveal } from '@/components/site/reveal'
import { range, RESULTS, rowsOf } from '@/lib/results'
import { cn } from '@/lib/utils'

/*
  The main test, one dot for each photo: filled when the AI still placed it, an empty ring when it missed.
  The groups stand side by side and are never added up. Nothing is here until the counts are (lib/results.ts).
*/
export function Results() {
  if (!RESULTS) return null
  return (
    <section aria-labelledby="results-title" className="mx-auto max-w-[1344px] px-6 py-12 md:px-12 md:py-16">
      <Reveal data-stagger className="flex flex-col gap-4">
        <h2 id="results-title" className="text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
          How often an AI still finds the place
        </h2>
        <p className="max-w-[44rem] text-lead text-ink-2">
          Real photos that a strong AI could place. It got one new guess at each: as it was, blurred and fixed by us.
        </p>
      </Reveal>
      <div className={cn('mt-10 grid gap-6', RESULTS.groups.length > 1 && 'lg:grid-cols-2')}>
        {RESULTS.groups.map((g, i) => (
          <Reveal key={g.name} delay={i * 80} className={cn('rounded-2xl p-6 ring-1 ring-hairline md:p-8', i % 2 ? 'bg-panel-blue' : 'bg-surface')}>
            <h3 className="text-lead font-medium text-ink-1">{g.name}</h3>
            <dl className="mt-6 flex flex-col gap-6">
              {rowsOf(g).map((row) => (
                <div key={row.name} className="flex flex-col gap-2.5">
                  <div className="flex items-baseline justify-between gap-4 text-body">
                    <dt className="font-medium text-ink-1">{row.name}</dt>
                    <dd className="tabular text-ink-2">
                      {row.placed} of {g.photos}
                      <span className="ml-3 inline-block min-w-[5rem] text-right text-small text-ink-3">{range(row.placed, g.photos)}</span>
                    </dd>
                  </div>
                  {/* 20 to a line, the most that one group has */}
                  <div aria-hidden className="grid grid-cols-20 gap-1.5">
                    {Array.from({ length: g.photos }, (_, n) => (
                      <span
                        key={n}
                        className={cn(
                          'aspect-square w-full max-w-5 rounded-full',
                          n < row.placed ? 'bg-ink-1' : 'shadow-[inset_0_0_0_1.5px_var(--hairline-strong)]',
                        )}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </dl>
            <p className="mt-6 border-t border-hairline pt-4 text-small text-ink-2">
              Our check passed {g.passed} of the {g.photos}. The AI still placed {g.passedButPlaced} of those.
            </p>
          </Reveal>
        ))}
      </div>
      <p className="mt-4 text-small text-ink-2">
        Tested on {RESULTS.on}, by rules we wrote before the first guess. A filled dot is a photo that the AI put in the
        right town or closer. With this few photos, the true rate is likely somewhere in the range beside the count (95%
        interval).
      </p>
    </section>
  )
}
