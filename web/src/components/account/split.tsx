import * as React from 'react'
import { CompactContext } from '@/components/product/layout-context'
import { getSample } from '@/lib/samples'

const PHOTO = getSample('porch').photo!.fixed

/*
  The account pages with no photos of the person's own to show: log in, create an account, and saved photos while
  logged out. A fixed copy fills the window's left side, as the photo does on the check page, so from one page to
  the next only the words change. The words start at a set height rather than in the middle, so they stay put when
  the steps change length. On a phone the words come first and the photo takes what is left under them: the
  keyboard covers the photo and never the button, and a window with little left shows none.
*/
export function AccountSplit({ children }: { children: React.ReactNode }) {
  const compact = React.useContext(CompactContext)
  if (compact)
    return (
      <div className="flex flex-1 flex-col">
        <div className="mx-auto w-full max-w-[480px] px-4 pb-8 pt-8">{children}</div>
        <div className="relative min-h-0 flex-1">
          {/* as tall as the room there is, and nothing where that is under 140 px */}
          <img
            src={PHOTO}
            alt=""
            draggable={false}
            className="absolute inset-x-0 bottom-0 h-[clamp(0px,(100%-140px)*999,100%)] w-full select-none object-cover object-[10%_60%]"
          />
        </div>
      </div>
    )
  return (
    <div className="grid flex-1 grid-cols-[auto_minmax(0,1fr)]">
      <div className="sticky top-16 h-[calc(100dvh-64px)] w-[min(50vw,calc((100dvh-64px)*0.806))] self-start bg-slot">
        <img src={PHOTO} alt="" draggable={false} className="absolute inset-0 size-full select-none object-cover object-left" />
      </div>
      <div className="px-8 pb-12 pt-[clamp(40px,14vh,136px)]">
        <div className="mx-auto w-full max-w-[440px]">{children}</div>
      </div>
    </div>
  )
}
