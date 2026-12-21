import * as React from 'react'
import { RadioGroup } from 'radix-ui'
import { ChevronRight } from 'lucide-react'
import { toast } from 'sonner'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { Confirm } from '@/components/ui/confirm'
import { Switch } from '@/components/ui/switch'
import { PrivacyLevel, type Level } from '@/components/product/privacy-level'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { ACCOUNT_PREVIEW, deleteAccount, deleteAllSaved, logOut, type SavedPhoto, type Session } from '@/lib/account'
import { THEMES, type Theme } from '@/lib/theme'
import { cn } from '@/lib/utils'

/*
  Settings, in groups like a phone's: the account, screen security (the screenshot and recording
  block), the level new photos start on, and the theme. Screen security, the level and the theme
  belong to this device and work without an account. Each group is a white card of rows under a
  plain heading; deleting sits in its own card at the end, and asks first.
*/
export type SettingsState = {
  session: Session
  saved: SavedPhoto[]
  screenSecurity: boolean
  setScreenSecurity: (on: boolean) => void
  level: Level
  setLevel: (level: Level) => void
  theme: Theme
  setTheme: (theme: Theme, from?: { x: number; y: number }) => void
}

export function SettingsScreen(s: SettingsState) {
  const compact = React.useContext(CompactContext)
  const Heading = React.useContext(PageHeadingContext) ? 'h1' : 'h2'
  const Sub = Heading === 'h1' ? 'h2' : 'h3'
  const [asking, setAsking] = React.useState<'photos' | 'account' | null>(null)
  const ids = React.useId()
  const count = s.saved.length
  return (
    <div className={cn('flex flex-col gap-10', !compact && 'lg:grid lg:grid-cols-3 lg:gap-12')}>
      <div className="flex flex-col gap-2">
        <Heading
          className={cn(
            'text-[24px] font-semibold leading-[30px] tracking-[-0.01em] text-ink-1',
            !compact && 'md:text-section md:leading-[44px] md:tracking-[-0.02em]',
          )}
        >
          Settings
        </Heading>
        <p className="text-body text-ink-2">Your account, and how this device shows and fixes photos</p>
      </div>

      <div className={cn('flex flex-col gap-10', !compact && 'lg:col-span-2 lg:max-w-[720px]')}>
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
                  <span className="flex items-center gap-1 text-body text-ink-2">
                    <span className="tabular">{count}</span>
                    <ChevronRight aria-hidden className="size-[18px] text-ink-3" strokeWidth={1.5} />
                  </span>
                </Link>
              </Row>
              <Row asChild>
                <button
                  type="button"
                  className="w-full text-left hover:bg-raised"
                  onClick={() => {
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
                    <Link href="/login?next=/settings">Log in</Link>
                  </Button>
                  <Button asChild size="tall" variant="secondary">
                    <Link href="/signup?next=/settings">Create an account</Link>
                  </Button>
                </div>
              </div>
            </Card>
          )}
        </Group>

        <Group
          id={`${ids}-screen`}
          title="Screen security"
          Sub={Sub}
          note="Browsers can’t block screenshots or screen recordings, or tell a page when one starts, so this keeps the original off screen instead."
        >
          <Card>
            <div className="flex items-start justify-between gap-4 px-5 py-4">
              <label htmlFor={`${ids}-guard`} className="flex cursor-pointer flex-col gap-1">
                <span id={`${ids}-guard-name`} className="text-body text-ink-1">
                  Keep originals off screen
                </span>
                <span id={`${ids}-guard-desc`} className="text-small text-ink-2">
                  Your original shows only while you press and hold it. Screenshots and screen recordings catch the
                  fixed copy instead.
                </span>
              </label>
              <Switch
                id={`${ids}-guard`}
                className="mt-0.5"
                aria-labelledby={`${ids}-guard-name`}
                aria-describedby={`${ids}-guard-desc`}
                checked={s.screenSecurity}
                onCheckedChange={s.setScreenSecurity}
              />
            </div>
          </Card>
        </Group>

        <Group id={`${ids}-fixing`} title="Fixing" Sub={Sub}>
          <Card>
            <div className={cn('flex flex-col gap-4 px-5 py-4', !compact && 'sm:flex-row sm:items-center sm:justify-between')}>
              <span className="flex flex-col gap-1">
                <span className="text-body text-ink-1">Privacy level for new photos</span>
                <span className="text-small text-ink-2">You can still change it for each photo</span>
              </span>
              <PrivacyLevel value={s.level} onChange={s.setLevel} className={cn('w-full', !compact && 'sm:w-[264px] sm:shrink-0')} />
            </div>
          </Card>
        </Group>

        <Group id={`${ids}-look`} title="Appearance" Sub={Sub}>
          <Card>
            <div className="flex items-center justify-between gap-4 px-5 py-4">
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
                <button type="button" className="w-full text-left hover:bg-raised disabled:pointer-events-none" disabled={!count} onClick={() => setAsking('photos')}>
                  <span className={cn('text-body', count ? 'text-danger-ink' : 'text-ink-3')}>Delete all saved photos</span>
                </button>
              </Row>
              <Row asChild>
                <button type="button" className="w-full text-left hover:bg-raised" onClick={() => setAsking('account')}>
                  <span className="text-body text-danger-ink">Delete account</span>
                </button>
              </Row>
            </Card>
          </Group>
        ) : null}

        {ACCOUNT_PREVIEW ? <p className="text-small text-ink-3">In this preview, your account and saved photos stay in this browser.</p> : null}
      </div>

      <Confirm
        open={asking === 'photos'}
        onOpenChange={(o) => !o && setAsking(null)}
        title={`Delete ${count === 1 ? 'your saved photo' : `all ${count} saved photos`}?`}
        description="They’re removed from your account. Copies you downloaded stay where you put them. This can’t be undone."
        action="Delete photos"
        onAction={async () => {
          await deleteAllSaved()
          toast('Saved photos deleted')
        }}
      />
      <Confirm
        open={asking === 'account'}
        onOpenChange={(o) => !o && setAsking(null)}
        title="Delete your account?"
        description="Your email and every saved photo are deleted. This can’t be undone."
        action="Delete account"
        onAction={async () => {
          await deleteAccount()
          toast('Account deleted')
        }}
      />
    </div>
  )
}

function Group({
  id,
  title,
  note,
  Sub,
  children,
}: {
  id: string
  title: string
  note?: string
  Sub: 'h2' | 'h3'
  children: React.ReactNode
}) {
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <Sub id={id} className="text-lead font-semibold text-ink-1">
        {title}
      </Sub>
      {children}
      {note ? <p className="text-small text-ink-3">{note}</p> : null}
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

/* One row of a card: the name on the left, its value or control on the right. */
function Row({ children, asChild = false }: { children: React.ReactNode; asChild?: boolean }) {
  const cls = 'flex min-h-14 items-center justify-between gap-4 px-5 py-3 transition-colors duration-[var(--dur-press)]'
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
            'hover:text-ink-2 focus-visible:shadow-[0_0_0_2px_var(--brand)] data-[state=checked]:bg-surface data-[state=checked]:text-ink-1 data-[state=checked]:shadow-[0_1px_2px_rgb(10_37_64/0.12),0_2px_8px_-2px_rgb(10_37_64/0.18)]'
          }
        >
          {t === 'light' ? 'Light' : 'Dark'}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  )
}
