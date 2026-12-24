import { lazy, Suspense, useEffect, useLayoutEffect } from 'react'
import { Route, Router, Switch, useSearch } from 'wouter'
import { useHashPath } from '@/lib/hash-location'
import { useSession } from '@/lib/account'
import { openPage } from '@/lib/open-page'
import { toPlace, toView } from '@/lib/place'
import { ready } from '@/lib/toast'
import Landing from '@/pages/Landing'
import { PageBoundary } from '@/components/site/page-boundary'
import { Messages } from '@/components/ui/messages'

const Check = lazy(() => openPage(() => import('@/pages/Check')))
const Screens = lazy(() => openPage(() => import('@/pages/Screens')))
const Login = lazy(() => openPage(() => import('@/pages/Login')))
const Photos = lazy(() => openPage(() => import('@/pages/Photos')))
const Settings = lazy(() => openPage(() => import('@/pages/Settings')))

// Hash routing so the static build runs from any path (preview link, Cloudflare Pages).
export default function App() {
  const [path] = useHashPath()
  // every page but the first may soon have something to say
  useEffect(() => {
    if (path !== '/') ready().catch(() => {})
  }, [path])
  return (
    <Router hook={useHashPath} searchHook={useHashPath.searchHook} hrefs={useHashPath.hrefs}>
      <PageBoundary>
        <Suspense
          fallback={
            <p role="status" className="grid min-h-dvh place-items-center text-body text-ink-2">
              Opening…
            </p>
          }
        >
          <Placed path={path} />
          <Switch>
            <Route path="/check" component={CheckRoute} />
            <Route path="/screens" component={Screens} />
            <Route path="/login">{() => <Login mode="login" />}</Route>
            <Route path="/signup">{() => <Login mode="signup" />}</Route>
            <Route path="/photos" component={Photos} />
            <Route path="/settings" component={Settings} />
            <Route component={Landing} />
          </Switch>
          <Opened path={path} />
        </Suspense>
      </PageBoundary>
      <Messages />
    </Router>
  )
}

/* A new page starts at its top, and Back finds a page where it was left. This stands before the page, because its reveals
   look at once whether they are in the window. */
function Placed({ path }: { path: string }) {
  useLayoutEffect(toPlace, [path])
  return null
}

const NAMES: Record<string, string> = {
  '/check': 'Fix a photo',
  '/screens': 'App screens',
  '/login': 'Log in',
  '/signup': 'Create an account',
  '/photos': 'Saved photos',
  '/settings': 'Settings',
}
let opened: string | undefined

/* Beside the page, so it is only here once the page's code is: the tab takes the page's name, and a page opened
   from another one puts the keyboard on its heading. So does logging out, which takes its own button away. */
function Opened({ path }: { path: string }) {
  const view = path + (useSession() ? ' logged in' : '')
  useLayoutEffect(() => {
    document.title = NAMES[path] ? `${NAMES[path]} · Before You Post` : 'Before You Post'
    if (opened !== undefined && opened !== view) queueMicrotask(toView) // the page is at its place by then
    opened = view
  }, [path, view])
  return null
}

// a new query (another sample or step) starts the flow fresh instead of keeping old state
function CheckRoute() {
  const search = useSearch()
  return <Check key={search} />
}
