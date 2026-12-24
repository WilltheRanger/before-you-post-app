import * as React from 'react'
import { Dialog } from 'radix-ui'
import { Download, ImageOff, Share2, X } from 'lucide-react'
import { barRef, toast } from '@/lib/toast'
import { Link } from 'wouter'
import { Wordmark } from '@/components/brand/band'
import { PageTitle, titleSize } from '@/components/account/page-title'
import { Button } from '@/components/ui/button'
import { Confirm } from '@/components/ui/confirm'
import { ScreenShot } from '@/components/product/ride-screen'
import { VerdictChip } from '@/components/product/verdict-chip'
import { CompactContext } from '@/components/product/layout-context'
import { deleteSaved, savedFile, savedFileName, savedName, useSavedUrl, type SavedPhoto } from '@/lib/account'
import { HASTE_MS } from '@/lib/haste'
import { backTo } from '@/lib/heading'
import { LoginError } from '@/lib/login'
import { share } from '@/lib/share'
import { useMedia } from '@/lib/use-media'
import { cn } from '@/lib/utils'

const when = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const drawn = (item: SavedPhoto) => item.sample === 'screenshot'
/* A photo's own shape; the ride screenshot, drawn in code, has its phone's. */
const ratio = (item: SavedPhoto) => {
  if (drawn(item)) return 390 / 844
  const [w, h] = item.aspect.split('/').map((v) => parseFloat(v))
  return w && h ? w / h : 4 / 5
}

const tileId = (item: SavedPhoto) => `saved-${item.id}`

/* A saved fixed copy, filling whatever frame it is put in. The large one is decoded before it is painted, so that one
   photo gives way to the next with no empty frame between them. */
export function SavedPicture({ item, decoding = 'async' }: { item: SavedPhoto; decoding?: 'async' | 'sync' }) {
  const url = useSavedUrl(item)
  return drawn(item) ? (
    <span className="absolute inset-x-0 top-0 block text-left" style={{ aspectRatio: '390 / 844' }}>
      <ScreenShot version="fixed" />
    </span>
  ) : url ? (
    <img src={url} alt="" draggable={false} decoding={decoding} className="absolute inset-0 size-full select-none object-cover" />
  ) : url === null ? (
    <ImageOff aria-hidden className="absolute inset-0 m-auto size-5 text-ink-3" strokeWidth={1.5} />
  ) : null
}

/* The page before there is anything on it: logged out, or with nothing saved yet. It sits in AccountSplit. */
export function SavedNone({ loggedIn }: { loggedIn: boolean }) {
  return loggedIn ? (
    <>
      <PageTitle title="No saved photos yet" lead="Fix a photo, then choose Save to your account to keep a copy here." />
      <Button asChild size="tall" className="mt-8 w-full">
        <Link href="/check">Fix a photo</Link>
      </Button>
    </>
  ) : (
    <>
      <PageTitle title="Saved photos" lead="Log in to see the fixed copies you saved. We never keep the originals." />
      {/* in place of this page, or Back would come to it twice once somebody has logged in */}
      <div className="mt-8 flex flex-col gap-2">
        <Button asChild size="tall">
          <Link href="/login" replace>
            Log in
          </Link>
        </Button>
        <Button asChild size="tall" variant="secondary">
          <Link href="/signup" replace>
            Create an account
          </Link>
        </Button>
      </div>
    </>
  )
}

/*
  The saved photos: a wall of fixed copies, newest first, each in its own shape. A row's photos share one height
  and fill its width; the last row keeps the usual height rather than stretching. A few photos are shown large.
  The photos carry the page, so a tile has no words on it: its name and date are the button's label, and are
  written out once it is open.
*/
export function SavedScreen({ items, onOpen }: { items: SavedPhoto[]; onOpen: (item: SavedPhoto) => void }) {
  const compact = React.useContext(CompactContext)
  const few = items.length <= 3
  const height = compact ? '[--h:200px]' : few ? '[--h:clamp(280px,56dvh,480px)]' : '[--h:clamp(220px,34dvh,320px)]'
  return (
    <div className="flex flex-col">
      <PageTitle title="Saved photos" lead="Fixed copies you saved. We never keep the originals." />
      <ul
        className={cn(
          'mt-6 flex flex-wrap gap-2',
          !compact && 'mt-10 gap-3',
          height,
          // takes the room left in the last row (on a phone, one or two photos fill it)
          !(compact && items.length < 3) && "after:grow-[999] after:content-['']",
        )}
      >
        {items.map((item) => (
          <li key={item.id} style={{ flexGrow: ratio(item) * 100, flexBasis: `calc(var(--h) * ${ratio(item)})` }}>
            <button
              id={tileId(item)}
              type="button"
              onClick={() => onOpen(item)}
              aria-label={`${savedName(item)}, saved ${when.format(item.savedAt)}`}
              className="relative block w-full overflow-hidden rounded-lg bg-slot outline-none transition-shadow duration-[var(--dur-menu)] ease-[var(--ease)] hover:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--focus)] focus-visible:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--focus)]"
              style={{ aspectRatio: ratio(item) }}
            >
              <SavedPicture item={item} />
              {drawn(item) ? <span className="absolute inset-0 rounded-lg shadow-[inset_0_0_0_1px_var(--hairline-strong)]" /> : null}
            </button>
          </li>
        ))}
      </ul>
      <p className={cn('mt-8 text-small text-ink-3', !compact && 'mt-10')}>Saved photos stay in this browser.</p>
    </div>
  )
}

/*
  One saved photo, opened over the whole window and laid out like the result it came from: the photo edge to edge
  with its answer in the corner, the name and what to do with it beside it (under it on a phone). Download is the
  one primary action. Share shows where the device can share files, and on a phone it leads, because it can also
  save to the phone's photos. Deleting is quiet and asks first. The other photos are a click or an arrow key away.
*/
export function SavedViewer({
  items,
  item,
  onOpen,
  onClose,
}: {
  items: SavedPhoto[]
  item: SavedPhoto | null
  onOpen: (item: SavedPhoto) => void
  onClose: () => void
}) {
  const [asking, setAsking] = React.useState(false)
  if (asking && !item) setAsking(false) // gone by itself, deleted in another tab: the next photo isn't asked about
  const last = React.useRef(item)
  if (item) last.current = item
  const step = (by: number) => {
    const next = items[items.findIndex((i) => i.id === item?.id) + by]
    if (next) onOpen(next)
  }
  return (
    <>
      <Dialog.Root open={!!item} onOpenChange={(o) => !o && onClose()}>
        <Dialog.Portal>
          {/* clear, so that the wall fades into the photo */}
          <Dialog.Overlay className="fixed inset-0 z-50" />
          <Dialog.Content
            className="fixed inset-0 z-50 flex flex-col overflow-y-auto bg-page outline-none data-[state=open]:animate-[overlay-in_240ms_var(--ease)]"
            // back to the wall, on the photo that was open last, or on the next one if that was deleted
            onCloseAutoFocus={(e) => {
              e.preventDefault()
              backTo(last.current && document.getElementById(tileId(last.current)))
            }}
            onKeyDown={(e) => {
              if ((e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') || e.altKey || e.ctrlKey || e.metaKey) return
              e.preventDefault() // the browser would move the row as well, if the keyboard is in it
              step(e.key === 'ArrowRight' ? 1 : -1)
            }}
          >
            <header className="sticky top-0 z-20 shrink-0 bg-page">
              <div className="mx-auto flex h-16 max-w-[1344px] items-center justify-between px-4 md:px-12">
                <Wordmark className="max-[349px]:text-body" />
                <Dialog.Close asChild>
                  <Button variant="ghost" size="sm" className="-mr-3 px-3">
                    <X strokeWidth={1.5} /> Close
                  </Button>
                </Dialog.Close>
              </div>
            </header>
            {item ? (
              <ViewerBody
                item={item}
                items={items}
                onOpen={onOpen}
                onDelete={() => setAsking(true)}
                words={(name, saved) => (
                  <>
                    <Dialog.Title asChild>{name}</Dialog.Title>
                    <Dialog.Description asChild>{saved}</Dialog.Description>
                  </>
                )}
              />
            ) : null}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      <Confirm
        open={asking}
        onOpenChange={setAsking}
        title="Delete this photo?"
        description="It’s removed from your account. This can’t be undone."
        action="Delete photo"
        onAction={async () => {
          if (!item) return
          const at = items.indexOf(item)
          try {
            await deleteSaved(item.id)
            last.current = items[at + 1] ?? items[at - 1] ?? null
            onClose()
            toast('Photo deleted')
          } catch (e) {
            toast(e instanceof LoginError ? e.message : 'We couldn’t delete this photo. Try again.')
          }
        }}
      />
    </>
  )
}

export function ViewerBody({
  item,
  items,
  onOpen,
  onDelete,
  words,
}: {
  item: SavedPhoto
  items: SavedPhoto[]
  onOpen?: (item: SavedPhoto) => void
  onDelete?: () => void
  /** the dialog wraps the name and the date in its own title and description */
  words?: (name: React.ReactElement, saved: React.ReactElement) => React.ReactNode
}) {
  const compact = React.useContext(CompactContext)
  const url = useSavedUrl(item)
  const [file, setFile] = React.useState(() => savedFileName(item))
  // read ahead, because a phone only shares right after the press
  const copy = React.useRef<Promise<File | undefined>>(undefined)
  React.useEffect(() => {
    let alive = true
    setFile(savedFileName(item)) // until its own is known
    copy.current = savedFile(item).then(
      (blob) => {
        if (!blob) return
        const name = savedFileName(item, blob)
        if (alive) setFile(name)
        return new File([blob], name, { type: blob.type })
      },
      () => undefined,
    )
    return () => void (alive = false)
  }, [item])
  // asked with an empty file: the button is there before the copy is read, and stays from photo to photo
  const canShare = !!navigator.canShare?.({ files: [new File([], file, { type: item.sample ? 'image/webp' : 'image/jpeg' })] })
  const phone = useMedia('(pointer: coarse)')
  async function shareCopy() {
    const ready = await copy.current
    if (!ready || (await share(ready)) === 'refused') toast('Couldn’t share. Download the copy instead.')
  }

  const r = ratio(item)
  const answer = item.after && url !== null ? (
    // a label for each photo, there with it at once: its colours and letters move where one photo's answer changes
    <VerdictChip key={item.id} state={item.after} size={compact || drawn(item) ? 'app' : 'hero'} corner="bl" radius={drawn(item) ? 'xl' : 'none'} className="pointer-events-none absolute bottom-0 left-0 [&_.roll-char]:animate-none!" />
  ) : null
  const picture = (
    <div className="relative w-full overflow-hidden" style={{ aspectRatio: r }} role="img" aria-label={savedName(item)}>
      <SavedPicture item={item} decoding="sync" />
    </div>
  )
  // on a phone a photo is as wide as the window, if the words, the row and the buttons leave it the height for that
  const tall = `calc(100cqw / ${r}${drawn(item) ? ' + 2.5rem' : ''})`
  // the phone screenshot stands on its ground like a phone; a photo fills its side of the window
  const photo = compact ? (
    <div className={cn('flex grow-[999] basis-0 justify-center bg-sunken', drawn(item) && 'py-5')} style={{ minHeight: `min(200px, 44cqw, ${tall})`, maxHeight: tall }}>
      <div className={cn('relative h-full max-w-full', drawn(item) && 'overflow-hidden rounded-xl ring-1 ring-[var(--hairline-strong)]')} style={{ aspectRatio: r }}>
        {picture}
        {answer}
      </div>
    </div>
  ) : (
    <div
      className="sticky top-16 flex h-[calc(100dvh-4rem)] items-center justify-center self-start bg-sunken"
      style={{ width: `min(100%, calc((100dvh - 4rem) * ${drawn(item) ? 0.8 : r}))` }}
    >
      <div
        className={cn('relative w-full', drawn(item) && 'overflow-hidden rounded-xl ring-1 ring-[var(--hairline-strong)]')}
        style={drawn(item) ? { maxWidth: `calc((100dvh - 4rem) * 0.88 * ${r})` } : undefined}
      >
        {picture}
        {answer}
      </div>
    </div>
  )

  const name = <h2 className={titleSize(compact)}>{savedName(item)}</h2>
  const saved = (
    // with a second line for every photo as soon as one of them needs it
    <p className={cn('mt-1 text-body text-ink-2', !compact && items.some((i) => i.still) && 'min-h-[2lh]')}>
      Saved {when.format(item.savedAt)}
      {item.still ? '. It still gives the place away.' : null}
    </p>
  )
  // the ride screenshot is drawn by the page: there is no picture to save or share
  const actions = drawn(item) ? null : url === null ? (
    <p className="flex min-h-12 items-center text-body text-ink-2">This browser no longer has this photo’s file.</p>
  ) : (
    <div className="flex gap-2">
      {canShare ? (
        <Button size="tall" variant={phone ? 'primary' : 'secondary'} className={cn('flex-1', phone && 'order-1')} onClick={shareCopy}>
          <Share2 strokeWidth={1.5} /> Share
        </Button>
      ) : null}
      {url ? (
        <Button asChild size="tall" variant={canShare && phone ? 'secondary' : 'primary'} className="flex-1">
          <a href={url} download={file}>
            <Download strokeWidth={1.5} /> Download
          </a>
        </Button>
      ) : (
        // its file is being read
        <Button size="tall" variant={canShare && phone ? 'secondary' : 'primary'} className="flex-1" disabled>
          <Download strokeWidth={1.5} /> Download
        </Button>
      )}
    </div>
  )
  const others = items.length > 1 ? <Others items={items} item={item} onOpen={onOpen} /> : null
  const remove = (
    <Button variant="link" className="min-h-11 px-0 text-small font-normal" onClick={onDelete}>
      Delete from your account
    </Button>
  )
  // The small photos and the buttons keep their places from photo to photo, whatever its shape: on a phone at the foot
  // of the window, on a computer in a column of one width. Where there are no buttons their place stays empty.
  if (compact)
    return (
      <div className="@container flex flex-1 flex-col">
        {photo}
        <div className="flex flex-1 flex-col px-4 pt-5 @2xl:px-12">
          {words ? words(name, saved) : <>{name}{saved}</>}
          {others ? <div className="mt-auto pb-1.5 pt-3">{others}</div> : null}
          <div className={cn('flex', !actions && 'mb-22')}>{remove}</div>
          {actions ? (
            <div ref={barRef} className={cn('sticky bottom-0 [@media(max-height:320px)_and_(max-width:520px)]:static -mx-4 bg-page px-4 pb-7 pt-3 shadow-[0_-1px_0_var(--hairline)] @2xl:-mx-12 @2xl:px-12', !others && 'mt-auto')}>{actions}</div>
          ) : null}
        </div>
      </div>
    )
  return (
    <div className="grid flex-1 grid-cols-[minmax(0,1fr)_38vw]">
      {photo}
      <div className="flex px-8 xl:px-12">
        <div className="mx-auto flex w-full max-w-[440px] flex-col justify-center py-6">
          {words ? words(name, saved) : <>{name}{saved}</>}
          {actions || others ? <div className="mt-8 min-h-12">{actions}</div> : null}
          <div className="mt-2 flex">{remove}</div>
          {others ? <div className="mt-8">{others}</div> : null}
        </div>
      </div>
    </div>
  )
}

const GAP = 8 // px between two small photos

/* Puts the small photo that is open in the middle of the row. After a press on it the row stands still, as long as both
   photos beside it are whole in sight. */
function center(ul: HTMLElement, pressed = false) {
  const here = ul.querySelector<HTMLElement>('[aria-current]')
  if (!here) return
  const room = (ul.clientWidth - here.offsetWidth) / 2
  const middle = here.offsetLeft - room
  if (!pressed || Math.abs(ul.scrollLeft - middle) > room - here.offsetWidth - GAP) ul.scrollLeft = middle
}

/* The other saved photos, small, in one row that scrolls sideways. The one that is open has the ring. */
function Others({ items, item, onOpen }: { items: SavedPhoto[]; item: SavedPhoto; onOpen?: (item: SavedPhoto) => void }) {
  const row = React.useRef<HTMLUListElement>(null)
  const pressed = React.useRef({ id: '', time: -Infinity, x: 0, again: false })
  React.useEffect(() => {
    center(row.current!, pressed.current.id === item.id)
    pressed.current.id = ''
  }, [item])
  React.useEffect(() => {
    const ul = row.current!
    const ro = new ResizeObserver(() => center(ul)) // the phone was turned
    ro.observe(ul)
    // A plain mouse's wheel goes up and down only: over the row it moves the row, and the page once the row is at its end.
    const turn = (e: WheelEvent) => {
      pressed.current.time = -Infinity // the next press is a new one
      const from = ul.scrollLeft
      const by = e.deltaY * (e.deltaMode === e.DOM_DELTA_PAGE ? ul.clientWidth : 1) // a wheel can be set to whole screens
      if (!e.ctrlKey && Math.abs(e.deltaY) > Math.abs(e.deltaX)) ul.scrollLeft += by
      if (ul.scrollLeft !== from) e.preventDefault()
    }
    ul.addEventListener('wheel', turn, { passive: false }) // with React's onWheel the page would go along
    return () => {
      ro.disconnect()
      ul.removeEventListener('wheel', turn)
    }
  }, [])
  return (
    // tabIndex: in Firefox what scrolls would be a stop of its own
    <ul ref={row} tabIndex={-1} aria-label="Your saved photos" className="relative -m-1.5 flex gap-2 overflow-x-auto p-1.5 [scrollbar-width:none]">
      {items.map((i) => (
        <li key={i.id} className="shrink-0">
          <button
            type="button"
            aria-label={`${savedName(i)}, saved ${when.format(i.savedAt)}`}
            aria-current={i.id === item.id || undefined}
            // a browser doesn't move the row for one that is partly in sight
            onFocus={(e) => e.currentTarget.matches(':focus-visible') && e.currentTarget.scrollIntoView({ block: 'nearest', inline: 'nearest' })}
            onClick={(e) => {
              const { time, x, again } = pressed.current
              const { left, width } = e.currentTarget.getBoundingClientRect()
              const same = !!e.detail && e.timeStamp - time < HASTE_MS && Math.abs(e.clientX - x) < width / 2 + GAP
              pressed.current = { id: '', time: e.timeStamp, x: left + width / 2, again: same }
              // The second press of a double one was meant for the photo that stood there, though the row may have moved
              // by then. Whoever goes on pressing means it.
              if (same && !again) return
              pressed.current.id = i.id
              onOpen?.(i)
            }}
            className={cn(
              'relative block h-16 w-[52px] scroll-mx-1.5 overflow-hidden rounded-md bg-slot outline-none transition-shadow duration-[var(--dur-press)]',
              i.id === item.id
                ? 'shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--open)] [--open:var(--ink-1)] focus-visible:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--open),0_0_0_6px_var(--focus)] [[data-theme=dark]_&]:[--open:var(--brand)]'
                : 'hover:shadow-[0_0_0_2px_var(--page),0_0_0_3px_var(--ink-3)] focus-visible:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--focus)]',
            )}
          >
            <SavedPicture item={i} />
            {drawn(i) ? <span className="absolute inset-0 rounded-md shadow-[inset_0_0_0_1px_var(--hairline-strong)]" /> : null}
          </button>
        </li>
      ))}
    </ul>
  )
}
