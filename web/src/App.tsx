import { Route, Router, Switch, useSearch } from 'wouter'
import { useHashPath } from '@/lib/hash-location'
import Landing from '@/pages/Landing'
import Check from '@/pages/Check'
import Screens from '@/pages/Screens'
import Directions from '@/pages/Directions'
import { Toaster } from '@/components/ui/toaster'

// Hash routing so the static build runs from any path (preview link, Cloudflare Pages).
export default function App() {
  return (
    <Router hook={useHashPath} searchHook={useHashPath.searchHook} hrefs={useHashPath.hrefs}>
      <Switch>
        <Route path="/check" component={CheckRoute} />
        <Route path="/screens" component={Screens} />
        <Route path="/directions" component={Directions} />
        <Route component={Landing} />
      </Switch>
      <Toaster />
    </Router>
  )
}

// a new query (another sample or step) starts the flow fresh instead of keeping old state
function CheckRoute() {
  const search = useSearch()
  return <Check key={search} />
}
