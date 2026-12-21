import * as React from 'react'
import { Download, Share2, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { Confirm } from '@/components/ui/confirm'
import { ResponsiveSheet } from '@/components/ui/sheet'
import { ScreenShot } from '@/components/product/ride-screen'
import { VerdictChip } from '@/components/product/verdict-chip'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { ACCOUNT_PREVIEW, deleteSaved, savedFile, savedName, useSavedUrl, type SavedPhoto } from '@/lib/account'
import { cn } from '@/lib/utils'

const day = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' })
const when = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const ratio = (aspect: string) => {
  const [w, h] = aspect.split('/').map((v) => parseFloat(v))
  return w && h ? w / h : 4 / 5
}

/*
  A saved fixed copy. A photo fills its frame; the ride screenshot, drawn in code, keeps its phone
  shape on a sunken ground, as it does in the app's endings. Opened, the band of the copy's own check
  sits flush in the corner, like everywhere else (a copy fixed on the device alone has none). The
  grid's tiles leave it off: saved copies mostly share one answer, and a label on every tile is noise.
*/
function SavedPicture({ item, tile = false }: { item: SavedPhoto; tile?: boolean }) {
  const url = useSavedUrl(item)
  const drawn = item.sample === 'screenshot'
  return (
    <div
      className="relative w-full overflow-hidden rounded-xl bg-slot"
      style={{ aspectRatio: tile ? '4 / 5' : drawn ? '0.8' : item.aspect }}
      role="img"
      aria-label={`${savedName(item)}, fixed copy`}
    >
      {drawn ? (
        <div className="absolute inset-0 grid place-items-center bg-sunken">
          <div className="relative h-[88%] overflow-hidden rounded-lg ring-1 ring-[var(--hairline-strong)]" style={{ aspectRatio: '390 / 844' }}>
            <ScreenShot version="fixed" />
          </div>
        </div>
      ) : url ? (
        <img src={url} alt="" draggable={false} decoding="async" className="absolute inset-0 size-full select-none object-cover" />
      ) : null}
      {item.after && !tile ? (
        <VerdictChip state={item.after} live={false} corner="bl" radius="xl" className="pointer-events-none absolute bottom-0 left-0" />
      ) : null}
    </div>
  )
}

/* The saved photos: a grid of fixed copies, newest first; a plain panel when there are none. */
export function SavedScreen({
  items,
  loggedIn,
  onOpen,
}: {
  items: SavedPhoto[]
  loggedIn: boolean
  onOpen: (item: SavedPhoto) => void
}) {
  const compact = React.useContext(CompactContext)
  const Heading = React.useContext(PageHeadingContext) ? 'h1' : 'h2'
  return (
    <div className="flex flex-col">
      <div className="flex flex-col gap-2">
        <Heading
          className={cn(
            'text-[24px] font-semibold leading-[30px] tracking-[-0.01em] text-ink-1',
            !compact && 'md:text-section md:leading-[44px] md:tracking-[-0.02em]',
          )}
        >
          Saved photos
        </Heading>
        <p className="text-body text-ink-2">Fixed copies you saved. We never keep the originals.</p>
      </div>
      {!loggedIn ? (
        <Empty title="Log in to see your saved photos" body="Saved photos stay in your account until you delete them.">
          <Button asChild size="tall">
            <Link href="/login">Log in</Link>
          </Button>
          <Button asChild size="tall" variant="secondary">
            <Link href="/signup">Create an account</Link>
          </Button>
        </Empty>
      ) : items.length === 0 ? (
        <Empty title="No saved photos yet" body="Fix a photo, then choose Save to your account to keep a copy here.">
          <Button asChild size="tall">
            <Link href="/check">Fix a photo</Link>
          </Button>
        </Empty>
      ) : (
        <ul
          className={cn(
            'mt-6 grid grid-cols-2 gap-x-3 gap-y-5',
            !compact && 'sm:grid-cols-3 md:mt-10 md:gap-x-6 md:gap-y-8 lg:grid-cols-4 xl:grid-cols-5',
          )}
        >
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => onOpen(item)}
                className="group flex w-full flex-col gap-2 rounded-xl text-left outline-none focus-visible:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--brand)]"
              >
                <span className="block w-full rounded-xl transition-[translate,box-shadow] duration-[var(--dur-menu)] ease-[var(--ease)] group-hover:-translate-y-0.5 group-hover:shadow-[0_0_0_2px_var(--brand)] group-active:translate-y-0">
                  <SavedPicture item={item} tile />
                </span>
                <span className="flex flex-col">
                  <span className="truncate text-body text-ink-1">{savedName(item)}</span>
                  <span className="tabular text-small text-ink-3">Saved {day.format(item.savedAt)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {ACCOUNT_PREVIEW && loggedIn ? (
        <p className="mt-10 text-small text-ink-3 md:mt-12">In this preview, saved photos stay in this browser.</p>
      ) : null}
    </div>
  )
}

function Empty({ title, body, children }: { title: string; body: string; children: React.ReactNode }) {
  const compact = React.useContext(CompactContext)
  return (
    <div
      className={cn(
        'mt-6 flex flex-col items-start rounded-2xl bg-raised px-6 py-10',
        !compact && 'md:mt-10 md:items-center md:px-10 md:py-20 md:text-center',
      )}
    >
      <p className="text-lead font-medium text-ink-1">{title}</p>
      <p className="mt-1 max-w-[30rem] text-body text-ink-2">{body}</p>
      <div className={cn('mt-6 flex w-full flex-col gap-2', !compact && 'md:w-auto md:flex-row')}>{children}</div>
    </div>
  )
}

/*
  One saved photo, opened: the picture, then Download (the one primary action) and Share where the
  device can share files. Delete sits apart as a quiet action and asks first.
*/
export function SavedViewer({ item, onClose }: { item: SavedPhoto | null; onClose: () => void }) {
  const [shown, setShown] = React.useState<SavedPhoto | null>(item)
  const [asking, setAsking] = React.useState(false)
  // keep the last photo while the sheet closes, so it doesn't empty mid-animation
  React.useEffect(() => {
    if (item) setShown(item)
  }, [item])
  return (
    <>
      <ResponsiveSheet
        open={!!item}
        onOpenChange={(o) => !o && onClose()}
        title={shown ? savedName(shown) : ''}
        description={shown ? `Fixed copy, saved ${when.format(shown.savedAt)}` : undefined}
        width={560}
      >
        {shown ? <ViewerBody item={shown} onDelete={() => setAsking(true)} /> : null}
      </ResponsiveSheet>
      <Confirm
        open={asking}
        onOpenChange={setAsking}
        title="Delete this photo?"
        description="It’s removed from your account. This can’t be undone."
        action="Delete photo"
        onAction={async () => {
          if (!shown) return
          await deleteSaved(shown.id)
          onClose()
          toast('Photo deleted')
        }}
      />
    </>
  )
}

export function ViewerBody({ item, onDelete }: { item: SavedPhoto; onDelete?: () => void }) {
  const url = useSavedUrl(item)
  const [canShare, setCanShare] = React.useState(false)
  React.useEffect(() => {
    let alive = true
    savedFile(item)
      .then((blob) => {
        if (!alive || !blob) return
        setCanShare(!!navigator.canShare?.({ files: [new File([blob], 'fixed-photo.jpg', { type: blob.type })] }))
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [item])
  const name = item.sample === 'pass' || item.sample === 'porch' ? 'fixed-photo.webp' : 'fixed-photo.jpg'
  async function share() {
    try {
      const blob = await savedFile(item)
      if (!blob) return
      await navigator.share({ files: [new File([blob], name, { type: blob.type })] })
    } catch (e) {
      if (!(e instanceof DOMException && e.name === 'AbortError')) toast('Couldn’t share. Download the copy instead.')
    }
  }
  const drawn = item.sample === 'screenshot'
  return (
    <div className="flex flex-col">
      {/* held to a height, so on a phone the sheet keeps its buttons on screen */}
      <div
        className="mx-auto w-full [--tall:40dvh] md:[--tall:48dvh]"
        style={{ maxWidth: `calc(var(--tall) * ${drawn ? 0.8 : ratio(item.aspect)})` }}
      >
        <SavedPicture item={item} />
      </div>
      {/* stacked on a phone, so the buttons keep their height there and share the row from sm up */}
      <div className="mt-6 flex flex-col gap-2 sm:flex-row">
        {url ? (
          <Button asChild size="tall" className="sm:flex-1">
            <a href={url} download={name}>
              <Download strokeWidth={1.5} /> Download
            </a>
          </Button>
        ) : (
          // the drawn sample screenshot has no file of its own
          <Button size="tall" className="sm:flex-1" onClick={() => toast('Fixed screenshot ready to share')}>
            <Download strokeWidth={1.5} /> Download
          </Button>
        )}
        {canShare ? (
          <Button size="tall" variant="secondary" className="sm:flex-1" onClick={share}>
            <Share2 strokeWidth={1.5} /> Share
          </Button>
        ) : null}
      </div>
      <Button variant="ghost" size="tall" className="mt-2 w-full text-danger-ink hover:text-danger-ink" onClick={onDelete}>
        <Trash2 strokeWidth={1.5} /> Delete from your account
      </Button>
    </div>
  )
}
