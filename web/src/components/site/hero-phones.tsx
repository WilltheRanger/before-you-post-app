import type * as React from 'react'
import { Check, Eye } from 'lucide-react'
import { AppBar, PhoneFrame, StatusBar } from '@/components/product/phone'
import { ClueOutline, PhotoSlot } from '@/components/product/photo-slot'
import { CompareSlider } from '@/components/product/compare-slider'
import { VerdictChip } from '@/components/product/verdict-chip'
import { BandMark } from '@/components/brand/band'
import { getSample } from '@/lib/samples'
import { cn } from '@/lib/utils'

/*
  Hero device screens, drawn at 390 wide and scaled to 0.72. Sizes inside come from the page's own
  scale (lead, body), so the landing keeps five sizes; 16px is the floor (11.5px on screen).
*/
const porch = getSample('porch')
const shown = porch.clues.filter((c) => c.rect)
const hidden = porch.clues.filter((c) => !c.rect)

const READABLE = {
  '--badge': '26px',
  '--badge-text': '16px',
  '--tag-text': '16px',
  '--bar-title': '16px',
} as React.CSSProperties

function Rows({ children }: { children: React.ReactNode }) {
  return <ul className="mt-5 flex flex-col border-t border-hairline">{children}</ul>
}

function Row({ lead, label, end }: { lead: React.ReactNode; label: string; end?: React.ReactNode }) {
  return (
    <li className="flex h-[52px] items-center gap-3 border-b border-hairline">
      {lead}
      <span className="flex-1 text-body text-ink-1">{label}</span>
      {end}
    </li>
  )
}

function BeforeScreen() {
  return (
    <>
      <div className="relative mt-1">
        <PhotoSlot aspect="4 / 3.6" slot={porch.slot}>
          {shown.map((c) => (
            <ClueOutline key={c.n} rect={c.rect!} n={c.n} tone="clue" />
          ))}
        </PhotoSlot>
        <VerdictChip state="block" size="lg" className="pointer-events-none absolute bottom-3 left-3" />
      </div>
      <h3 className="mt-5 text-lead font-semibold tracking-[-0.01em] text-ink-1">This photo shows your block</h3>
      <Rows>
        {shown.map((c) => (
          <Row
            key={c.n}
            lead={
              <span className="tabular grid size-[26px] place-items-center rounded-full bg-marker text-body font-semibold leading-none text-marker-ink">
                {c.n}
              </span>
            }
            label={c.type}
            end={<span className="text-body text-ink-3">{c.group}</span>}
          />
        ))}
        {hidden.map((c) => (
          <Row
            key={c.n}
            lead={<span className="size-[26px] rounded-full shadow-[inset_0_0_0_2px_var(--hairline-strong)]" />}
            label={c.type}
            end={<span className="text-body text-ink-3">{c.group}</span>}
          />
        ))}
      </Rows>
      <span className="mt-auto flex h-[52px] items-center justify-center rounded-md bg-brand text-body font-medium text-white">
        Fix quietly
      </span>
    </>
  )
}

function AfterScreen() {
  return (
    <>
      <div className="relative mt-1">
        <CompareSlider sample={{ ...porch, aspect: '4 / 3.6' }} showChanges initial={44} />
        <VerdictChip state="far" size="lg" className="pointer-events-none absolute bottom-3 left-3" />
      </div>
      <h3 className="mt-5 text-lead font-semibold tracking-[-0.01em] text-ink-1">The AI missed</h3>
      <Rows>
        <Row
          lead={<BandMark band="block" tone="current" className="size-[26px] text-block" />}
          label="Before the fix"
          end={<span className="text-body font-medium text-block">Your block</span>}
        />
        <Row
          lead={
            <span className="grid size-[26px] place-items-center rounded-full bg-far-tint text-far ring-1 ring-inset ring-far/25">
              <Check className="size-4" strokeWidth={2.5} aria-hidden />
            </span>
          }
          label="After the fix"
          end={<span className="text-body font-medium text-far">Far off</span>}
        />
        <Row
          lead={<Eye className="size-[26px] p-0.5 text-ink-2" strokeWidth={1.75} aria-hidden />}
          label="Show changes"
          end={
            <span className="flex h-[28px] w-[46px] items-center justify-end rounded-full bg-brand p-[3px]">
              <span className="size-[22px] rounded-full bg-white" />
            </span>
          }
        />
      </Rows>
      <span className="mt-auto flex h-[52px] items-center justify-center rounded-md bg-brand text-body font-medium text-white">
        Share fixed photo
      </span>
    </>
  )
}

function HeroScreen({ kind }: { kind: 'before' | 'after' }) {
  return (
    <div className="flex flex-1 flex-col" style={READABLE}>
      <StatusBar />
      <AppBar title={kind === 'before' ? 'What gives you away' : 'Ready to post'} />
      <div className="flex flex-1 flex-col px-4 pb-9">{kind === 'before' ? <BeforeScreen /> : <AfterScreen />}</div>
    </div>
  )
}

export function HeroPhone({ kind, scale, className }: { kind: 'before' | 'after'; scale: number; className?: string }) {
  return (
    <div className={cn(className)} aria-hidden>
      <PhoneFrame scale={scale}>
        <HeroScreen kind={kind} />
      </PhoneFrame>
    </div>
  )
}
