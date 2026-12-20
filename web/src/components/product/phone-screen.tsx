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
  unknown: 'Couldn’t check',
}

/* One app screen inside a phone, built from the same Stage and Panel as the full-size app. */
export function PhoneScreen({ ctx, scale = 1, label }: { ctx: FlowCtx; scale?: number; label?: string }) {
  return (
    <PhoneFrame scale={scale} label={label}>
      <CompactContext.Provider value={true}>
        <StatusBar />
        <AppBar title={TITLES[ctx.step]} back={ctx.step !== 'start'} />
        <div className="flex flex-1 flex-col overflow-y-auto px-4 [scrollbar-width:none]">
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
    showChanges: false,
    setShowChanges: noop,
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
