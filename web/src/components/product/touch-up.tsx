import * as React from 'react'
import { Button } from '@/components/ui/button'
import { canFill, nudge, selection } from '@/lib/selection'
import type { Box, Point } from '@/worker/regions'
import { PanelShell } from './flow'

export function TouchUp({
  url,
  aspect,
  apply,
  cancel,
}: {
  url: string
  aspect: number
  apply: (box: Box) => void
  cancel: () => void
}) {
  const [box, setBox] = React.useState<Box>()
  const drag = React.useRef<{ start: Point; id: number } | null>(null)
  const image = React.useRef<HTMLButtonElement>(null)
  const help = React.useId()

  React.useEffect(() => {
    window.scrollTo({ top: 0 })
    image.current?.focus({ preventScroll: true })
  }, [])

  function point(event: React.PointerEvent<HTMLButtonElement>): Point {
    const rect = event.currentTarget.getBoundingClientRect()
    return [(event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height]
  }
  function key(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (event.key === 'Escape') {
      cancel()
      return
    }
    if (!event.key.startsWith('Arrow')) return
    event.preventDefault()
    setBox(nudge(box ?? selection([0.5, 0.5], [0.5, 0.5]), event.key, event.shiftKey))
  }

  return (
    <>
      <div className="flex items-center justify-center pt-4 lg:pt-0">
        <button
          ref={image}
          type="button"
          aria-label="Select a detail in the edited photo"
          aria-describedby={help}
          className="relative w-full cursor-crosshair touch-none overflow-hidden rounded-xl select-none"
          style={{ aspectRatio: aspect, maxWidth: 'calc(var(--photo-cap) * ' + aspect + ')' }}
          onKeyDown={key}
          onClick={(e) => {
            if (e.detail === 0) setBox(selection([0.5, 0.5], [0.5, 0.5]))
          }}
          onPointerDown={(event) => {
            if (!event.isPrimary || event.button !== 0) return
            event.currentTarget.setPointerCapture(event.pointerId)
            const start = point(event)
            drag.current = { start, id: event.pointerId }
            setBox(selection(start, start))
          }}
          onPointerMove={(event) => {
            if (drag.current?.id === event.pointerId) setBox(selection(drag.current.start, point(event)))
          }}
          onPointerUp={(event) => {
            if (drag.current?.id !== event.pointerId) return
            setBox(selection(drag.current.start, point(event)))
            drag.current = null
          }}
          onPointerCancel={() => {
            drag.current = null
            setBox(undefined)
          }}
        >
          <img src={url} alt="" draggable={false} className="pointer-events-none size-full" />
          {box && (
            <span
              className="pointer-events-none absolute rounded-[3px] border-2 border-brand ring-2 ring-white"
              style={{
                left: box[0] * 100 + '%',
                top: box[1] * 100 + '%',
                width: (box[2] - box[0]) * 100 + '%',
                height: (box[3] - box[1]) * 100 + '%',
              }}
            />
          )}
        </button>
      </div>
      <div className="flex flex-1 flex-col pt-6 lg:justify-center lg:pt-0">
        <PanelShell
          title="Fill a missed detail"
          lead="Tap the detail or drag a box around it. We’ll fill that area and check the new copy on this device."
          actions={
            <>
              <Button
                size="tall"
                disabled={!canFill(box)}
                onClick={() => {
                  if (canFill(box)) apply(box)
                }}
              >
                Fill and recheck
              </Button>
              <Button variant="ghost" size="tall" onClick={cancel}>
                Cancel
              </Button>
            </>
          }
        >
          <p id={help} className="text-small text-ink-2">
            With a keyboard, use the arrow keys to move the box. Hold Shift to resize it.
          </p>
          <p role="status" className="text-body text-ink-1">
            {box && !canFill(box)
              ? 'Select one small area with the whole detail inside.'
              : box
                ? 'You can undo this edit.'
                : ''}
          </p>
        </PanelShell>
      </div>
    </>
  )
}
