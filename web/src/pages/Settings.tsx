import * as React from 'react'
import { Link } from 'wouter'
import { AccountMenu } from '@/components/account/account-menu'
import { AppHeader } from '@/components/account/app-header'
import { SettingsScreen } from '@/components/account/settings'
import { CompactContext, PageHeadingContext } from '@/components/product/layout-context'
import { Button } from '@/components/ui/button'
import { useSaved, useSession } from '@/lib/account'
import { setPrefs, usePrefs } from '@/lib/preferences'
import { useTheme } from '@/lib/theme'
import { useMedia } from '@/lib/use-media'

/* #/settings: the account, screen security, the level new photos start on, and the theme. */
export default function Settings() {
  // a new page opens at its top, wherever the last one was scrolled to
  React.useLayoutEffect(() => {
    window.scrollTo({ top: 0 })
  }, [])
  const session = useSession()
  const saved = useSaved()
  const prefs = usePrefs()
  const [theme, setTheme] = useTheme()
  const desktop = useMedia('(min-width: 1024px)', true)
  return (
    <div className="flex min-h-dvh flex-col bg-page">
      <AppHeader
        right={
          <>
            {session ? null : <AccountMenu className="max-md:hidden" />}
            <Button asChild size="sm" className="px-3 max-[379px]:px-2 md:px-4">
              <Link href="/check">Fix a photo</Link>
            </Button>
            {session ? <AccountMenu /> : null}
          </>
        }
      />
      <main className="mx-auto w-full max-w-[1344px] flex-1 px-4 pb-16 pt-6 md:px-12 lg:pt-12">
        <CompactContext.Provider value={!desktop}>
          <PageHeadingContext.Provider value={true}>
            <SettingsScreen
              session={session}
              saved={saved}
              screenSecurity={prefs.screenSecurity}
              setScreenSecurity={(on) => setPrefs({ screenSecurity: on })}
              level={prefs.level}
              setLevel={(level) => setPrefs({ level })}
              theme={theme}
              setTheme={setTheme}
            />
          </PageHeadingContext.Provider>
        </CompactContext.Provider>
      </main>
    </div>
  )
}
