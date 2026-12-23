import * as React from 'react'
import { Car, MessageCircle, UserRound } from 'lucide-react'
import { StatusBar } from './phone'
import { cn } from '@/lib/utils'

/*
  A ride app screenshot drawn in code (390 × 844), in two versions: the original, and the fixed one
  where the map, the pickup address, the driver's name, photo and plate all come from one decoy town,
  so everything still lines up. Places and people are made up. It is the ride sample's "photo":
  PhoneFrame shows it on the landing, ScreenShot scales it into any photo slot in the app.
*/
export type Version = 'original' | 'fixed'

const TOWN: Record<
  Version,
  {
    streets: { d: string; w: number }[]
    labels: { x: number; y: number; r?: number; t: string }[]
    park: { x: number; y: number; w: number; h: number }
    route: string
    car: [number, number]
    pickup: [number, number]
    address: string
    driver: string
    plate: string
  }
> = {
  original: {
    streets: [
      { d: 'M-10 262 H400', w: 18 },
      { d: 'M226 -10 V560', w: 18 },
      { d: 'M-10 118 H400', w: 10 },
      { d: 'M-10 420 H400', w: 10 },
      { d: 'M74 -10 V560', w: 10 },
      { d: 'M344 -10 V560', w: 10 },
      { d: 'M-10 40 L400 190', w: 12 },
    ],
    labels: [
      { x: 252, y: 252, t: 'Wrenfield Ln' },
      { x: 238, y: 520, r: -90, t: 'Oak St' },
      { x: 120, y: 68, r: 20, t: 'Larkin Ave' },
    ],
    park: { x: 248, y: 286, w: 82, h: 120 },
    route: 'M74 150 V262 H190',
    car: [74, 150],
    pickup: [190, 262],
    address: '2817 Wrenfield Ln',
    driver: 'Dana M.',
    plate: '8KTX104',
  },
  fixed: {
    streets: [
      { d: 'M-10 310 H400', w: 18 },
      { d: 'M150 -10 V560', w: 18 },
      { d: 'M-10 150 H400', w: 10 },
      { d: 'M-10 452 H400', w: 10 },
      { d: 'M36 -10 V560', w: 10 },
      { d: 'M300 -10 V560', w: 10 },
      { d: 'M400 60 L-10 236', w: 12 },
    ],
    labels: [
      { x: 176, y: 300, t: 'Ashcombe St' },
      { x: 162, y: 530, r: -90, t: 'Elm St' },
      { x: 236, y: 96, r: -23, t: 'Harper Ave' },
    ],
    park: { x: 44, y: 330, w: 90, h: 108 },
    route: 'M300 176 V310 H214',
    car: [300, 176],
    pickup: [214, 310],
    address: '4352 Ashcombe St',
    driver: 'Sam K.',
    plate: '6RBN271',
  },
}

export function RideScreen({ version, marks = false }: { version: Version; marks?: boolean }) {
  const t = TOWN[version]
  const change = (cls: string) =>
    marks ? cn(cls, 'rounded-[8px] outline-[1.5px] outline-dashed outline-[color:var(--change)] outline-offset-[3px]') : cls
  return (
    <div className="absolute inset-0 bg-raised">
      {/* the map */}
      <svg viewBox="0 0 390 560" className="absolute inset-x-0 top-0 h-[560px] w-[390px]" aria-hidden>
        <rect width="390" height="560" fill="var(--raised)" />
        <rect x={t.park.x} y={t.park.y} width={t.park.w} height={t.park.h} rx="10" fill="var(--sunken)" />
        {t.streets.map((s) => (
          <path key={s.d} d={s.d} stroke="var(--card-surface)" strokeWidth={s.w} strokeLinecap="round" fill="none" />
        ))}
        {t.labels.map((l) => (
          <text
            key={l.t}
            x={l.x}
            y={l.y}
            transform={l.r ? `rotate(${l.r} ${l.x} ${l.y})` : undefined}
            fill="var(--ink-3)"
            fontSize="13"
            fontWeight="500"
            fontFamily="inherit"
          >
            {l.t}
          </text>
        ))}
        <path d={t.route} stroke="var(--brand)" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round" fill="none" />
        <circle cx={t.pickup[0]} cy={t.pickup[1]} r="9" fill="var(--card-surface)" stroke="var(--ink-1)" strokeWidth="4" />
        <circle cx={t.car[0]} cy={t.car[1]} r="16" fill="var(--ink-1)" />
      </svg>
      <span
        aria-hidden
        className="absolute grid size-8 place-items-center text-page"
        style={{ left: t.car[0] - 16, top: t.car[1] - 16 }}
      >
        <Car className="size-[18px]" strokeWidth={2} />
      </span>
      {marks ? (
        <span aria-hidden className="absolute inset-x-3 top-[62px] h-[376px] rounded-[16px] outline-[1.5px] outline-dashed outline-[color:var(--change)]" />
      ) : null}
      <div className="absolute inset-x-0 top-0">
        <StatusBar />
      </div>
      {/* the sheet, with room at its foot for the answer's label where the screenshot is drawn small */}
      <div className="absolute inset-x-0 bottom-0 h-[392px] rounded-t-[28px] bg-surface px-6 pt-3 shadow-[0_-8px_24px_-12px_var(--shadow-2)]">
        <div className="mx-auto h-1.5 w-10 rounded-full bg-sunken" />
        <p className="mt-5 text-[22px] font-semibold leading-7 tracking-[-0.01em] text-ink-1">Your driver is 3 min away</p>
        <p className="mt-1 text-[15px] text-ink-3">Meet them at the pickup spot</p>
        <div className="mt-5 flex items-center gap-4 border-t border-hairline pt-5">
          <span className="grid size-10 place-items-center rounded-full bg-raised">
            <span className="size-3 rounded-full border-[3px] border-ink-1" />
          </span>
          <span className="flex flex-col">
            <span className="text-[13px] text-ink-3">Pickup</span>
            <span className={change('text-[17px] font-medium text-ink-1')}>{t.address}</span>
          </span>
        </div>
        <div className="mt-5 flex items-center gap-4">
          <span
            className={change(
              cn(
                'grid size-12 place-items-center rounded-full',
                // fixed colours like the grey one, so the initials read at 5.9:1 in either theme (the
                // brand blue on its tint was 4.4)
                version === 'original' ? 'bg-[#c7d2e0] text-[#41556b]' : 'bg-[#e8eeff] text-[#2a47e0]',
              ),
            )}
          >
            {version === 'original' ? (
              <UserRound className="size-7" strokeWidth={1.5} aria-hidden />
            ) : (
              <span className="text-[17px] font-semibold">SK</span>
            )}
          </span>
          <span className="flex flex-col">
            <span className={change('text-[17px] font-medium text-ink-1')}>{t.driver}</span>
            <span className="text-[14px] text-ink-3">
              Grey Civic · <span className={change('tabular')}>{t.plate}</span>
            </span>
          </span>
        </div>
        <div className="mt-6 flex h-12 items-center justify-center gap-2 rounded-xl bg-raised text-[16px] font-medium text-ink-1">
          <MessageCircle className="size-5" strokeWidth={1.75} aria-hidden />
          Message driver
        </div>
      </div>
    </div>
  )
}

/* The screenshot at any width: drawn at 390 × 844 and scaled to the slot, so it stays pixel-exact. */
export function ScreenShot({ version }: { version: Version }) {
  const ref = React.useRef<HTMLDivElement>(null)
  const [k, setK] = React.useState(0)
  React.useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    setK(el.clientWidth / 390)
    const ro = new ResizeObserver(([e]) => setK(e.contentRect.width / 390))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return (
    // its words belong to a picture, and whoever draws it names that
    <div ref={ref} aria-hidden className="absolute inset-0 overflow-hidden">
      <div
        className="relative h-[844px] w-[390px] origin-top-left"
        style={{ transform: `scale(${k})`, visibility: k ? undefined : 'hidden' }}
      >
        <RideScreen version={version} />
      </div>
    </div>
  )
}
