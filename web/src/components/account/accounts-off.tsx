import * as React from 'react'
import { Link } from 'wouter'
import { PageTitle } from '@/components/account/page-title'
import { Button } from '@/components/ui/button'
import { ACCOUNT_PREVIEW } from '@/lib/account'
import { toHeading } from '@/lib/heading'
import { capabilities } from '@/lib/server'

/* Whether the server says that it has no accounts. Asked when the page opens, so nobody types an address for
   nothing; a server that sleeps takes a while to answer, and until then the page is as always. */
export function useAccountsOff(needed = true) {
  const [off, setOff] = React.useState(false)
  React.useEffect(() => {
    if (ACCOUNT_PREVIEW || !needed) return
    let here = true
    capabilities().then(
      (can) => here && setOff(!can.accounts),
      () => {},
    )
    return () => void (here = false)
  }, [needed])
  React.useEffect(() => {
    if (off) toHeading()
  }, [off])
  return off && needed
}

/* In the place of a form that can't work. */
export function AccountsOff() {
  return (
    <>
      <PageTitle title="Accounts aren’t switched on yet" lead="You can still fix photos without one" />
      <Button asChild size="tall" className="mt-8 w-full">
        <Link href="/check">Fix a photo</Link>
      </Button>
    </>
  )
}
