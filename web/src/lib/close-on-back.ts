import * as React from 'react'

type Watcher = { onclose: (() => void) | null; destroy: () => void } // too new for TypeScript's own list

/*
  A phone's Back closes what is open over the page before it leaves the page. The browser gives it to the newest of
  these watchers (Chrome and Firefox on Android), so nothing is put into the history and `stay` (leave.ts) never hears
  of it. An iPhone has no such Back: a swipe there still goes to the page before, and closes an open sheet on the way
  (ui/sheet.tsx).
*/
export function closeOnBack(close: () => void) {
  const { CloseWatcher } = globalThis as { CloseWatcher?: new () => Watcher }
  if (!CloseWatcher) return
  let watcher: Watcher
  const watch = () => {
    watcher = new CloseWatcher()
    watcher.onclose = () => {
      watch() // each hears one Back, and what is busy stays open
      close()
    }
  }
  watch()
  return () => watcher.destroy()
}

export function useCloseOnBack(open: boolean, close: () => void) {
  const latest = React.useRef(close)
  React.useEffect(() => void (latest.current = close))
  React.useEffect(() => (open ? closeOnBack(() => latest.current()) : undefined), [open])
}
