import * as React from 'react'
import { useLocation } from 'wouter'
import { Button } from '@/components/ui/button'

/* What stands in for a page that couldn't be opened, where React alone would leave the window empty. */
export function PageBoundary({ children }: { children: React.ReactNode }) {
  const [path] = useLocation()
  return <Boundary path={path}>{children}</Boundary>
}

class Boundary extends React.Component<{ path: string; children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  // another page, by Back for example, gets its own chance
  componentDidUpdate(before: { path: string }) {
    if (this.state.failed && before.path !== this.props.path) this.setState({ failed: false })
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="grid min-h-dvh place-items-center px-6">
        <div role="alert" className="flex flex-col items-center text-center">
          <h1 className="text-[28px] font-semibold leading-9 tracking-[-0.02em] text-ink-1">This page didn’t open</h1>
          <p className="mt-2 text-body text-ink-2">Check your connection and try again.</p>
          <Button className="mt-6" onClick={() => location.reload()}>
            Try again
          </Button>
        </div>
      </main>
    )
  }
}
