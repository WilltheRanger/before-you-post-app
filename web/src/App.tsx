import { lazy, memo, Suspense, useEffect, useLayoutEffect, useState } from 'react'
import { Route, Router, Switch, useSearch } from 'wouter'
import { useHashPath, useOpening } from '@/lib/hash-location'
import { useSession } from '@/lib/account'
import { openPage } from '@/lib/open-page'
import { toPlace, toView } from '@/lib/place'
import { ready } from '@/lib/toast'
import Landing from '@/pages/Landing'
import { PageBoundary } from '@/components/site/page-boundary'
import { Messages } from '@/components/ui/messages'

// Each page has a file of its own. The one that most links lead to comes first when they are fetched ahead.
const CODE = {
  Check: () => import('@/pages/Check'),
  Login: () => import('@/pages/Login'),
  Photos: () => import('@/pages/Photos'),
  Settings: () => import('@/pages/Settings'),
  Screens: () => import('@/pages/Screens'),
}
const Check = lazy(() => openPage(CODE.Check))
const Login = lazy(() => openPage(CODE.Login))
const Photos = lazy(() => openPage(CODE.Photos))
const Settings = lazy(() => openPage(CODE.Settings))
const Screens = lazy(() => openPage(CODE.Screens))
const Home = memo(Landing) // big, and a press on a link draws the open page once more before the next one

// Hash routing so the static build runs from any path (preview link, Cloudflare Pages).
export default function App() {
  const [path] = useHashPath()
  // every page but the first may soon have something to say
  useEffect(() => {
    if (path !== '/') ready().catch(() => {})
  }, [path])
  // the other pages' code comes ahead, once this one has loaded and nothing else is going on
  useEffect(() => {
    const ahead = async () => {
      for (const load of Object.values(CODE)) await load().catch(() => {})
    }
    const idle = () => void (window.requestIdleCallback ?? setTimeout)(ahead) // Safari has none
    if (document.readyState === 'complete') idle()
    else addEventListener('load', idle, { once: true })
    return () => removeEventListener('load', idle)
  }, [])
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
            <Route component={Home} />
          </Switch>
          <Opened path={path} />
        </Suspense>
      </PageBoundary>
      <Messages />
      <Opening />
    </Router>
  )
}

/* A new page starts at its top, and Back finds a page where it was left. This stands before the page, because its reveals
   look at once whether they are in the window. */
function Placed({ path }: { path: string }) {
  useLayoutEffect(toPlace, [path])
  return null
}

/* The page that is open stays until the next one can be drawn. Where that takes a while, this says that it is coming. */
function Opening() {
  const coming = useOpening()
  const [late, setLate] = useState(false)
  useEffect(() => {
    const t = setTimeout(setLate, coming ? 400 : 0, coming)
    return () => clearTimeout(t)
  }, [coming])
  return (
    <>
      {coming ? (
        // its wait is the animation's: a slow phone that is drawing the page has no time for a timer
        <p
          aria-hidden
          className="pointer-events-none fixed inset-x-4 bottom-[var(--toast-bottom,16px)] z-60 animate-[overlay-in_200ms_var(--ease)_400ms_both] rounded-xl bg-ink-1 p-4 text-body text-page min-[601px]:bottom-[var(--toast-bottom,52px)] min-[601px]:left-6 min-[601px]:right-auto"
        >
          Opening…
        </p>
      ) : null}
      {/* aria-live by name too, or an open menu hides it */}
      <p role="status" aria-live="polite" className="sr-only">
        {coming && late ? 'Opening…' : ''}
      </p>
    </>
  )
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
