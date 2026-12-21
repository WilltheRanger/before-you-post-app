import * as React from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion'
import type { Action, Message, RequestMessage, Review } from '@/worker/protocol'
import { challenge, locationReading } from '@/lib/phone-access'
import { liveChecks } from '@/lib/api'
import { PrivacyLevel, type Level } from './privacy-level'
import { PanelShell } from './flow'
import { FixReview } from './fix-review'
import { Agreement, CheckConsent, Setting } from './check-consent'
import { ScanSweep } from './scan-sweep'
import { StepList } from './step-list'
import { HoldToSee, useGuard } from './guard'
import { cn } from '@/lib/utils'

const steps = [
  'Read text and codes',
  'Look for local details',
  'Fill in clues',
  'Zoom in and check the JPEG',
  'Check for location clues',
  'Refine remaining details',
  'Verify the final copy',
]

function usePhoto(blob?: Blob) {
  const [entry, setEntry] = React.useState<{ blob: Blob; url: string }>()
  React.useLayoutEffect(() => {
    if (!blob) return
    const url = URL.createObjectURL(blob)
    setEntry({ blob, url })
    return () => URL.revokeObjectURL(url)
  }, [blob])
  return entry && entry.blob === blob ? entry.url : ''
}

export function PhotoFixer({
  file,
  camera,
  initialLevel,
  reset,
  checkedBefore,
  onlineOptions,
}: {
  file: File
  camera: boolean
  initialLevel: Level
  reset: () => void
  checkedBefore: boolean
  onlineOptions?: (level: Level) => void
}) {
  const [adult, setAdult] = React.useState(false)
  const [level, setLevel] = React.useState<Level>(initialLevel)
  const [notice, setNotice] = React.useState(true)
  const [standIns, setStandIns] = React.useState(true)
  const [town, setTown] = React.useState(true)
  const [stage, setStage] = React.useState(0)
  const [error, setError] = React.useState('')
  const [result, setResult] = React.useState<Review>()
  const [checkOpen, setCheckOpen] = React.useState(false)
  const [previewError, setPreviewError] = React.useState(false)
  const original = usePhoto(file)
  const url = usePhoto(result?.jpeg)
  const worker = React.useRef<Worker | null>(null)
  const session = React.useRef<AbortController | null>(null)
  const bot = React.useRef<HTMLDivElement>(null)
  const screen = React.useRef<HTMLElement>(null)
  const settings = React.useRef<HTMLDivElement>(null)

  function stop() {
    worker.current?.terminate()
    worker.current = null
    session.current?.abort()
    session.current = null
  }
  React.useEffect(() => stop, [])
  // The worker holds the original, so without it nothing more can be edited. A copy it already
  // made stays on screen to save (FixReview takes the editing buttons away).
  function fail(reason?: string) {
    stop()
    setStage(0)
    setError(
      reason === 'scene'
        ? 'The edit changed too much of the scene. Try another photo or turn off colour changes.'
        : reason === 'size'
          ? 'This photo is too big, too small or too narrow to edit here. Try one up to 40 MB and 50 megapixels.'
          : 'This browser couldn’t finish the edit. Check your connection for the first model download or try a JPEG.',
    )
  }
  function send(request: RequestMessage) {
    worker.current?.postMessage(request)
  }
  function start() {
    if (!adult) return
    stop()
    setError('')
    setStage(1)
    window.scrollTo({ top: 0 })
    const controller = new AbortController()
    session.current = controller
    try {
      const task = new Worker(new URL('../../worker/fixer.ts', import.meta.url), { type: 'module' })
      worker.current = task
      task.onmessage = async ({ data }: MessageEvent<Message>) => {
        if (task !== worker.current) return
        switch (data.type) {
          case 'progress':
            setStage(data.stage)
            return
          case 'access': {
            let value = null
            try {
              value = await (data.request === 'position'
                ? locationReading()
                : challenge(bot.current, controller.signal))
            } catch {
              /* A denied or unsupported request stays unscored. */
            }
            if (!controller.signal.aborted) send({ type: 'access', value })
            return
          }
          case 'result':
            setResult({
              ...data,
              submitted: checkedBefore || data.submitted,
              canCheck: liveChecks && !checkedBefore && data.canCheck,
            })
            setStage(0)
            window.scrollTo({ top: 0 })
            screen.current?.focus({ preventScroll: true })
            return
          case 'unchanged':
            setStage(0)
            toast('We couldn’t make that edit cleanly. Your previous copy is unchanged.')
            return
          case 'error':
            fail(data.reason)
        }
      }
      task.onerror = task.onmessageerror = () => {
        if (task === worker.current) fail()
      }
      send({
        type: 'start',
        file,
        camera,
        adult,
        base: new URL('.', document.baseURI).href,
        options: { notice, standIns, town, neural: true, zoomFirst: level !== 'normal', erase: level === 'max' },
      })
    } catch {
      fail()
    }
  }
  function next(message: Action) {
    setCheckOpen(false)
    window.scrollTo({ top: 0 })
    if (!worker.current) return fail()
    setStage(message.type === 'crop' ? 1 : message.type === 'check' ? 5 : 3)
    send(message)
  }
  const running = stage > 0
  const online = stage >= 5
  const visible = result && url && !running
  // screen security: before there is a fixed copy, the original is laid out but not drawn until held
  const guard = useGuard()
  const originalHidden = !url && guard.on && !guard.shown
  return (
    <main
      ref={screen}
      tabIndex={-1}
      className="mx-auto flex w-full max-w-[1344px] flex-1 flex-col px-4 outline-none [--photo-cap:36dvh] md:px-12 lg:grid lg:grid-cols-[minmax(0,1fr)_420px] lg:gap-16 lg:py-8 lg:[--photo-cap:calc(100dvh-220px)]"
    >
      {visible ? (
        <FixReview
          result={error ? { ...result, crop: null, canCheck: false, canUndo: false } : result}
          onRestart={error ? start : undefined}
          source={original}
          url={url}
          onCrop={() => next({ type: 'crop' })}
          onCheck={() => setCheckOpen(true)}
          onFill={(box) => next({ type: 'touchUp', box })}
          onUndo={() => next({ type: 'undo' })}
          reset={reset}
        />
      ) : (
        <>
          <div className="flex items-center justify-center pt-4 lg:pt-0">
            <div className={cn('relative overflow-hidden rounded-xl', !url && guard.on && 'bg-slot')}>
              {original && !previewError && (
                <img
                  className={cn(
                    'max-h-[var(--photo-cap)] max-w-full',
                    originalHidden && 'invisible',
                    !url && guard.on && 'select-none [-webkit-touch-callout:none]',
                  )}
                  alt={result ? 'Edited copy' : 'Your photo'}
                  draggable={false}
                  src={url || original}
                  onError={() => setPreviewError(true)}
                  onContextMenu={!url && guard.on ? (e) => e.preventDefault() : undefined}
                />
              )}
              {/* an empty frame carries no marks (photo-slot.tsx), the sweep included */}
              {running && !originalHidden && <ScanSweep />}
              {!url && original && !previewError ? <HoldToSee place="center" /> : null}
            </div>
          </div>
          <div className="flex flex-1 flex-col pt-6 lg:justify-center lg:pt-0">
            {running ? (
              <PanelShell
                title={online ? 'Checking your copy' : 'Fixing on this device'}
                lead={
                  online
                    ? 'Only the edited copy goes to the checker'
                    : 'The first scan downloads the tools it needs'
                }
                actions={
                  <Button variant="ghost" size="tall" onClick={reset}>
                    Cancel
                  </Button>
                }
              >
                <StepList
                  steps={online ? steps.slice(4) : steps.slice(0, 4)}
                  active={online ? stage - 5 : stage - 1}
                />
                <div ref={bot} />
              </PanelShell>
            ) : (
              <PanelShell
                title="Fix on this device"
                lead={
                  checkedBefore
                    ? 'We’ll start from your original and make a new copy here. The earlier check won’t apply to this copy.'
                    : 'We’ll remove hidden data and fill in visible clues. You can review the copy before anything goes online.'
                }
                actions={
                  <>
                    <Agreement checked={adult} onChange={setAdult}>
                      I’m 18 or older
                    </Agreement>
                    <Button size="tall" disabled={!adult || previewError} onClick={start}>
                      {level === 'max' ? 'Fix with Max' : 'Fix quietly'}
                    </Button>
                    {onlineOptions && (
                      <Button variant="secondary" size="tall" onClick={() => onlineOptions(level)}>
                        Online fix options
                      </Button>
                    )}
                    <Button variant="ghost" size="sm" onClick={reset}>
                      Choose another photo
                    </Button>
                  </>
                }
              >
                {previewError && (
                  <p role="alert" className="text-body text-ink-1">
                    This browser can’t open that file. Try a JPEG or PNG.
                  </p>
                )}
                {error && (
                  <p role="alert" className="text-body text-ink-1">
                    {error}
                  </p>
                )}
                <div>
                  <PrivacyLevel value={level} onChange={setLevel} />
                  {level === 'max' && (
                    <p className="mt-2 text-small text-ink-2">
                      Max changes more of the photo. It may look edited.
                    </p>
                  )}
                </div>
                <Accordion
                  type="single"
                  collapsible
                  onValueChange={(value) => {
                    if (value && window.matchMedia('(max-width:1023px)').matches)
                      requestAnimationFrame(() => settings.current?.scrollIntoView({ block: 'start' }))
                  }}
                >
                  <AccordionItem value="preferences" className="border-t border-hairline">
                    <div ref={settings} className="scroll-mt-28">
                      <AccordionTrigger className="min-h-14 py-4 text-body">Edit options</AccordionTrigger>
                    </div>
                    <AccordionContent>
                      <Setting title="Use stand-in text and codes" checked={standIns} onChange={setStandIns} />
                      <Setting title="Change distinctive street details" checked={town} onChange={setTown} />
                      <Setting
                        title="Add a faint “location withheld” notice"
                        checked={notice}
                        onChange={setNotice}
                      />
                    </AccordionContent>
                  </AccordionItem>
                </Accordion>
              </PanelShell>
            )}
          </div>
        </>
      )}
      {checkOpen && <CheckConsent close={() => setCheckOpen(false)} submit={next} />}
    </main>
  )
}
