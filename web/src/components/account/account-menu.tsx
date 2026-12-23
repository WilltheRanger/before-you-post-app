import * as React from 'react'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { useSession } from '@/lib/account'
import { toast } from '@/lib/toast'
import { cn } from '@/lib/utils'
import type { AccountList } from '@/components/account/account-list'

/*
  The account control in a header. Logged out it is a quiet "Log in" button, the pair of the header's
  main one (or nothing, where the header should stay quiet); logged in it is the address's first letter
  in a circle, opening a menu (account-list.tsx): Saved photos, Settings, Log out.
*/
export function AccountMenu({
  loggedOut = 'button',
  className,
}: {
  loggedOut?: 'button' | 'none'
  className?: string
}) {
  const session = useSession()
  if (!session)
    return loggedOut === 'button' ? (
      // see-through, so it sits as well on the nav's glass as on paper
      <Button asChild variant="secondary" size="sm" className={cn('bg-transparent px-3 md:px-4', className)}>
        <Link href="/login">Log in</Link>
      </Button>
    ) : null
  return <Account email={session.email} className={className} />
}

const load = () => import('@/components/account/account-list')

/* The circle is part of the page; the menu's code comes after it, and takes its place when it is first pressed. */
function Account({ email, className }: { email: string; className?: string }) {
  const circle = React.useRef<HTMLButtonElement>(null)
  const [opened, setOpened] = React.useState<{ List: typeof AccountList; byKey: boolean }>()
  React.useEffect(() => {
    if (circle.current?.offsetWidth) load().catch(() => {}) // a phone's first page doesn't show it
  }, [])
  if (opened) return <opened.List email={email} className={className} byKey={opened.byKey} />
  const open = (byKey: boolean) =>
    void load().then(
      (m) => setOpened({ List: m.AccountList, byKey }),
      () => toast('The menu didn’t open. Check your connection, or reload the page.'),
    )
  return (
    <Circle
      ref={circle}
      email={email}
      className={className}
      aria-haspopup="menu"
      aria-expanded={false}
      onClick={(e) => open(!e.detail)}
      onKeyDown={(e) => {
        if (e.key !== 'ArrowDown') return
        e.preventDefault()
        open(true)
      }}
    />
  )
}

export function Circle({ email, className, ...props }: { email: string } & React.ComponentProps<'button'>) {
  return (
    <button
      type="button"
      aria-label={`Account, ${email}`}
      className={cn(
        // the circle is 8 px smaller than its button: at the end of a row it still ends where the row does
        'grid size-11 shrink-0 place-items-center rounded-full outline-none last:-mr-1 [&:focus-visible>span]:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--focus)]',
        className,
      )}
      {...props}
    >
      <span
        aria-hidden
        className="grid size-9 place-items-center rounded-full bg-raised text-body font-semibold text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)] transition-colors duration-[var(--dur-press)] hover:bg-sunken"
      >
        {email.slice(0, 1).toUpperCase()}
      </span>
    </button>
  )
}
