import { Button } from '@/components/ui/button'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { receipt, type Sent } from '@/lib/outcome'

/*
  Under the answer for the person's own photo: what left this device, what stayed and what our server keeps.
  The consent step says what will happen, and this says what did. It is one quiet line that opens a sheet, for
  whoever wants to know (the owner, Dec 22: "more hidden"). Why there is no score and whose map the photo was
  checked on are in there too. The words are in outcome.ts.
*/
export function Receipt({ sent, unscored, open, onOpenChange }: { sent: Sent; unscored?: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const rows = [...receipt(sent), ...(unscored ? [['Not scored', [unscored]] as const] : [])]
  return (
    <>
      {/* drawn anew under an open sheet, it is still where the focus goes back to */}
      <Small autoFocus={open} onClick={() => onOpenChange(true)}>
        What left this device
      </Small>
      <ResponsiveSheet open={open} onOpenChange={onOpenChange} title="What left this device" width={480}>
        <dl className="flex flex-col gap-3 text-body">
          {rows.map(([name, lines]) => (
            <div key={name} className="grid grid-cols-[100px_minmax(0,1fr)] gap-x-4 gap-y-1.5">
              <dt className="text-ink-1">{name}</dt>
              {lines.map((line) => (
                <dd key={line} className="col-start-2 text-ink-2">
                  {line}
                </dd>
              ))}
            </div>
          ))}
        </dl>
        {/* a photo that came without a location is never looked up on a map */}
        {sent.located ? <MapCredits /> : null}
      </ResponsiveSheet>
    </>
  )
}

/* A button in the small print under an answer. */
export const Small = (props: { onClick: () => void; autoFocus?: boolean; children: React.ReactNode }) => (
  <Button variant="ghost" size="sm" className="text-small font-normal text-ink-3 max-lg:h-11" {...props} />
)

function MapCredits() {
  return (
    <p className="mt-6 text-small text-ink-3">
      Map data from{' '}
      <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="underline">
        © OpenStreetMap contributors
      </a>{' '}
      and{' '}
      <a href="https://overturemaps.org/attribution/" target="_blank" rel="noreferrer" className="underline">
        Overture Maps
      </a>
    </p>
  )
}
