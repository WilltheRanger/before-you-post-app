import * as React from 'react'
import { Car, MessageCircle, UserRound } from 'lucide-react'
import { StatusBar } from './phone'
import { cn } from '@/lib/utils'

/*
  A ride app screenshot drawn in code (390 × 844), in two versions: the original, and the fixed one
  where the map, the pickup address, the driver's name, photo and plate all come from one decoy town,
  so everything still lines up. Places and people are made up. The decoy town has a street plan of its own,
  so nobody takes its map for the first one turned round, and no line or marker touches a street's name.
  It is the ride sample's "photo": Phone3D shows it on the landing, ScreenShot scales it into any photo slot
  in the app.
*/
export type Version = 'original' | 'fixed'

const TOWN: Record<
  Version,
  {
    streets: { d: string; w: number }[]
    labels: { x: number; y: number; r?: number; w: number; t: string }[] // x and y: the middle of its line
    park: string
    route: string
    car: [number, number]
    pickup: [number, number]
    close: [number, number] // the corner that a close-up of the map starts at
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
      { x: 128, y: 297, w: 79, t: 'Wrenfield Ln' },
      { x: 253, y: 205, r: -90, w: 41, t: 'Oak St' },
      { x: 172, y: 88, r: 20, w: 65, t: 'Larkin Ave' },
    ],
    park: 'M258 286 h62 a10 10 0 0 1 10 10 v100 a10 10 0 0 1 -10 10 h-62 a10 10 0 0 1 -10 -10 v-100 a10 10 0 0 1 10 -10 Z',
    route: 'M74 150 V262 H190',
    car: [74, 150],
    pickup: [190, 262],
    close: [14, 26],
    address: '2817 Wrenfield Ln',
    driver: 'Dana M.',
    plate: '8KTX104',
  },
  fixed: {
    streets: [
      { d: 'M206 -10 C198 60, 222 112, 290 134 S396 150, 410 152', w: 12 },
      { d: 'M312 140 C302 200, 326 258, 318 317', w: 10 },
      { d: 'M122 158 C112 226, 58 286, 68 372 S92 480, 84 570', w: 10 },
      { d: 'M66 356 C120 392, 196 378, 238 254', w: 10 },
      { d: 'M262 286 C250 360, 268 430, 256 570', w: 10 },
      { d: 'M40 -10 C50 50, 28 100, 40 153', w: 10 },
      { d: 'M-10 152 C70 156, 130 142, 186 188 S246 312, 330 318 S400 316, 410 314', w: 18 },
    ],
    labels: [
      { x: 154, y: 134, r: 11, w: 83, t: 'Ashcombe St' },
      { x: 74, y: 244, r: -69, w: 39, t: 'Elm St' },
      { x: 246, y: 141, r: 32, w: 70, t: 'Harper Ave' },
    ],
    park: 'M226 176 C250 160 288 166 296 196 C302 226 306 262 284 272 C256 278 240 236 228 214 C220 200 214 186 226 176 Z',
    route: 'M84 153.4 C121.2 155.1, 154.2 161.9, 186 188 C223.4 218.8, 237.6 263.8, 268 292.1', // along the main street
    car: [268, 292],
    pickup: [84, 153],
    close: [42, 26],
    address: '4352 Ashcombe St',
    driver: 'Sam K.',
    plate: '6RBN271',
  },
}

/* A line and a tint round what gives the place away, or round what stands in for it. */
const MARK = 'rounded-[7px] bg-[color-mix(in_srgb,var(--mark)_18%,transparent)] ring-2 ring-[var(--mark)]'

/*
  `marks` shows what changes between the two versions, each in its own colour: on the landing nobody should have
  to look for it. `close` leaves out what stays the same and draws the rest half as large again, for a phone
  that is small on the page.
*/
export function RideScreen({ version, marks = false, close = false }: { version: Version; marks?: boolean; close?: boolean }) {
  const t = TOWN[version]
  const mark = (cls: string) => (marks ? cn(cls, '-mx-1.5 px-1.5', MARK) : cls)
  const map = (
    <>
      <svg viewBox="0 0 390 560" className="absolute left-0 top-0 h-[560px] w-[390px]" aria-hidden>
        <rect width="390" height="560" fill="var(--raised)" />
        <path d={t.park} fill="var(--sunken)" />
        {t.streets.map((s) => (
          <path key={s.d} d={s.d} stroke="var(--card-surface)" strokeWidth={s.w} strokeLinecap="round" fill="none" />
        ))}
        {marks ? (
          <g fill="none" strokeLinejoin="round" strokeLinecap="round">
            <path d={t.route} stroke="var(--mark)" strokeWidth="24" />
            <path d={t.route} stroke="color-mix(in srgb, var(--mark) 18%, var(--card-surface))" strokeWidth="20" />
          </g>
        ) : null}
        {t.labels.map((l) => (
          <g key={l.t} transform={`translate(${l.x} ${l.y}) rotate(${l.r ?? 0})`}>
            {marks ? (
              <rect x={-l.w / 2 - 6} y="-15" width={l.w + 12} height="21" rx="6" fill="var(--mark)" fillOpacity="0.18" stroke="var(--mark)" strokeWidth="2" />
            ) : null}
            <text textAnchor="middle" fill={marks ? 'var(--ink-1)' : 'var(--ink-3)'} fontSize="13" fontWeight="500" fontFamily="inherit">
              {l.t}
            </text>
          </g>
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
    </>
  )
  const pickup = (
    <>
      <span className={cn('grid shrink-0 place-items-center rounded-full bg-raised', close ? 'size-9' : 'size-10')}>
        <span className="size-3 rounded-full border-[3px] border-ink-1" />
      </span>
      <span className={cn('flex flex-col items-start whitespace-nowrap', marks && 'gap-0.5')}>
        <span className="text-[13px] text-ink-3">Pickup</span>
        <span className={mark('text-[17px] font-medium text-ink-1')}>{t.address}</span>
      </span>
    </>
  )
  const driver = (
    <>
      <span
        className={cn(
          'grid shrink-0 place-items-center rounded-full',
          close ? 'size-9' : 'size-12',
          // fixed colours like the grey one, so the initials read at 5.9:1 in either theme (the
          // brand blue on its tint was 4.4)
          version === 'original' ? 'bg-[#c7d2e0] text-[#41556b]' : 'bg-[#e8eeff] text-[#2a47e0]',
          marks && 'outline-2 outline-offset-2 outline-[var(--mark)]',
        )}
      >
        {version === 'original' ? (
          <UserRound className={close ? 'size-6' : 'size-7'} strokeWidth={1.5} aria-hidden />
        ) : (
          <span className="text-[17px] font-semibold">SK</span>
        )}
      </span>
      <span className={cn('flex flex-col items-start whitespace-nowrap', marks && 'gap-1')}>
        <span className={mark('text-[17px] font-medium text-ink-1')}>{t.driver}</span>
        <span className="text-[14px] text-ink-3">
          Grey Civic · <span className={cn('tabular', marks && ['px-1.5 text-ink-1', MARK])}>{t.plate}</span>
        </span>
      </span>
    </>
  )
  const colour = { '--mark': `var(--${version === 'original' ? 'found' : 'change'})` } as React.CSSProperties
  if (close)
    return (
      <div className="absolute left-0 top-0 h-[563px] w-[260px] origin-top-left scale-150 overflow-hidden bg-raised" style={colour}>
        <div className="absolute" style={{ left: -t.close[0], top: -t.close[1] }}>
          {map}
        </div>
        <div className="absolute inset-x-0 bottom-0 rounded-t-[20px] bg-surface px-4 pb-8 pt-5 shadow-[0_-8px_24px_-12px_var(--shadow-2)]">
          <div className="flex items-center gap-4">{pickup}</div>
          <div className="mt-4 flex items-center gap-4">{driver}</div>
        </div>
      </div>
    )
  return (
    <div className="absolute inset-0 bg-raised" style={colour}>
      {map}
      <div className="absolute inset-x-0 top-0">
        <StatusBar />
      </div>
      {/* the sheet, with room at its foot for the answer's label where the screenshot is drawn small */}
      <div className="absolute inset-x-0 bottom-0 h-[392px] rounded-t-[28px] bg-surface px-6 pt-3 shadow-[0_-8px_24px_-12px_var(--shadow-2)]">
        <div className="mx-auto h-1.5 w-10 rounded-full bg-sunken" />
        <p className="mt-5 text-[22px] font-semibold leading-7 tracking-[-0.01em] text-ink-1">Your driver is 3 min away</p>
        <p className="mt-1 text-[15px] text-ink-3">Meet them at the pickup spot</p>
        <div className="mt-5 flex items-center gap-4 border-t border-hairline pt-5">{pickup}</div>
        <div className="mt-5 flex items-center gap-4">{driver}</div>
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
