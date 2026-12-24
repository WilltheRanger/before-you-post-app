import * as React from 'react'
import { Link, useSearch } from 'wouter'
import { toast } from '@/lib/toast'
import { X } from 'lucide-react'
import { AppHeader } from '@/components/account/app-header'
import { AccountsOff, useAccountsOff } from '@/components/account/accounts-off'
import { AuthLayout, useAuthFlow, type AuthMode } from '@/components/account/auth'
import { AccountSplit } from '@/components/account/split'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { Button } from '@/components/ui/button'
import { useSession } from '@/lib/account'
import { navigate } from '@/lib/hash-location'
import { useMedia } from '@/lib/use-media'

// where a finished log in may go back to; anything else lands on the saved photos
const NEXT = ['/photos', '/settings', '/check']

/* #/login and #/signup: the same flow, opened on logging in or on making an account. */
export default function Login({ mode }: { mode: AuthMode }) {
  // a new page opens at its top, wherever the last one was scrolled to
  React.useLayoutEffect(() => {
    window.scrollTo({ top: 0 })
  }, [])
  const asked = new URLSearchParams(useSearch()).get('next') ?? ''
  const next = NEXT.includes(asked) ? asked : '/photos'
  const query = next === '/photos' ? '' : `?next=${next}`
  const session = useSession()
  const finished = React.useRef(false)
  const desktop = useMedia('(min-width: 1024px)', true)
  const off = useAccountsOff()
  const flow = useAuthFlow({
    mode,
    onDone: (_email, created) => {
      finished.current = true
      toast(created ? 'Account created' : 'Logged in')
      navigate(next, { replace: true })
    },
  })

  // already logged in: nothing to do here. A log in that is just ending on this page says so first
  React.useEffect(() => {
    if (session && !flow.busy && !finished.current) navigate(next, { replace: true })
  }, [session, next, flow.busy])

  return (
    <div className="isolate flex min-h-dvh flex-col overflow-x-clip bg-page">
      <AppHeader
        bleed={desktop}
        right={
          <Button asChild variant="ghost" size="sm" className="-mr-3 px-3">
            <Link href="/">
              <X strokeWidth={1.5} /> Close
            </Link>
          </Button>
        }
      />
      <main className="flex flex-1 flex-col">
        <CompactContext.Provider value={!desktop}>
          <PageHeadingContext.Provider value={true}>
            <AccountSplit>
              {off ? (
                <AccountsOff />
              ) : (
                <AuthLayout
                  flow={flow}
                  switcher={
                    flow.step !== 'email' ? null : mode === 'login' ? (
                      <>
                        New here? <Other href={`/signup${query}`}>Create an account</Other>
                      </>
                    ) : (
                      <>
                        Have an account? <Other href={`/login${query}`}>Log in</Other>
                      </>
                    )
                  }
                />
              )}
            </AccountSplit>
          </PageHeadingContext.Provider>
        </CompactContext.Provider>
      </main>
    </div>
  )
}

/* The other form takes this one's place in the history: Back leaves the page, on every step. */
function Other(props: { href: string; children: React.ReactNode }) {
  return (
    <Link
      replace
      {...props}
      className="text-brand-ink underline decoration-[color-mix(in_oklab,var(--brand-ink),transparent_60%)] underline-offset-4 hover:decoration-current"
    />
  )
}
