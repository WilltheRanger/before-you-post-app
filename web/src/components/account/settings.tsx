import * as React from 'react'
import { RadioGroup } from 'radix-ui'
import { ChevronRight } from 'lucide-react'
import { toast } from '@/lib/toast'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { Confirm } from '@/components/ui/confirm'
import { Switch } from '@/components/ui/switch'
import { PrivacyLevel, type Level } from '@/components/product/privacy-level'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { PageTitle } from '@/components/account/page-title'
import { SavedPicture } from '@/components/account/saved'
import { LoginError } from '@/lib/login'
import { ACCOUNT_PREVIEW, deleteAccount, deleteAllSaved, logOut, type SavedPhoto, type Session } from '@/lib/account'
import { getSample } from '@/lib/samples'
import { THEMES, type Theme } from '@/lib/theme'
import { cn } from '@/lib/utils'

/*
  Settings, in groups like a phone's, each a white card of rows under a plain heading: the account, then what
  belongs to this device and works without one (screen security, the level new photos start on, the theme).
  Deleting sits in its own card at the end, and asks first. The saved photos are shown rather than counted, and
  "Keep originals off screen" has a close-up of what a screenshot would catch, which changes with the switch.
*/
export type SettingsState = {
  session: Session
  saved: SavedPhoto[]
  /** the screens board draws a made-up account: Log out and the deletes there leave the real one alone */
  board?: boolean
  screenSecurity: boolean
  setScreenSecurity: (on: boolean) => void
  level: Level
  setLevel: (level: Level) => void
  theme: Theme
  setTheme: (theme: Theme, from?: { x: number; y: number }) => void
}

export function SettingsScreen(s: SettingsState) {
  const compact = React.useContext(CompactContext)
  const Sub = React.useContext(PageHeadingContext) ? 'h2' : 'h3'
  const [asking, setAsking] = React.useState<'photos' | 'account' | null>(null)
  const ids = React.useId()
  const count = s.saved.length
  // the question keeps its number while it closes: the list is empty by then
  const asked = React.useRef(count)
  if (count) asked.current = count
  return (
    <div className={cn('flex flex-col gap-8', !compact && 'grid grid-cols-3 gap-12')}>
      <PageTitle title="Settings" lead="Your account, and how photos are shown and fixed" />

      <div className={cn('flex flex-col gap-8', !compact && 'col-span-2 max-w-[720px]')}>
        <Group id={`${ids}-account`} title="Account" Sub={Sub}>
          {s.session ? (
            <Card>
              <Row>
                <span className="text-body text-ink-1">Email</span>
                <span className="min-w-0 truncate text-body text-ink-2">{s.session.email}</span>
              </Row>
              <Row asChild>
                <Link href="/photos" className="hover:bg-raised">
                  <span className="text-body text-ink-1">Saved photos</span>
                  <span className="flex items-center gap-1.5">
                    {s.saved.slice(0, 3).map((item) => (
                      <span key={item.id} aria-hidden className="relative block h-10 w-8 overflow-hidden rounded-sm bg-slot">
                        <SavedPicture item={item} />
                        {item.sample === 'screenshot' ? <span className="absolute inset-0 rounded-sm shadow-[inset_0_0_0_1px_var(--hairline-strong)]" /> : null}
                      </span>
                    ))}
                    <span className="tabular ml-1.5 text-body text-ink-2">{count}</span>
                    <ChevronRight aria-hidden className="size-[18px] text-ink-3" strokeWidth={1.5} />
                  </span>
                </Link>
              </Row>
              <Row asChild>
                <button
                  type="button"
                  className="w-full text-left hover:bg-raised"
                  onClick={() => {
                    if (s.board) return
                    logOut()
                    toast('Logged out')
                  }}
                >
                  <span className="text-body text-ink-1">Log out</span>
                </button>
              </Row>
            </Card>
          ) : (
            <Card>
              <div className="flex flex-col gap-4 px-5 py-5">
                <p className="text-body text-ink-2">Log in to save fixed photos and come back to them later.</p>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Button asChild size="tall">
                    <Link href="/login?next=/settings" replace>
                      Log in
                    </Link>
                  </Button>
                  <Button asChild size="tall" variant="secondary">
                    <Link href="/signup?next=/settings" replace>
                      Create an account
                    </Link>
                  </Button>
                </div>
              </div>
            </Card>
          )}
        </Group>

        <Group id={`${ids}-device`} title="On this device" Sub={Sub}>
          <Card>
            <div className="@container">
              {/* the close-up stands beside the words, and under them in a narrow card */}
              <div className="flex gap-4 px-5 py-5 @max-xl:flex-wrap">
                <Caught fixed={s.screenSecurity} className="aspect-[7/4] w-[168px] @max-xl:order-last @max-xl:aspect-[3/1] @max-xl:w-full" />
                <label
                  htmlFor={`${ids}-guard`}
                  // Firefox lets a click go by when the hand slips 3 px, so pass it on here
                  onClick={(e) => {
                    e.preventDefault()
                    e.currentTarget.control?.click()
                  }}
                  className="flex min-w-0 flex-1 cursor-pointer select-none flex-col gap-1"
                >
                  <span id={`${ids}-guard-name`} className="text-body text-ink-1">
                    Keep originals off screen
                  </span>
                  <span id={`${ids}-guard-desc`} className="text-pretty text-small text-ink-2">
                    Your original shows only while you press and hold it, so a screenshot or a recording catches the fixed
                    copy. Browsers can’t block either one.
                  </span>
                </label>
                <Switch
                  id={`${ids}-guard`}
                  aria-labelledby={`${ids}-guard-name`}
                  aria-describedby={`${ids}-guard-desc`}
                  checked={s.screenSecurity}
                  onCheckedChange={s.setScreenSecurity}
                />
              </div>
            </div>
            <div className={cn('flex flex-col gap-4 px-5 py-4', !compact && 'flex-row items-center justify-between')}>
              <span className="flex flex-col gap-1">
                <span className="text-body text-ink-1">Privacy level for new photos</span>
                <span className="text-small text-ink-2">You can still change it for each photo</span>
              </span>
              <PrivacyLevel value={s.level} onChange={s.setLevel} className={cn('w-full', !compact && 'w-[264px] shrink-0')} />
            </div>
            <div className="flex items-center justify-between gap-4 px-5 py-3">
              <span id={`${ids}-theme`} className="text-body text-ink-1">
                Theme
              </span>
              <ThemePicker value={s.theme} onChange={s.setTheme} labelledBy={`${ids}-theme`} />
            </div>
          </Card>
        </Group>

        {s.session ? (
          <Group id={`${ids}-delete`} title="Delete" Sub={Sub}>
            <Card>
              <Row asChild>
                {/* tabIndex: Safari gives a button the focus only then, and the question gives it back */}
                <button type="button" tabIndex={0} className="w-full text-left hover:bg-raised disabled:pointer-events-none" disabled={!count} onClick={() => setAsking('photos')}>
                  <span className={cn('text-body', count ? 'text-danger-ink' : 'text-ink-3')}>Delete all saved photos</span>
                </button>
              </Row>
              <Row asChild>
                <button type="button" tabIndex={0} className="w-full text-left hover:bg-raised" onClick={() => setAsking('account')}>
                  <span className="text-body text-danger-ink">Delete account</span>
                </button>
              </Row>
            </Card>
          </Group>
        ) : null}

        <p className="text-small text-ink-3">
          {ACCOUNT_PREVIEW ? 'In this preview, your account and saved photos stay in this browser.' : 'Saved photos stay in this browser.'}
        </p>
      </div>

      <Confirm
        open={asking === 'photos'}
        onOpenChange={(o) => !o && setAsking(null)}
        title={`Delete ${asked.current === 1 ? 'your saved photo' : `all ${asked.current} saved photos`}?`}
        description={`${asked.current === 1 ? 'It’s' : 'They’re'} removed from your account. Copies you downloaded stay where you put them. This can’t be undone.`}
        action={asked.current === 1 ? 'Delete photo' : 'Delete photos'}
        onAction={async () => {
          if (s.board) return
          try {
            await deleteAllSaved()
            toast(asked.current === 1 ? 'Saved photo deleted' : 'Saved photos deleted')
          } catch (e) {
            toast(e instanceof LoginError ? e.message : 'We couldn’t delete these photos. Try again.')
          }
        }}
      />
      <Confirm
        open={asking === 'account'}
        onOpenChange={(o) => !o && setAsking(null)}
        title="Delete your account?"
        description="Your email and every saved photo are deleted. This can’t be undone."
        action="Delete account"
        onAction={async () => {
          if (s.board) return
          try {
            await deleteAccount()
            toast('Account deleted')
          } catch (e) {
            toast(e instanceof LoginError ? e.message : 'We couldn’t delete your account. Try again later.')
          }
        }}
      />
    </div>
  )
}

/* What a screenshot catches: the sign in the original, or the fixed copy's once originals stay off screen. */
function Caught({ fixed, className }: { fixed: boolean; className?: string }) {
  const { photo } = getSample('porch')
  return (
    <span aria-hidden className={cn('relative block shrink-0 overflow-hidden rounded-md bg-slot', className)}>
      {(['original', 'fixed'] as const).map((copy) => (
        <img
          key={copy}
          src={photo![copy]}
          alt=""
          draggable={false}
          // the sign: a window 46% of the photo wide, from its left edge
          className={cn(
            'absolute left-0 top-0 w-[217%] max-w-none -translate-y-[17%] select-none',
            copy === 'fixed' && 'transition-[clip-path] duration-[560ms] ease-[var(--ease)]',
          )}
          style={copy === 'fixed' ? { clipPath: `inset(0 ${fixed ? 0 : 100}% 0 0)` } : undefined}
        />
      ))}
    </span>
  )
}

function Group({
  id,
  title,
  Sub,
  children,
}: {
  id: string
  title: string
  Sub: 'h2' | 'h3'
  children: React.ReactNode
}) {
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <Sub id={id} className="text-lead font-semibold text-ink-1">
        {title}
      </Sub>
      {children}
    </section>
  )
}

function Card({ children }: { children: React.ReactNode }) {
  return (
    <div className="divide-y divide-[var(--hairline)] overflow-hidden rounded-2xl bg-surface shadow-[0_0_0_1px_var(--hairline)]">
      {children}
    </div>
  )
}

/* One row of a card: the name on the left, its value or control on the right. The card cuts off what is outside it,
   so the ring of a focused row is inside the row. */
function Row({ children, asChild = false }: { children: React.ReactNode; asChild?: boolean }) {
  const cls =
    'flex min-h-14 items-center justify-between gap-4 px-5 py-3 transition-colors duration-[var(--dur-press)] focus-visible:rounded-xl focus-visible:-outline-offset-4!'
  if (asChild && React.isValidElement<{ className?: string }>(children))
    return React.cloneElement(children, { className: cn(cls, children.props.className) })
  return <div className={cls}>{children}</div>
}

/* Light or dark, as in the footer, on the page's own pill track. */
function ThemePicker({
  value,
  onChange,
  labelledBy,
}: {
  value: Theme
  onChange: (theme: Theme, from?: { x: number; y: number }) => void
  labelledBy: string
}) {
  const last = React.useRef<{ x: number; y: number } | undefined>(undefined)
  return (
    <RadioGroup.Root
      value={value}
      onValueChange={(v) => {
        onChange(v as Theme, last.current)
        last.current = undefined
      }}
      onPointerDown={(e) => (last.current = { x: e.clientX, y: e.clientY })}
      aria-labelledby={labelledBy}
      className="inline-flex shrink-0 rounded-full bg-pill-track p-[3px]"
    >
      {THEMES.map((t) => (
        <RadioGroup.Item
          key={t}
          value={t}
          className={
            'h-9 rounded-full px-4 text-[15px] font-medium text-ink-3 outline-none transition-[color,background-color,box-shadow] duration-[var(--dur-press)] ease-[var(--ease)] ' +
            'hover:text-ink-2 focus-visible:shadow-[0_0_0_2px_var(--focus)] data-[state=checked]:bg-surface data-[state=checked]:text-ink-1 data-[state=checked]:shadow-[0_1px_2px_rgb(10_37_64/0.12),0_2px_8px_-2px_rgb(10_37_64/0.18)] focus-visible:data-[state=checked]:shadow-[0_0_0_2px_var(--focus)]'
          }
        >
          {t === 'light' ? 'Light' : 'Dark'}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  )
}
