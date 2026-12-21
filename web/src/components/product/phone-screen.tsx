import { cn } from '@/lib/utils'
import { CompactContext, Panel, Stage, type FlowCtx, type StepId } from './flow'
import { AppBar, PhoneFrame, StatusBar } from './phone'

const TITLES: Record<StepId, string> = {
  start: '',
  consent: 'Before you check',
  scan: 'Checking',
  found: 'What gives you away',
  fixing: 'Fixing',
  result: 'Ready to post',
  miss: 'Can’t fix quietly',
  unscored: 'Fixed, not scored',
  unknown: 'Couldn’t check',
}

/* One app screen inside a phone, built from the same Stage and Panel as the full-size app. */
export function PhoneScreen({ ctx, scale = 1, label }: { ctx: FlowCtx; scale?: number; label?: string }) {
  // the start's grain band runs up behind the status bar, which floats over it in light words; the
  // start has no app bar (nothing to go back to)
  const start = ctx.step === 'start'
  return (
    <PhoneFrame scale={scale} label={label}>
      <CompactContext.Provider value={true}>
        <StatusBar className={start ? 'scheme-night absolute inset-x-0 top-0 z-10' : undefined} />
        {start ? null : <AppBar title={TITLES[ctx.step]} />}
        <div className={cn('flex flex-1 flex-col overflow-y-auto px-4 [scrollbar-width:none]', start && 'pt-[54px]')}>
          {ctx.step === 'start' ? null : <Stage ctx={{ ...ctx, compact: true }} className="mb-6 mt-1" />}
          <Panel ctx={{ ...ctx, compact: true }} />
        </div>
      </CompactContext.Provider>
    </PhoneFrame>
  )
}

export function staticCtx(partial: Partial<FlowCtx> & Pick<FlowCtx, 'sample' | 'step'>): FlowCtx {
  const noop = () => {}
  return {
    progress: 2,
    adult: false,
    setAdult: noop,
    level: 'normal',
    setLevel: noop,
    hovered: null,
    setHovered: noop,
    go: noop,
    pick: noop,
    share: noop,
    shareOriginal: noop,
    ...partial,
  }
}
