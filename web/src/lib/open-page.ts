/*
  A page's code comes when the page is first opened. In a tab older than the newest version that file is gone, so
  the tab loads itself again, once, and gets the new one. When that didn't help, or there is no connection, the
  import fails and page-boundary.tsx says so.
*/
const KEY = 'byp-loaded-again'

export const openPage = <T>(load: () => Promise<T>): Promise<T> =>
  load().then(
    (page) => {
      mark(false)
      return page
    },
    (e: unknown) => {
      if (!navigator.onLine || !mark(true)) throw e
      location.reload()
      return new Promise<T>(() => {}) // "Opening…" stays up until the page is gone
    },
  )

/* False when it is marked already, or when this browser can't keep a mark: it mustn't go round in circles. */
function mark(on: boolean) {
  try {
    if (!on) sessionStorage.removeItem(KEY)
    else if (sessionStorage.getItem(KEY)) return false
    else sessionStorage.setItem(KEY, '1')
    return true
  } catch {
    return false
  }
}
