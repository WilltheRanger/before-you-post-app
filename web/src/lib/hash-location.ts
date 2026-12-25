import { useDeferredValue, useSyncExternalStore } from 'react'
import { keepPlace } from './place.ts'

/*
  Hash routing with the query kept inside the hash: #/check?sample=porch.
  wouter's own hash hook puts the query before the hash (?sample=porch#/check), so a link
  shared as #/check?sample=porch would not match /check. Static hosts serve this from any path.
*/
const subscribe = (cb: () => void) => {
  addEventListener('hashchange', cb)
  return () => removeEventListener('hashchange', cb)
}

const rawHash = () => location.hash.replace(/^#?\/?/, '')
const pathOf = (hash: string) => '/' + hash.split('?')[0]
const searchOf = (hash: string) => {
  const i = hash.indexOf('?')
  return i >= 0 ? hash.slice(i + 1) : ''
}

/* A page with something to lose (leave.ts) is asked before a link leads away from it. Another tab doesn't ask. */
let mayLeave = () => true
export const beforeLeaving = (ask = () => true) => void (mayLeave = ask)

export const navigate = (to: string, { replace = false, state = null }: { replace?: boolean; state?: unknown } = {}) => {
  const next = to.replace(/^#?\/?/, '')
  if (next === rawHash() && !replace) return // it is open already: Back would have a step that does nothing
  if (!mayLeave()) return
  const url = new URL(location.href)
  url.hash = '/' + next
  if (!replace) keepPlace()
  history[replace ? 'replaceState' : 'pushState'](state, '', url.href)
  dispatchEvent(new HashChangeEvent('hashchange'))
}

/*
  Another page opens once it can be drawn, however long its code takes to come, and the one that is open stays until
  then. Within a page a new query counts at once.
*/
function useAddress() {
  const now = useSyncExternalStore(subscribe, rawHash, () => '')
  const drawn = useDeferredValue(now)
  const opening = pathOf(now) !== pathOf(drawn)
  return { opening, hash: opening ? drawn : now }
}

export const useOpening = () => useAddress().opening
export function useHashPath(): [string, typeof navigate] {
  return [pathOf(useAddress().hash), navigate]
}
useHashPath.searchHook = () => searchOf(useAddress().hash)
useHashPath.hrefs = (href: string) => '#' + href
