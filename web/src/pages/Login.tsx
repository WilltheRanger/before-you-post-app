import * as React from 'react'
import { Link, useSearch } from 'wouter'
import { toast } from 'sonner'
import { X } from 'lucide-react'
import { AppHeader } from '@/components/account/app-header'
import { AuthLayout, useAuthFlow, type AuthMode } from '@/components/account/auth'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { StartBand } from '@/components/product/start-band'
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
  const desktop = useMedia('(min-width: 768px)', true)
  const flow = useAuthFlow({
    mode,
    onDone: (_email, created) => {
      finished.current = true
      toast(created ? 'Account created' : 'Logged in')
      navigate(next, { replace: true })
    },
  })

  // already logged in: nothing to do here
  React.useEffect(() => {
    if (session && !finished.current) navigate(next, { replace: true })
  }, [session, next])

  return (
    <div className="isolate flex min-h-dvh flex-col overflow-x-clip bg-page">
      <AppHeader
        onBand
        right={
          <Button asChild variant="ghost" size="sm" className="px-3 text-ink-1">
            <Link href="/">
              <X strokeWidth={1.5} /> Close
            </Link>
          </Button>
        }
      />
      <main className="flex flex-1 flex-col">
        <CompactContext.Provider value={!desktop}>
          <PageHeadingContext.Provider value={true}>
            <AuthLayout
              flow={flow}
              band={<StartBand gap={-40} />}
              switcher={
                flow.step === 'email' ? (
                  mode === 'login' ? (
                    <>
                      New here?{' '}
                      <Link href={`/signup${query}`} className="text-brand-ink underline decoration-[color-mix(in_oklab,var(--brand-ink),transparent_60%)] underline-offset-4 hover:decoration-current">
                        Create an account
                      </Link>
                    </>
                  ) : (
                    <>
                      Have an account?{' '}
                      <Link href={`/login${query}`} className="text-brand-ink underline decoration-[color-mix(in_oklab,var(--brand-ink),transparent_60%)] underline-offset-4 hover:decoration-current">
                        Log in
                      </Link>
                    </>
                  )
                ) : null
              }
            />
          </PageHeadingContext.Provider>
        </CompactContext.Provider>
      </main>
    </div>
  )
}
