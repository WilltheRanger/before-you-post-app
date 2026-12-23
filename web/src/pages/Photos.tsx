import * as React from 'react'
import { Link, useSearch } from 'wouter'
import { AccountMenu } from '@/components/account/account-menu'
import { AccountsOff, useAccountsOff } from '@/components/account/accounts-off'
import { AppHeader } from '@/components/account/app-header'
import { SavedNone, SavedScreen, SavedViewer } from '@/components/account/saved'
import { AccountSplit } from '@/components/account/split'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { Button } from '@/components/ui/button'
import { useSaved, useSession, type SavedPhoto } from '@/lib/account'
import { closePhoto, openPhoto } from '@/lib/photo-address'
import { useMedia } from '@/lib/use-media'

/* #/photos: the fixed copies saved to the account. */
export default function Photos() {
  // a new page opens at its top, wherever the last one was scrolled to
  React.useLayoutEffect(() => {
    window.scrollTo({ top: 0 })
  }, [])
  const session = useSession()
  const off = useAccountsOff(!session)
  const items = useSaved()
  // looked up each time, so a photo that is deleted, here or in another tab, closes
  const openId = new URLSearchParams(useSearch()).get('photo')
  const open = items.find((i) => i.id === openId) ?? null
  React.useEffect(() => {
    if (openId && !open) closePhoto()
  }, [openId, open])
  const setOpen = (item: SavedPhoto) => openPhoto(item.id, !!open)
  const desktop = useMedia('(min-width: 1024px)', true)
  const any = !!session && items.length > 0
  return (
    <CompactContext.Provider value={!desktop}>
      <PageHeadingContext.Provider value={true}>
        <div className="flex min-h-dvh flex-col bg-page">
          <AppHeader
            bleed={!any && desktop}
            right={
              <>
                {/* one main button on the page: with nothing to show, it is the one under the words */}
                {any || (!session && !off) ? (
                  <Button asChild size="sm" variant={any ? 'primary' : 'secondary'} className="px-3 max-[379px]:px-2 md:px-4">
                    <Link href="/check">Fix a photo</Link>
                  </Button>
                ) : null}
                {session ? <AccountMenu /> : null}
              </>
            }
          />
          {any ? (
            <main className="mx-auto w-full max-w-[1344px] flex-1 px-4 pb-16 pt-6 md:px-12 lg:pt-12">
              <SavedScreen items={items} onOpen={setOpen} />
            </main>
          ) : (
            <main className="flex flex-1 flex-col">
              <AccountSplit>
                {off ? <AccountsOff /> : <SavedNone loggedIn={!!session} />}
              </AccountSplit>
            </main>
          )}
          <SavedViewer items={items} item={open} onOpen={setOpen} onClose={closePhoto} />
        </div>
      </PageHeadingContext.Provider>
    </CompactContext.Provider>
  )
}
