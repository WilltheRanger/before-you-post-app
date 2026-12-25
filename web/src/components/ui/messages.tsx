import * as React from 'react'
import { listen, type News } from '@/lib/toast'

/* Where the short messages appear, once lib/toast.ts has loaded what shows them. */
export function Messages() {
  const [Toaster, setToaster] = React.useState<Extract<News, { Toaster: unknown }>['Toaster']>()
  const [words, setWords] = React.useState('')
  React.useEffect(
    () => listen((news) => ('words' in news ? setWords(news.words) : setToaster(() => news.Toaster))),
    [],
  )
  React.useEffect(() => {
    const t = window.setTimeout(setWords, 6000, '')
    return () => window.clearTimeout(t)
  }, [words])
  return (
    <>
      {Toaster ? <Toaster /> : null}
      {/* it couldn't be loaded: the same words, in the same place */}
      <p
        role="status"
        className={
          words
            ? 'fixed inset-x-4 bottom-[var(--above-label,var(--toast-bottom,16px))] z-55 text-balance rounded-xl bg-ink-1 p-4 text-body text-page min-[601px]:bottom-[var(--above-label,var(--toast-bottom,52px))] min-[601px]:left-6 min-[601px]:right-auto min-[601px]:w-max min-[601px]:max-w-[280px]'
            : 'sr-only'
        }
      >
        {words}
      </p>
    </>
  )
}
