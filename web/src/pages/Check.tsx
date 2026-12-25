import * as React from 'react'
import { flushSync } from 'react-dom'
import { Link, useSearch } from 'wouter'
import { toast } from '@/lib/toast'
import { X } from 'lucide-react'
import { Wordmark } from '@/components/brand/band'
import {
  CompactContext,
  PageHeadingContext,
  Panel,
  Stage,
  StartScreen,
  isEnding,
  type FlowCtx,
  type StepId,
} from '@/components/product/flow'
import { Button } from '@/components/ui/button'
import { FIX_STEPS, LIVE_STEPS, SCAN_STEPS, getSample, type Clue, type Sample } from '@/lib/samples'
import { useMedia } from '@/lib/use-media'
import { cn } from '@/lib/utils'
import { LEVEL_NAME, type Level } from '@/components/product/privacy-level'
import { ApiError, fixPhoto, liveChecks, resultSample, track, uploadSample, type FixProgress } from '@/lib/api'
import { afterError, asksFirst, copyOf, kept as wasKept, mayKeep, toSave, unsaved, withYours, yours, type Sent } from '@/lib/outcome'
import { listed } from '@/lib/listed'
import { putBack } from '@/lib/put-back'
import { challenge, eligibleUpload, savedDetails, savedPosition } from '@/lib/phone-access'
import { paced } from '@/lib/pace'
import { copyToSend, openPicked, refusal } from '@/lib/photo'
import { play, played } from '@/lib/recording'
import { stayAwake } from '@/lib/awake'
import { capabilities, closed, type Capabilities } from '@/lib/server'
import { download, share } from '@/lib/share'
import { spoken } from '@/lib/spoken'
import { CameraCapture } from '@/components/product/camera-capture'
import { GuardProvider } from '@/components/product/guard'
import { AccountMenu } from '@/components/account/account-menu'
import { toHeading } from '@/lib/heading'
import { useLosable } from '@/lib/leave'
import { levelAt } from '@/lib/preferences'

// The person's own photo. It can only get a score if it was taken where they may be now: with the
// in-app camera, or with a location saved in the file to compare with theirs.
type Upload = {
  file: File
  photo: Blob // the file, or what this browser made of it to show it
  sample: Sample
  camera: boolean
  scored: boolean
  saved: string[]
}

const photoTop = () => document.querySelector('.vt-stage')?.getBoundingClientRect().top ?? NaN
let latest: ViewTransition

// Two fingers have zoomed in, so somebody is looking closely at the photo. It stays put, and so does their view
const zoomed = () => (window.visualViewport?.scale ?? 1) > 1.01

/*
  Every step starts at its top, or, in a window too low for its photo and its words (a page at 200%), at the words.
  Gives back how far down the page its headline is gone.
*/
function toStart() {
  window.scrollTo({ top: 0 })
  const headline = document.querySelector('.vt-stage + .vt-panel h1')
  const gone = (headline?.getBoundingClientRect().top ?? 0) - 64
  if (!zoomed()) headline?.scrollIntoView({ block: 'nearest' })
  return gone
}

/*
  Step changes run inside a View Transition: the panel's words cross-fade with a short rise and the
  photo's marks cross-fade in place (styles in globals.css). Browsers without it, and reduced motion,
  simply change step. With `more`, the step stays and gets more in it: the words that were there don't dim.
  What a transition takes a picture of hears no press until it is over, so it takes the old step alone.
*/
function softly(update: () => void, more = false) {
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return update()
  const { classList, style } = document.documentElement
  classList.remove('step-in')
  const change = (latest = document.startViewTransition(() => {
    const before = photoTop()
    flushSync(update)
    const moved = photoTop() - before || 0 // a scrolled page goes back to its top
    style.setProperty('--moved', `${moved}px`)
    classList.toggle('photo-moves', !!moved)
    classList.toggle('same-step', more)
    classList.add('step-in')
  }))
  // a change that comes before the last one has settled skips it, which is fine and not an error
  change.ready.catch(() => {})
  void change.finished.then(() => change === latest && classList.remove('step-in'))
}

// The steps a link can open on. Consent and "not scored" need a photo of the person's own: a sample
// sends nothing, so there is nothing to agree to.
const STEPS: StepId[] = ['start', 'scan', 'found', 'fixing', 'result', 'miss', 'unknown']
const TICK = 900

// Where a link opens. A sample alone plays from the start, and so does one with a recording that is asked for a
// step the server never stops at.
function opening(sample: string | null, step: string | null): { sample: Sample; step: StepId } {
  const s = getSample(sample ?? 'porch')
  const asked = STEPS.find((known) => known === step) ?? 'start'
  if (s.recording && isEnding(asked)) return { sample: played(s, s.recording).sample, step: asked }
  const plays = asked === 'start' ? !!sample : !!s.recording && (asked === 'found' || asked === 'fixing')
  return { sample: s, step: plays ? 'scan' : asked }
}

/*
  The app itself: photo stage on the left, one panel of words and actions on the right; stacked on
  phones. A desktop starts on one centred column instead, since there is no photo yet.
*/
export default function Check() {
  const params = new URLSearchParams(useSearch())
  const [opened] = React.useState(() => opening(params.get('sample'), params.get('step')))

  const [sample, setSample] = React.useState<Sample>(opened.sample)
  const [step, setStep] = React.useState<StepId>(opened.step)
  const [progress, setProgress] = React.useState(0)
  const [agreed, setAgreed] = React.useState(false) // to what the step before the photo leaves says
  const [level, setLevel] = React.useState<Level>(() => levelAt('start', params.get('level')))
  const [hovered, setHovered] = React.useState<number | null>(null)
  const desktop = useMedia('(min-width: 1024px)', true)
  const [capturing, setCapturing] = React.useState(false)
  const onBand = step === 'start' && desktop && !capturing
  // on a phone the start's heading sits on the grain band too, so the header goes over it the same way
  const headerOnBand = step === 'start' && !capturing
  // from the moment there is a photo it runs edge to edge down the left side, and stays there
  const bleed = step !== 'start' && desktop

  const view = capturing ? 'camera' : step
  const last = React.useRef<string>(view)
  const readOn = React.useRef(0) // whoever is further down than this has read on
  React.useLayoutEffect(() => {
    if (last.current !== view) {
      toHeading()
      setHovered(null) // the list it was in is gone, and never says that the mouse has left
      readOn.current = toStart()
    }
    last.current = view
  }, [view])
  // it starts again when a phone is turned or the page is zoomed, unless somebody has read on
  React.useEffect(() => {
    // an iPhone's innerWidth shrinks under two fingers, a computer's clientWidth beside a scrollbar
    const wide = () => Math.max(window.innerWidth, document.documentElement.clientWidth)
    let width = wide()
    const resized = () => {
      if (wide() === width) return // only a phone's own bars, which come and go
      width = wide()
      if (zoomed()) return void (readOn.current = 0) // their place stays theirs until the next step
      requestAnimationFrame(() => {
        if (window.scrollY < readOn.current) readOn.current = toStart()
      })
    }
    window.addEventListener('resize', resized)
    return () => window.removeEventListener('resize', resized)
  }, [])

  const [upload, setUpload] = React.useState<Upload | null>(null)
  const [clues, setClues] = React.useState<Clue[]>([]) // what the server has found and changed so far
  const [again, setAgain] = React.useState(false) // it is swapping what its last attack still found
  const [copy, setCopy] = React.useState<File | null>(null) // the fixed photo
  const [full, setFull] = React.useState<File | null>(null) // the one we checked, before any clue was put back
  const [kept, setKept] = React.useState<File | null>(null) // the same one, once they have it
  const [saved, setSaved] = React.useState<File | null>(null) // and once it is in their account
  const [why, setWhy] = React.useState('')
  const [over, setOver] = React.useState<string>()
  const [demo, setDemo] = React.useState(false)
  const [accounts, setAccounts] = React.useState(true)
  const [sent, setSent] = React.useState<Sent>()
  const had = React.useRef<{ sample: Sample; clues: Clue[]; step: StepId; why: string; level: Level }>(undefined) // before a stronger level
  const tries = React.useRef(0)
  const lost = copy && copy !== kept ? unsaved(sample.clues, !!upload?.camera) : undefined
  const mayDrop = useLosable(upload && step === 'scan' ? 'Your photo is still being fixed.' : lost)
  const server = React.useRef<Promise<Capabilities> | null>(null)
  const bot = React.useRef<HTMLDivElement>(null)
  const library = React.useRef<HTMLInputElement>(null)
  const sequence = React.useRef(0)
  const putting = React.useRef<object>(undefined) // a clue is being put back; anything that leaves the answer drops it
  React.useEffect(
    () => () => {
      sequence.current++
    },
    [],
  )
  React.useEffect(
    () => () => {
      if (upload?.sample.photo) URL.revokeObjectURL(upload.sample.photo.original)
    },
    [upload],
  )

  function reset() {
    putting.current = undefined
    sequence.current++
    setAgreed(false)
    setUpload(null)
    setCopy(null)
    setSample(opened.sample)
    setCapturing(false)
    setStep('start')
    toast.dismiss() // what was said is about the photo they leave
  }

  // a sample's fixed photo comes while its first steps play, or the close-ups and the answer would begin empty
  React.useEffect(() => {
    if (!upload && step !== 'start' && sample.photo) new Image().src = sample.photo.fixed
  }, [upload, step, sample])

  // the steps of a sample with prepared answers advance one at a time, then the flow moves on
  React.useEffect(() => {
    if (upload || sample.recording || (step !== 'scan' && step !== 'fixing')) return
    const total = step === 'scan' ? SCAN_STEPS.length : FIX_STEPS.length
    const t = window.setTimeout(
      () => {
        if (progress < total) setProgress((p) => p + 1)
        else softly(() => setStep(step === 'scan' ? 'found' : 'result'))
      },
      progress === total ? 500 : TICK,
    )
    return () => window.clearTimeout(t)
  }, [step, progress, upload, sample])

  // every step of an answer is something the server has said
  const follow = (p: FixProgress) => {
    const show = () => {
      setClues((seen) => track(seen, p))
      setProgress((at) => Math.max(at, p.type === 'checking' ? 2 : 1))
      if (p.type === 'again' || p.type === 'checking') setAgain(p.type === 'again')
    }
    if (p.type === 'found') softly(show, true) // the list of clues moves the words
    else show()
  }
  const lastTick = async () => {
    setProgress(LIVE_STEPS.length)
    await new Promise((done) => setTimeout(done, 500))
  }

  // A sample with a recording: what the server answered about it, at a pace that can be followed.
  React.useEffect(() => {
    const { recording } = sample
    if (step !== 'scan' || upload || !recording) return
    const ctrl = new AbortController()
    async function show(answer: NonNullable<Sample['recording']>) {
      await new Promise(requestAnimationFrame) // opened in a tab behind, it waits until somebody looks
      if (!(await play(answer, follow, ctrl.signal))) return
      await lastTick()
      if (ctrl.signal.aborted) return
      const end = played(sample, answer)
      softly(() => {
        setSample(end.sample)
        setStep(end.outcome)
      })
    }
    void show(recording)
    return () => ctrl.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, upload, sample])

  const go = (s: StepId, at?: Level) => {
    if (s === 'start' && asksFirst(step, level, over) && !mayDrop.current()) return
    putting.current = undefined
    softly(() => {
      setLevel((now) => levelAt(s, params.get('level'), at ?? now))
      if (s === 'start') return reset()
      if (s === 'scan' || s === 'fixing') setProgress(0)
      if (s === 'scan') {
        toast.dismiss(`try-${tries.current}`) // the last one didn't work. The message about a copy stays its time
        had.current = at && { sample, clues, step, why, level }
        if (step === 'consent') setAgreed(true) // "Agree and fix"
        setClues([])
        setAgain(false)
      } else if (at && had.current) setClues(had.current.clues) // back on the answer they had, which has its numbers from these
      if (s === 'scan' && upload) {
        setWhy('')
        setSample(upload.sample)
      }
      setStep(s)
    })
  }

  // The person's own photo leaves here, once they have agreed. Their location is read now, only once
  // and only if the photo can get a score.
  React.useEffect(() => {
    if (step !== 'scan' || !upload || !agreed) return
    const ctrl = new AbortController()
    const { signal } = ctrl
    const sleep = stayAwake()
    async function fix({ file, photo, sample, camera, scored, saved }: Upload) {
      // asked when they picked the photo; a server that was still waking up gets a second chance
      const can = await (server.current ?? capabilities()).catch(capabilities)
      server.current = null
      if (signal.aborted) return
      const shut = closed(can)
      if (shut) throw new ApiError(shut, 0, true)
      const proof = can.turnstile ? await challenge(bot.current, signal).catch(() => null) : null // a blocker may stop its script
      if (signal.aborted) return
      if (can.turnstile && !proof) throw new ApiError('We couldn’t verify this browser. Is a blocker in the way?', 403)
      const where = scored ? await eligibleUpload(file, camera) : null
      if (signal.aborted) return
      if (!where && !can.anywhere) throw new ApiError('We can only check a photo taken where you are now.', 0)
      const copied = await copyToSend(photo)
      if (!copied) throw new ApiError('This browser couldn’t copy that photo. Try another photo or browser.', 400)
      const steps = paced(follow, signal)
      const response = await fixPhoto(copied.photo, where, signal, proof, level, steps.add)
      const result = resultSample(sample, response, can.fake)
      const fixed = await (await fetch(response.photo)).blob()
      await steps.end()
      if (signal.aborted) return
      await lastTick()
      if (signal.aborted) return
      if (had.current && result.outcome === 'unknown') throw new ApiError('The check didn’t finish.', 0)
      setSample(result.sample)
      const whole = copyOf(result.outcome, fixed, result.sample.clues, level)
      setCopy(whole)
      setFull(whole)
      setWhy(result.why ?? '')
      setOver(undefined)
      setDemo(can.fake)
      setAccounts(can.accounts)
      setSent({ size: copied.size, located: !!where, saved })
      go(result.outcome)
    }
    fix(upload).catch((e: unknown) => {
      if (signal.aborted) return
      const reason = e instanceof ApiError ? e.message : 'We couldn’t reach the checker.'
      setOver(e instanceof ApiError && e.over ? reason : undefined)
      const last = had.current
      const next = afterError(e, last?.step)
      go(next, last?.level)
      if (last) {
        setSample(last.sample)
        setWhy(last.why)
        toast(`${LEVEL_NAME[level]} didn’t work. ${reason}`, { id: `try-${++tries.current}`, duration: 8000 })
      } else setWhy(reason)
    })
    // leaving the step (Close, another photo) drops the answer
    return () => {
      ctrl.abort()
      sleep()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, upload, agreed])

  const onPhoto = async (file: File, camera = false) => {
    const refuse = (words: string) => {
      setCapturing(false) // a shot turned away would leave "Take photo" grey for good
      toast(words, { id: 'refused', duration: 4000 + Math.random() }) // another length starts its clock anew
    }
    if (!liveChecks) return refuse('This copy of the app isn’t connected to our server. Try a sample.')
    const no = refusal(file)
    if (no) return refuse(no)
    const id = ++sequence.current
    const opening = `opening-${id}`
    const [opened, position, saved] = await Promise.all([
      openPicked(file, () => toast.loading('Opening your photo', { id: opening })),
      savedPosition(file),
      savedDetails(file),
    ])
    toast.dismiss(opening)
    if (sequence.current !== id) {
      if (opened) URL.revokeObjectURL(opened.url) // they left, or picked another one meanwhile
      return
    }
    if (!opened) return refuse('This browser can’t open that photo. Try a JPEG or PNG.')
    toast.dismiss('refused') // said about another file, it would lie on the next step's words
    // Asking what the server can do says nothing about the photo, and it wakes a sleeping server
    // while the person reads what will be sent.
    server.current = capabilities()
    server.current.catch(() => {})
    const s = uploadSample(opened.url, opened.size, !!position)
    // in one step, or the start shows for a moment behind the camera
    softly(() => {
      setUpload({ file, photo: opened.photo, sample: s, camera, scored: camera || !!position, saved })
      setCapturing(false)
      setAgreed(false)
      setCopy(null)
      setWhy('')
      setSample(s)
      setStep('consent')
    })
  }

  // a phone opens its share sheet, and can download the copy too; a computer downloads it
  const shares =
    !!copy && matchMedia('(pointer: coarse)').matches && !!navigator.canShare?.({ files: [copy] })
  // the better the fix, the easier it is to post the wrong one later
  const remind = (which: string) => toast(`${which} The original looks the same.`, { id: 'saved', duration: 8000 })
  const downloadFixed = () => {
    if (!copy || !download(sample.photo!.fixed, copy.name)) return
    // inside another app on Android a download may come to nothing, without a word
    if (/; wv\)/.test(navigator.userAgent))
      return toast('This app may not save photos. If it didn’t, open this page in your browser.', { id: 'saved', duration: 8000 })
    setKept(copy)
    remind(`Look for ${copy.name}, your newest download.`)
  }
  const shareFixed = () => {
    if (!copy) return
    void share(copy).then((how) => {
      if (how === 'refused') downloadFixed()
      if (how !== 'shared') return
      setKept(copy)
      remind('If you saved it, it’s the newest of your photos.')
    })
  }

  // "Keep original": the clue goes back into their copy as it was, here in the browser. What we checked was the copy
  // with every fix, so the one with a clue put back has no answer.
  const keepOriginal = async (clue?: Clue) => {
    if (putting.current) return
    const whole = sample.full ?? sample
    const had = sample.clues.filter(yours).map((c) => c.key!)
    const keys = !clue ? [] : had.includes(clue.key!) ? had.filter((k) => k !== clue.key) : [...had, clue.key!]
    if (!keys.length)
      return softly(() => {
        setSample(whole)
        setCopy(full)
      }, true)
    const mine = (putting.current = {})
    try {
      const swapped = listed(whole.clues, clues).filter((c) => mayKeep(c) && !wasKept(c))
      const original = upload?.photo ?? whole.photo!.original
      const back = swapped.map((c) => keys.includes(c.key!))
      const url = await putBack(original, whole.photo!.fixed, swapped.map((c) => c.rect!), back)
      const jpeg = await (await fetch(url)).blob()
      if (putting.current !== mine) return
      const now = withYours(whole.clues, keys)
      const copied = full && copyOf(step, jpeg, now, level)
      // each choice has its own name, so that a message about a download leads to the right one
      const name = copied?.name.replace(/\.jpg$/, `-with-${swapped.filter((_, i) => back[i]).map((c) => c.n).join('-')}.jpg`)
      softly(() => {
        setSample({ ...whole, full: whole, after: undefined, photo: { ...whole.photo!, fixed: url }, clues: now })
        setCopy(copied && new File([copied], name!, { type: copied.type }))
      }, true)
    } catch {
      if (putting.current === mine) toast('We couldn’t put that back. Your photo is as it was.')
    } finally {
      if (putting.current === mine) putting.current = undefined
    }
  }

  const ctx: FlowCtx = {
    sample,
    step,
    progress,
    level,
    setLevel,
    hovered,
    setHovered,
    go,
    // A sample sends nothing, so it plays at once. The next one is set in the same step, so its answer
    // never shows first.
    pick: (id) =>
      softly(() => {
        sequence.current++
        putting.current = undefined
        toast.dismiss()
        setUpload(null)
        setCopy(null)
        setSample(getSample(id))
        setClues([])
        setAgain(false)
        setProgress(0)
        setStep('scan')
      }),
    share: shareFixed,
    download: downloadFixed,
    onPhoto,
    choose: (useCamera) => (useCamera ? setCapturing(true) : library.current?.click()),
    own: upload ? { scored: upload.scored, clues, again, shares, demo, accounts, why, over, sent } : undefined,
    recorded: !upload && sample.recording ? { on: sample.recording.on, clues, again } : undefined,
    keep: isEnding(step) && step !== 'unknown' && (upload ? full : sample.recording) ? (c) => void keepOriginal(c) : undefined,
    saveInput: copy ? () => toSave(step, sample, copy) : undefined,
    saved: !!copy && copy === saved,
    onSaved: () => {
      setKept(copy)
      setSaved(copy)
    },
  }

  return (
    // isolate, so the start's band can sit under everything but still over the page colour;
    // clipped sideways, since the band is as wide as the window
    <div className="isolate flex min-h-dvh flex-col overflow-x-clip bg-page">
      <header
        className={cn(
          'sticky top-0 z-20 bg-page shadow-[0_1px_0_var(--hairline)]',
          // on the desktop start the header sits on the band: no fill, light words, and it scrolls away with it
          headerOnBand && 'scheme-night relative bg-transparent shadow-none',
          // over a full-bleed ending the photo starts right under it, so no hairline
          bleed && 'shadow-none',
        )}
      >
        <div className="mx-auto flex h-16 max-w-[1344px] items-center justify-between px-4 md:px-12">
          <Link href="/" className="-my-2.5 rounded-md py-2.5" aria-label="Before You Post, home">
            <Wordmark className="max-[349px]:text-body" />
          </Link>
          <div className="flex items-center gap-2">
            {/* logged in, the account menu; logged out the header stays quiet, and saving asks */}
            <AccountMenu loggedOut="none" />
            <Button asChild variant="ghost" size="sm" className={cn('-mr-3 px-3', headerOnBand && 'text-ink-1')}>
              <Link href="/">
                <X strokeWidth={1.5} /> Close
              </Link>
            </Button>
          </div>
        </div>
      </header>

      <GuardProvider>
        <CompactContext.Provider value={!desktop}>
          <PageHeadingContext.Provider value={true}>
            {capturing ? (
              <CameraCapture onCapture={(file) => void onPhoto(file, true)} onCancel={reset} onLibrary={() => library.current?.click()} />
            ) : onBand ? (
              // a little above the middle of the window, where the eye lands
              <main className="mx-auto flex w-full max-w-[1344px] flex-1 flex-col justify-center px-12 pb-16 pt-8 [@media(max-height:860px)]:pb-6 [@media(max-height:860px)]:pt-4">
                <StartScreen ctx={ctx} />
              </main>
            ) : bleed ? (
              // the photo is the window's left side, edge to edge; the words are centred in the rest
              <main className="grid flex-1 grid-cols-[auto_minmax(0,1fr)]">
                {/* over the words, also while they rise in: the divider's handle starts half on them */}
                <Stage ctx={ctx} className="vt-stage z-[1]" />
                <div className="vt-panel flex px-8 xl:px-12">
                  <div className="mx-auto flex w-full max-w-[clamp(460px,41vw,600px)] flex-col justify-center py-6">
                    <Panel ctx={ctx} />
                    {step === 'scan' && upload && <div ref={bot} />}
                  </div>
                </div>
              </main>
            ) : (
              <main className="flex w-full flex-1 flex-col px-[var(--gutter)] [--gutter:16px] md:[--gutter:48px]">
                {step === 'start' ? null : <Stage ctx={ctx} className="vt-stage w-full" />}
                <div className="vt-panel flex flex-1 flex-col pt-6">
                  {/* a box here too, as on a desktop: a tablet that is turned keeps its panel, and what was saved or typed */}
                  <div className="contents">
                    <Panel ctx={ctx} />
                    {step === 'scan' && upload && <div ref={bot} />}
                  </div>
                </div>
              </main>
            )}
          </PageHeadingContext.Provider>
        </CompactContext.Provider>

        {/* A file from the picker is always a library photo, even on a mobile browser. */}
        <input
          ref={library}
          type="file"
          accept="image/*,.heic,.heif"
          className="sr-only"
          tabIndex={-1}
          aria-hidden
          onChange={(e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (f) void onPhoto(f)
          }}
        />
      </GuardProvider>
      {/* here through every step: words are only read out where there was something before them */}
      <p role="status" className="sr-only">
        {spoken(ctx)}
      </p>
    </div>
  )
}
