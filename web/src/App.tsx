import { lazy, Suspense, useLayoutEffect, useRef } from 'react'
import { Route, Router, Switch, useSearch } from 'wouter'
import { useHashPath } from '@/lib/hash-location'
import { openPage } from '@/lib/open-page'
import Landing from '@/pages/Landing'
import { PageBoundary } from '@/components/site/page-boundary'
import { Toaster } from '@/components/ui/toaster'

const Check = lazy(() => openPage(() => import('@/pages/Check')))
const Screens = lazy(() => openPage(() => import('@/pages/Screens')))
const Login = lazy(() => openPage(() => import('@/pages/Login')))
const Photos = lazy(() => openPage(() => import('@/pages/Photos')))
const Settings = lazy(() => openPage(() => import('@/pages/Settings')))

// Hash routing so the static build runs from any path (preview link, Cloudflare Pages).
export default function App() {
  // a page opened from another one starts at its top; a reload keeps its place
  const [path] = useHashPath()
  const last = useRef(path)
  useLayoutEffect(() => {
    if (last.current !== path) window.scrollTo({ top: 0 })
    last.current = path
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
          <Switch>
            <Route path="/check" component={CheckRoute} />
            <Route path="/screens" component={Screens} />
            <Route path="/login">{() => <Login mode="login" />}</Route>
            <Route path="/signup">{() => <Login mode="signup" />}</Route>
            <Route path="/photos" component={Photos} />
            <Route path="/settings" component={Settings} />
            <Route component={Landing} />
          </Switch>
        </Suspense>
      </PageBoundary>
      <Toaster />
    </Router>
  )
}

// a new query (another sample or step) starts the flow fresh instead of keeping old state
function CheckRoute() {
  const search = useSearch()
  return <Check key={search} />
}
