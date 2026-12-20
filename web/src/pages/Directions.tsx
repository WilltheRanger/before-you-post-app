import type * as React from 'react'
import { Link } from 'wouter'
import { ArrowLeft } from 'lucide-react'
import { Hero, type Direction } from '@/components/site/hero'
import { Wordmark } from '@/components/brand/band'
import { Button } from '@/components/ui/button'

/*
  Round 1 · Directions (uxui-workflow phase 3, rule of three), hero fold only.
  Same copy, same content priority, same primary action; they differ in color, device pose and mood.
*/
const DIRS: { id: Direction; name: string; idea: string; vars?: React.CSSProperties }[] = [
  {
    id: 'A',
    name: 'A · Color block',
    idea: 'Closest to signal.org: periwinkle block, cobalt accent, phones tilted like Signal’s pair.',
    vars: { ['--brand' as string]: '#2c5bd8', ['--brand-hover' as string]: '#1f46b0' },
  },
  {
    id: 'B',
    name: 'B · Street sign · recommended',
    idea: 'Signal’s system in our own colors: map-tone panels, street-sign green for the way forward, upright phones.',
  },
  {
    id: 'C',
    name: 'C · Night porch',
    idea: 'A dark ink hero with porch-light amber; the app screens stay light. Most dramatic, least like Signal.',
    vars: { ['--brand' as string]: '#9a5b00', ['--brand-hover' as string]: '#7c4900' },
  },
]

export default function Directions() {
  return (
    <div className="min-h-dvh bg-raised pb-24">
      <header className="mx-auto flex max-w-[1600px] flex-col gap-2 px-6 pb-10 pt-10 md:px-12">
        <Button asChild variant="link" className="self-start">
          <Link href="/">
            <ArrowLeft strokeWidth={1.5} /> Back to the site
          </Link>
        </Button>
        <h1 className="text-section font-semibold tracking-[-0.02em] text-ink-1">Round 1 · Directions</h1>
        <p className="max-w-[44rem] text-body text-ink-2">
          Three takes on the hero, same words and same one action. B is built out across the site; pick another and the
          tokens swap.
        </p>
      </header>
      <div className="mx-auto flex max-w-[1600px] flex-col gap-16 px-6 md:px-12">
        {DIRS.map((d) => (
          <section key={d.id} aria-label={d.name} className="flex flex-col gap-4">
            <div className="flex flex-col gap-1">
              <h2 className="text-lead font-semibold text-ink-1">{d.name}</h2>
              <p className="text-body text-ink-2">{d.idea}</p>
            </div>
            <div
              id={`direction-${d.id}`}
              className="overflow-hidden rounded-2xl bg-page shadow-[0_0_0_1px_var(--hairline)]"
              style={d.vars}
            >
              <div className="flex h-20 items-center justify-between px-12">
                <Wordmark />
                <span className="hidden items-center gap-8 text-body text-ink-1 md:flex">
                  <span>How it works</span>
                  <span>Screenshots</span>
                  <span>Privacy</span>
                  <span>Limits</span>
                  <span className="inline-flex h-9 items-center rounded-md bg-brand px-4 text-body font-medium text-white">
                    Check a photo
                  </span>
                </span>
              </div>
              <div className="h-[760px] overflow-hidden">
                <Hero direction={d.id} />
              </div>
            </div>
          </section>
        ))}
      </div>
    </div>
  )
}
