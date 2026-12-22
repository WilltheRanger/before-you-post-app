import * as React from 'react'
import { receipt, type Sent } from '@/lib/outcome'
import { PageHeadingContext } from './layout-context'

/*
  Under the answer for the person's own photo: what left this device, what stayed and what our server
  keeps. The consent step says what will happen, and this says what did. The words are in outcome.ts.
*/
export function Receipt({ sent }: { sent: Sent }) {
  // one level under the step's title, like the clue groups
  const Heading = React.useContext(PageHeadingContext) ? 'h2' : 'h3'
  return (
    <section>
      <Heading className="mb-2 text-small text-ink-3">What left this device</Heading>
      <dl className="flex flex-col gap-2 text-small">
        {receipt(sent).map(([name, lines]) => (
          <div key={name} className="grid grid-cols-[88px_minmax(0,1fr)] gap-x-4">
            <dt className="text-ink-1">{name}</dt>
            {lines.map((line) => (
              <dd key={line} className="col-start-2 text-ink-2">
                {line}
              </dd>
            ))}
          </div>
        ))}
      </dl>
    </section>
  )
}
