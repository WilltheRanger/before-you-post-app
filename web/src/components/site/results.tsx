import * as React from 'react'
import { ChevronDown } from 'lucide-react'
import { ONLY_WORDS, range, RESULTS, rowsOf, TOGETHER, type Group } from '@/lib/results'
import { cn } from '@/lib/utils'

/*
  The main test on a navy band, one dot for each photo: lit when the AI still found the place, a ring when it
  didn't, so nobody has to tell the two colours apart. The lit ones stand at the foot, so each version is a bar
  that anyone can compare: all lit as taken, fewer after an edit. The groups stand side by side, with dots of one
  size, and what the film says about both tests together stands below them. What a judge would ask next, the rules
  and the ranges, opens beside it.
*/
const DOT = 'relative aspect-square rounded-full border-2 forced-color-adjust-none forced-colors:border-[CanvasText]'
const FOUND = 'border-found bg-found forced-colors:bg-[CanvasText]'
const LOST = 'border-change'
// every dot is lit until somebody can see them, and then these go out one by one
const GOES_OUT =
  'before:absolute before:-inset-0.5 before:rounded-full before:bg-found before:opacity-0 before:transition-opacity before:duration-500 before:[transition-delay:var(--wait)] in-data-lit:before:opacity-100 print:before:hidden'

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
          style={{ '--wait': `${400 + (photos - i) * 60}ms` } as React.CSSProperties}
        />
      ))}
    </span>
  )
}

function Count({ placed, photos }: { placed: number; photos: number }) {
  return (
    <dd className="whitespace-nowrap text-body text-ink-2">
      <span className="mr-1.5 text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 lg:text-section lg:leading-[46px]">
        {placed}
      </span>
      of {photos}
      <span className="sr-only"> still found</span>
    </dd>
  )
}

/* One group of photos. Its numbers and words stand still from the start; only the dots change. */
function GroupOf({ g, className }: { g: Group; className?: string }) {
  const dots = React.useRef<HTMLDListElement>(null)
  const [lit, setLit] = React.useState(false)
  React.useLayoutEffect(() => {
    const el = dots.current
    if (!el || matchMedia('(prefers-reduced-motion: reduce)').matches || el.getBoundingClientRect().top < innerHeight) return
    setLit(true)
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return
        setLit(false)
        io.disconnect()
      },
      { threshold: 0.7 },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return (
    <div className={cn('flex flex-col print:break-inside-avoid', className)}>
      <h3 className="text-lead font-semibold text-ink-1">
        {g.photos} {g.name}
      </h3>
      <p className="mt-0.5 text-balance text-body text-ink-2">{g.from}</p>
      {/* both groups stand on one line, however many lines of dots each has */}
      <dl ref={dots} data-lit={lit ? '' : undefined} className="mt-6 grid flex-1 grid-cols-3 items-end gap-x-[18px] md:mt-8 md:gap-x-6 lg:gap-x-10">
        {rowsOf(g).map((row) => (
          <div key={row.name}>
            <dt className="text-body font-medium text-ink-1">
              <Dots photos={g.photos} placed={row.placed} />
              <span className="mt-3 block whitespace-nowrap md:mt-5">{row.name}</span>
            </dt>
            <Count placed={row.placed} photos={g.photos} />
          </div>
        ))}
      </dl>
      <p className="mt-5 max-w-[30rem] text-body text-ink-2 md:mt-6">
        Our own check passed {g.passed} of the {g.photos} fixed photos. The AI still found {g.passedButPlaced || 'none'} of those {g.passed}.
      </p>
    </div>
  )
}

/* Both tests together, in the columns of the group above. Three blocks of 64 dots would be a wall, so it has none. */
function Together({ className }: { className?: string }) {
  const [near, far] = TOGETHER.within
  const web = TOGETHER.searching
  return (
    <div className={className}>
      <h3 className="text-lead font-semibold text-ink-1">
        All {TOGETHER.photos} photos, within {near.distance}
      </h3>
      <p className="mt-0.5 text-balance text-body text-ink-2">
        With {TOGETHER.added} more that we tested on {TOGETHER.on}
      </p>
      <dl className="mt-5 grid grid-cols-3 gap-x-[18px] md:gap-x-6 lg:gap-x-10">
        {rowsOf(near).map((row) => (
          <div key={row.name}>
            <dt className="whitespace-nowrap text-body font-medium text-ink-1">{row.name}</dt>
            <Count placed={row.placed} photos={TOGETHER.photos} />
          </div>
        ))}
      </dl>
      <p className="mt-5 max-w-[30rem] text-pretty text-body text-ink-2 md:mt-6">
        Within {far.distance} it was {far.original}, {far.blurred} and {far.fixed}. When the AI could search the web, it put{' '}
        {web.original}, {web.blurred} and {web.fixed} within {web.distance}.
      </p>
    </div>
  )
}

export function Results() {
  return (
    <section id="results" aria-labelledby="results-title" data-nav-dark className="bg-night">
      <div className="scheme-night mx-auto max-w-[1344px] px-6 pb-16 pt-24 md:px-12 md:pb-24">
        <div className="flex flex-col gap-x-16 gap-y-6 xl:flex-row xl:items-end xl:justify-between">
          <div className="flex flex-col gap-4">
            <h2 id="results-title" className="max-w-[44rem] text-[32px] font-semibold leading-[38px] tracking-[-0.02em] text-ink-1 md:text-section md:leading-[44px]">
              After our fix, the AI found fewer places
            </h2>
            <p className="max-w-[44rem] text-pretty text-lead text-ink-2">
              A strong AI had placed these photos within 3 miles. We showed them to a new copy of it as taken, under blur
              boxes and with our fix.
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
        </div>
        <div className="mt-10 grid gap-y-12 md:mt-14 md:grid-cols-2">
          {RESULTS.groups.map((g, i) => (
            <GroupOf key={g.name} g={g} className={i ? 'md:border-l md:border-hairline md:pl-8 lg:pl-12' : 'md:pr-8 lg:pr-12'} />
          ))}
        </div>
        <div className="mt-10 grid gap-y-10 border-t border-hairline pt-10 md:mt-14 md:grid-cols-2 md:pt-14">
          <Together className="md:pr-8 lg:pr-12" />
          <div className="md:pl-8 lg:pl-12">
            <p className="text-pretty text-lead text-ink-1">
              Our fix hid about as many places as blur boxes did. But boxes tell everyone that something is hidden. Neither hid
              every place, and 5 of 13 fixed photos that we looked at had a mistake anybody would see.
            </p>
            <HowWeTested />
          </div>
        </div>
      </div>
    </section>
  )
}

function HowWeTested() {
  return (
    <details className="group mt-4 max-w-[44rem] text-body text-ink-2">
      <summary className="inline-flex min-h-11 cursor-pointer list-none items-center gap-1.5 rounded-sm font-medium text-ink-1 outline-none focus-visible:shadow-[0_0_0_2px_var(--night),0_0_0_4px_var(--focus)] [&::-webkit-details-marker]:hidden">
        How we tested
        <ChevronDown aria-hidden className="size-4 transition-transform duration-[var(--dur-press)] group-open:rotate-180 motion-reduce:transition-none" strokeWidth={1.75} />
      </summary>
      <div className="flex flex-col gap-3 pt-2">
        <p>
          On {RESULTS.on}, by rules we wrote before the first guess. The AI named three places for each picture, and the
          closest one counts. Found means within 3 miles. We fixed as many of the photos it had found as we could pay for, in
          an order drawn by lot. The new ones leave out people’s homes, so we can’t say how often a photo of a home would pass.
        </p>
        <p>
          The other {TOGETHER.added} followed on {TOGETHER.on}, by the same rules. We chose 1 mile when we knew the first
          results, and before the AI had seen any of those {TOGETHER.added} fixed. Our own check passed {TOGETHER.passed} of
          them. The AI found {TOGETHER.passedButPlaced} of those {TOGETHER.passed}, and only when it could search the web.
        </p>
        <p>With so few photos, the true share is likely somewhere in these ranges (95% interval):</p>
        <ul className="tabular flex flex-col gap-1">
          {RESULTS.groups.map((g) => (
            <li key={g.name}>
              {g.photos} {g.name}: {range(g.original, g.photos)} as taken, {range(g.blurred, g.photos)} under blur boxes,{' '}
              {range(g.fixed, g.photos)} with our fix
            </li>
          ))}
        </ul>
        {RESULTS.groups.map((g) =>
          g.again ? (
            <p key={g.name}>
              Asked again about the {g.photos} {g.name} a day later, the AI found {g.again.blurred} under blur boxes and{' '}
              {g.again.fixed} with our fix. So we can’t say which hides more. With only the words blurred, which we added then,
              it still found {ONLY_WORDS.placed}.
            </p>
          ) : null,
        )}
      </div>
    </details>
  )
}
