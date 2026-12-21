import * as React from 'react'
import { Crop, Download, Eraser, RotateCcw, Share2, Undo2, ZoomIn, ZoomOut } from 'lucide-react'
import { toast } from 'sonner'
import type { Clue } from '@/lib/samples'
import type { Review } from '@/worker/protocol'
import type { Kind, Box } from '@/worker/regions'
import { Button } from '@/components/ui/button'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { CompareSlider } from './compare-slider'
import { Findings } from './findings'
import { PanelShell } from './flow'
import { PhotoSlot, ClueOutline } from './photo-slot'
import { MapCredits, Setting } from './check-consent'
import { VerdictChip } from './verdict-chip'
import { TouchUp } from './touch-up'
import { useGuard } from './guard'
import { SaveToAccount } from '@/components/account/save-to-account'

const names: Record<Kind, string> = {
  selection: 'Selected detail',
  house_number: 'House number',
  street_sign: 'Street sign',
  business_name: 'Sign text',
  map_or_address_text: 'Address or contact details',
  bin_hauler: 'Collection label',
  community_sign: 'Community sign',
  yard_sign: 'Yard sign',
  license_plate: 'Licence plate',
  utility_tag: 'Utility label',
  boarding_pass: 'Ticket code',
  paper_mark: 'Printed details',
  qr_code: 'Scannable code',
  landmark: 'Landmark',
  reflection: 'Reflection',
  skyline: 'Skyline',
  road_marking: 'Road paint',
  vegetation: 'Regional trees or plants',
  yard_decor: 'Yard decorations',
  tower: 'Power or radio tower',
  house: 'House style',
  instruction_text: 'Note aimed at AI checkers',
  other: 'Scene detail',
  bin: 'Bin',
  sign: 'Sign',
  meter: 'Meter',
  mailbox: 'Mailbox',
  signal: 'Traffic signal',
}
const actions = {
  filled: 'Filled in',
  swapped: 'Replaced with a stand-in',
  recoloured: 'Changed the colour',
  remaining: 'Kept · Review this area',
}

function reviewText(result: Review) {
  const count = result.changes.filter((c) => c.action === 'remaining').length
  switch (result.status) {
    case 'passed':
      return ['Passed this check', 'Other clues may still reveal the place. Look over the copy before sharing.']
    case 'failed':
      return [
        'Location clues remain',
        result.crop
          ? 'A tighter crop may help. Preview it before you decide.'
          : 'Try another photo or a different angle',
      ]
    case 'unknown':
      return ['We couldn’t finish the check', 'You still have a local copy. It hasn’t passed an online check.']
    case 'demo':
      return ['Test run complete', 'The server used example results. This copy has no live verdict.']
    case 'ineligible':
      return [
        'Local edits only',
        'We couldn’t match a fresh location to this photo. The copy has no online verdict.',
      ]
    case 'limited':
      return ['Check limit reached', 'This copy has no new verdict. Review it here or try again later.']
    case 'local':
      if (count)
        return [
          'Some clues remain',
          result.crop
            ? 'Review the remaining areas or try a tighter crop'
            : 'Check the marked areas and touch up any missed details.',
        ]
      if (result.cropped)
        return ['Review your crop', 'We repeated the zoom test on this copy. It has no online verdict.']
      if (result.submitted)
        return [
          'Review your copy',
          'We checked this version on your device. Any earlier online result no longer applies.',
        ]
      if (result.canCheck && result.changes.length)
        return ['Review your copy', 'Slide to compare. Only this device has seen the photo.']
      return [
        'Review your copy',
        result.changes.length
          ? 'Slide to compare. Zoom in to look for missed details.'
          : 'We removed hidden file data and found no text, codes or street details to edit. The place itself may still be recognisable.',
      ]
  }
}

export function FixReview({
  result,
  source,
  url,
  onCrop,
  onCheck,
  onFill,
  onUndo,
  onRestart,
  reset,
}: {
  result: Review
  source: string
  url: string
  onCrop: () => void
  onCheck: () => void
  onFill: (box: Box) => void
  onUndo: () => void
  onRestart?: () => void // set once the editor has stopped: this copy can be saved, not edited
  reset: () => void
}) {
  const [touch, setTouch] = React.useState(false)
  const [marks, setMarks] = React.useState(false)
  const [zoom, setZoom] = React.useState(false)
  const [showCrop, setCrop] = React.useState(false)
  const details = React.useRef<HTMLDivElement>(null)
  const [title, lead] = reviewText(result)
  const { width: w, height: h } = result
  const [l, t, r, b] = result.crop ?? [0, 0, 1, 1]
  const clues: Clue[] = result.changes.map(({ kind, action, box: [x, y, right, bottom] }, i) => ({
    n: i + 1,
    type: names[kind],
    group: action === 'remaining' ? 'Still visible' : 'Edited',
    fix: actions[action],
    rect: { x: x * 100, y: y * 100, w: (right - x) * 100, h: (bottom - y) * 100 },
  }))
  const photo = { original: source, fixed: url }
  const sample = { aspect: w + ' / ' + h, slot: 'Your photo', photo, clues }
  const copy = new File([result.jpeg], 'location-withheld.jpg', { type: 'image/jpeg' })
  const data = { files: [copy] }
  const canShare = Boolean(navigator.canShare?.(data))
  async function share() {
    try {
      await navigator.share(data)
    } catch (e) {
      if (!(e instanceof DOMException && e.name === 'AbortError')) toast('Couldn’t share. Save the copy instead.')
    }
  }
  const online = result.status === 'passed' || result.status === 'failed'
  const guard = useGuard()
  const pending = clues.some((c) => c.group === 'Still visible')
  const canCheck = result.canCheck && !online && !result.cropped
  if (touch) return <TouchUp url={url} aspect={w / h} apply={onFill} cancel={() => setTouch(false)} />
  return (
    <>
      <div className="flex flex-col items-center justify-center pt-4 lg:pt-0">
        <div className="w-full" style={{ maxWidth: 'calc(var(--photo-cap) * ' + w / h + ')' }}>
          {zoom ? (
            <div
              className="max-h-[var(--photo-cap)] overflow-auto overscroll-contain rounded-xl"
              tabIndex={0}
              aria-label="Zoomed edited copy"
            >
              <img
                src={url}
                alt="Zoomed edited copy"
                draggable={false}
                className="max-w-none"
                style={{ width: '220%' }}
              />
            </div>
          ) : result.cropped || marks ? (
            <PhotoSlot
              aspect={sample.aspect}
              photo={photo}
              tone="fixed"
              slot={result.cropped ? 'Cropped copy' : 'Edited copy'}
              eager
            >
              {marks &&
                clues.map(
                  (c) =>
                    c.rect && (
                      <ClueOutline
                        key={c.n}
                        rect={c.rect}
                        n={c.n}
                        tone={c.group === 'Still visible' ? 'clue' : 'change'}
                      />
                    ),
                )}
            </PhotoSlot>
          ) : (
            <>
              <CompareSlider sample={sample} originalMarks={false} showChanges={marks} initial={37} eager />
              {/* under screen security there is no divider, so no sides to name (guard.tsx) */}
              {guard.on ? null : (
                <div aria-hidden className="mt-2 flex justify-between text-small text-ink-3">
                  <span>Original</span>
                  <span>Fixed</span>
                </div>
              )}
            </>
          )}
        </div>
        <div
          className="mt-2 flex w-full items-center justify-between gap-3"
          style={{ maxWidth: 'max(296px,calc(var(--photo-cap) * ' + w / h + '))' }}
        >
          <Button
            variant="ghost"
            size="sm"
            className="-ml-2 h-11 px-2"
            aria-pressed={zoom}
            onClick={() => setZoom((v) => !v)}
          >
            {zoom ? (
              <>
                <ZoomOut />
                Zoom out
              </>
            ) : (
              <>
                <ZoomIn />
                Zoom in
              </>
            )}
          </Button>
          {!zoom && !!clues.length && <Setting title="Show edits" checked={marks} onChange={setMarks} />}
        </div>
      </div>
      <div className="flex flex-1 flex-col pt-4 lg:justify-center lg:pt-0">
        <PanelShell
          title={title}
          lead={lead}
          actions={
            <>
              {result.crop && (
                <Button size="tall" onClick={() => setCrop(true)}>
                  <Crop strokeWidth={1.5} />
                  Preview crop
                </Button>
              )}
              <div className="flex gap-2">
                <Button
                  asChild
                  className="flex-1 px-3"
                  size="tall"
                  variant={result.crop ? 'secondary' : 'primary'}
                >
                  <a href={url} download={copy.name}>
                    <Download strokeWidth={1.5} /> Save copy
                  </a>
                </Button>
                {canShare && !pending && result.status !== 'failed' && (
                  <Button variant="secondary" className="px-3" size="tall" onClick={share}>
                    <Share2 strokeWidth={1.5} /> Share copy
                  </Button>
                )}
              </div>
              {canCheck && (
                <Button size="tall" variant="secondary" onClick={onCheck}>
                  Check this copy online
                </Button>
              )}
              <Button variant="ghost" size="sm" onClick={reset}>
                Choose another photo
              </Button>
            </>
          }
        >
          {online && result.band !== 'unknown' && <VerdictChip className="self-start" state={result.band} />}
          <SaveToAccount
            className="-mb-4"
            input={() => ({
              kind: 'photo',
              aspect: `${w} / ${h}`,
              after: online && result.band !== 'unknown' ? result.band : undefined,
              file: result.jpeg,
            })}
          />
          {onRestart ? (
            <div role="alert" className="-my-2 flex flex-col items-start gap-1">
              <p className="text-body text-ink-1">
                Editing stopped on this device. You can still save this copy, or start again from your photo.
              </p>
              <Button variant="ghost" className="-ml-2 px-2" onClick={onRestart}>
                <RotateCcw strokeWidth={1.5} />
                Start again
              </Button>
            </div>
          ) : (
            <div className="-my-2 flex flex-wrap items-center justify-between">
              <Button variant="ghost" className="-ml-2 px-2" onClick={() => setTouch(true)}>
                <Eraser strokeWidth={1.5} />
                Touch up an area
              </Button>
              {result.canUndo && (
                <Button variant="ghost" className="-mr-2 px-2" onClick={onUndo}>
                  <Undo2 strokeWidth={1.5} />
                  Undo
                </Button>
              )}
            </div>
          )}
          <Accordion
            type="single"
            collapsible
            onValueChange={(value) => {
              if (value && window.matchMedia('(max-width:1023px)').matches)
                requestAnimationFrame(() => details.current?.scrollIntoView({ block: 'start' }))
            }}
          >
            <AccordionItem value="edits" className="border-t border-hairline">
              <AccordionTrigger className="min-h-14 py-4 text-body">What changed</AccordionTrigger>
              <AccordionContent>
                <div ref={details} className="mb-3 scroll-mt-32 text-small text-ink-2">
                  We removed hidden file data and checked the JPEG again at higher zoom. Your original is
                  unchanged.
                  {canCheck && ' The online check is optional.'}
                  {result.status === 'local' &&
                    !result.submitted &&
                    !result.cropped &&
                    !result.canCheck &&
                    ' This was a local check. Online checks need a live photo or a matching saved location.'}
                </div>
                {clues.length > 0 && <Findings clues={clues} mode="fixed" dense />}
              </AccordionContent>
            </AccordionItem>
          </Accordion>
          {online && result.submitted && <MapCredits />}
        </PanelShell>
      </div>
      <ResponsiveSheet
        open={showCrop}
        onOpenChange={setCrop}
        title="Try this crop?"
        description="We’ll check the cropped copy on this device. Any previous online result won’t carry over."
      >
        <div
          className="mx-auto mb-5 w-full"
          style={{ maxWidth: 'calc(36dvh * ' + (w * (r - l)) / (h * (b - t)) + ')' }}
        >
          <PhotoSlot
            aspect={w * (r - l) + ' / ' + h * (b - t)}
            photo={photo}
            slot="Suggested crop"
            tone="fixed"
            eager
            view={{ x: w * l, y: h * t, w: w * (r - l), h: h * (b - t), W: w, H: h }}
          />
        </div>
        <Button
          className="w-full"
          size="tall"
          onClick={() => {
            setCrop(false)
            onCrop()
          }}
        >
          Crop and recheck
        </Button>
        <Button className="mt-2 w-full" size="tall" variant="ghost" onClick={() => setCrop(false)}>
          Keep full frame
        </Button>
      </ResponsiveSheet>
    </>
  )
}
