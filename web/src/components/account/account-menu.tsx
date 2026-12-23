import type { ComponentType, ReactNode } from 'react'
import { DropdownMenu } from 'radix-ui'
import { Images, LogOut, Settings } from 'lucide-react'
import { toast } from '@/lib/toast'
import { Link } from 'wouter'
import { Button } from '@/components/ui/button'
import { navigate } from '@/lib/hash-location'
import { logOut, useSession } from '@/lib/account'
import { cn } from '@/lib/utils'

/*
  The account control in a header. Logged out it is a quiet "Log in" button, the pair of the header's
  main one (or nothing, where the header should stay quiet); logged in it is the address's first letter
  in a circle, opening a menu (Radix DropdownMenu, so arrows, typeahead and Escape work): Saved photos,
  Settings, Log out.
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
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        aria-label={`Account, ${session.email}`}
        className={cn(
          // the circle is 8 px smaller than its button: at the end of a row it still ends where the row does
          'grid size-11 shrink-0 place-items-center rounded-full outline-none last:-mr-1 [&:focus-visible>span]:shadow-[0_0_0_2px_var(--page),0_0_0_4px_var(--focus)]',
          className,
        )}
      >
        <span
          aria-hidden
          className="grid size-9 place-items-center rounded-full bg-raised text-body font-semibold text-ink-1 shadow-[inset_0_0_0_1px_var(--hairline-strong)] transition-colors duration-[var(--dur-press)] hover:bg-sunken"
        >
          {session.email.slice(0, 1).toUpperCase()}
        </span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={6}
          className="z-50 w-64 rounded-xl bg-surface p-1.5 shadow-[var(--shadow-float),0_0_0_1px_var(--hairline)] data-[state=open]:animate-[sheet-up_200ms_var(--ease)]"
        >
          <DropdownMenu.Label className="truncate px-3 pb-2 pt-1.5 text-small text-ink-3">{session.email}</DropdownMenu.Label>
          <Item icon={Images} onSelect={() => navigate('/photos')}>
            Saved photos
          </Item>
          <Item icon={Settings} onSelect={() => navigate('/settings')}>
            Settings
          </Item>
          <DropdownMenu.Separator className="mx-1.5 my-1.5 h-px bg-hairline" />
          <Item
            icon={LogOut}
            onSelect={() => {
              logOut()
              toast('Logged out')
            }}
          >
            Log out
          </Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

function Item({
  icon: Icon,
  onSelect,
  children,
}: {
  icon: ComponentType<{ className?: string; strokeWidth?: number }>
  onSelect: () => void
  children: ReactNode
}) {
  return (
    <DropdownMenu.Item
      onSelect={onSelect}
      className="flex h-11 cursor-pointer select-none items-center gap-3 rounded-lg px-3 text-body text-ink-1 outline-none data-[highlighted]:bg-raised"
    >
      <Icon className="size-[18px] text-ink-3" strokeWidth={1.5} />
      {children}
    </DropdownMenu.Item>
  )
}
