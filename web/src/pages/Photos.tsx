import * as React from 'react'
import { Link } from 'wouter'
import { AccountMenu } from '@/components/account/account-menu'
import { AppHeader } from '@/components/account/app-header'
import { SavedScreen, SavedViewer } from '@/components/account/saved'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { Button } from '@/components/ui/button'
import { useSaved, useSession, type SavedPhoto } from '@/lib/account'
import { useMedia } from '@/lib/use-media'

/* #/photos: the fixed copies saved to the account. */
export default function Photos() {
  // a new page opens at its top, wherever the last one was scrolled to
  React.useLayoutEffect(() => {
    window.scrollTo({ top: 0 })
  }, [])
  const session = useSession()
  const items = useSaved()
  const [open, setOpen] = React.useState<SavedPhoto | null>(null)
  const desktop = useMedia('(min-width: 768px)', true)
  return (
    <div className="flex min-h-dvh flex-col bg-page">
      <AppHeader
        right={
          <>
            {/* logged out: "Log in" before the button (a phone has the page's own right under this bar); logged
                in: the account circle after it */}
            {session ? null : <AccountMenu className="max-md:hidden" />}
            <Button asChild size="sm" className="px-3 md:px-4">
              <Link href="/check">Fix a photo</Link>
            </Button>
            {session ? <AccountMenu /> : null}
          </>
        }
      />
      <main className="mx-auto w-full max-w-[1344px] flex-1 px-4 pb-16 pt-6 md:px-12 md:pt-12">
        <CompactContext.Provider value={!desktop}>
          <PageHeadingContext.Provider value={true}>
            <SavedScreen items={items} loggedIn={!!session} onOpen={setOpen} />
          </PageHeadingContext.Provider>
        </CompactContext.Provider>
      </main>
      <SavedViewer item={open} onClose={() => setOpen(null)} />
    </div>
  )
}
