import * as React from 'react'
import { cn } from '@/lib/utils'

/*
  A phone built in real 3D with CSS, for the landing's screenshot pair (the owner asked for phones
  that look "3dish", Dec 20). The front is the 390 × 844 screen in black glass inside a thin metal
  rim. Behind it a metal band runs round the sides: four flat sides and four rounded corners cut
  into thin facets, with the buttons standing out of the band. The band's cross-section is flat in
  the middle and rounded at both edges, and every facet is lit once, in code, the way polished dark
  titanium reflects a studio: a dim room, the blue backdrop behind the phones, a soft key light from
  the upper left and a cool strip light from the right. Nothing moves; the browser only draws it in
  perspective.

  Stage3D holds the camera (one perspective for every phone in it) and Phone3D places one phone in
  it: its centre, depth, turn and size. project() says where a point of a placed phone lands.
*/

export type Pose = {
  /** centre of the phone on the stage, in px */
  x: number
  y: number
  /** toward the camera, in px */
  z?: number
  /** turns, in degrees: rx tips the top away, ry turns the face to the right, rz leans it */
  rx?: number
  ry?: number
  rz?: number
  /** size against the drawn 414 × 868 body */
  s: number
}

type Camera = { cx: number; cy: number; d: number }
const CameraContext = React.createContext<Camera>({ cx: 0, cy: 0, d: 2400 })

// the body, as drawn before scaling: the screen plus a 12px border, 60px corners
export const BODY_W = 414
export const BODY_H = 868
const W = BODY_W
const H = BODY_H
const R = 60
const RIM = 4 // metal seen from the front, round the black glass
const INSET = 12 // screen edge from the body edge
const T = 36 // thickness
const FACETS = 12 // per corner

type V3 = [number, number, number]
const add = (a: V3, b: V3): V3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
const mul = (a: V3, k: number): V3 => [a[0] * k, a[1] * k, a[2] * k]
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const norm = (a: V3): V3 => mul(a, 1 / Math.hypot(a[0], a[1], a[2]))
const rad = (d: number) => (d * Math.PI) / 180
const smooth = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)))
  return t * t * (3 - 2 * t)
}

/* CSS axes: x right, y down, z toward the viewer; transform: rotateZ() rotateY() rotateX() */
function rotation(rx: number, ry: number, rz: number) {
  const [a, b, c] = [rad(rx), rad(ry), rad(rz)]
  const X = [
    [1, 0, 0],
    [0, Math.cos(a), -Math.sin(a)],
    [0, Math.sin(a), Math.cos(a)],
  ]
  const Y = [
    [Math.cos(b), 0, Math.sin(b)],
    [0, 1, 0],
    [-Math.sin(b), 0, Math.cos(b)],
  ]
  const Z = [
    [Math.cos(c), -Math.sin(c), 0],
    [Math.sin(c), Math.cos(c), 0],
    [0, 0, 1],
  ]
  const mm = (p: number[][], q: number[][]) => p.map((row) => q[0].map((_, j) => row.reduce((s, v, k) => s + v * q[k][j], 0)))
  const M = mm(Z, mm(Y, X))
  return (v: V3): V3 => [dot(M[0] as V3, v), dot(M[1] as V3, v), dot(M[2] as V3, v)]
}

/* where a point of the body (px from its top left, z from its middle plane) sits on the stage */
function place(pose: Pose) {
  const { x, y, z = 0, rx = 0, ry = 0, rz = 0, s } = pose
  const rot = rotation(rx, ry, rz)
  return { rot, world: (px: number, py: number, pz: number) => add([x, y, z], mul(rot([px - W / 2, py - H / 2, pz]), s)) }
}
/* where it lands on screen, through the stage's camera */
export function project(pose: Pose, cam: Camera, px: number, py: number, pz = 0) {
  const p = place(pose).world(px, py, pz)
  const k = cam.d / (cam.d - p[2])
  return { x: cam.cx + (p[0] - cam.cx) * k, y: cam.cy + (p[1] - cam.cy) * k }
}

/*
  Polished dark titanium in a studio: what the reflected view ray sees. n is the outward normal,
  v points from the surface to the camera.
*/
const KEY = norm([-0.6, -0.75, 0.5]) // soft box, upper left, in front
const SIDE = norm([0.8, -0.25, 0.55]) // tall strip light, right, in front
const TOP = norm([0.1, -1, 0.15]) // the ceiling
function studio(n: V3, v: V3): V3 {
  const r = add(mul(n, 2 * dot(n, v)), mul(v, -1))
  // the room: near black below, a little lighter above; the blue backdrop behind the phones
  const up = smooth(-0.6, 0.8, -r[1])
  let c: V3 = add(mul([8, 10, 18], 1 - up), mul([36, 42, 58], up))
  const back = 0.5 * smooth(0.25, 1, -r[2])
  c = add(mul(c, 1 - back), mul([22, 36, 120], back))
  // lights: a wide soft falloff plus a crisp core, so the rounded edges carry a sharp line
  const key = dot(r, KEY)
  c = add(c, mul([255, 255, 255], 0.55 * smooth(0.55, 0.98, key) + 0.5 * smooth(0.9, 0.99, key)))
  const side = dot(r, SIDE)
  c = add(c, mul([210, 222, 255], 0.45 * smooth(0.8, 0.97, side) + 0.45 * smooth(0.95, 0.995, side)))
  c = add(c, mul([120, 132, 160], 0.3 * smooth(0.6, 1, dot(r, TOP))))
  return c
}
const METAL: V3 = [0.86, 0.9, 1] // a slightly blue grey
const css = (c: V3) => `rgb(${c.map((v, i) => Math.round(Math.min(255, Math.max(0, v * METAL[i])))).join(' ')})`

/*
  The band's cross-section, front (u 0) to back (u 1): a rounded fillet at each edge (FILLET of the
  depth), flat between. b tilts the normal toward the front (+) or the back (-); the fillets are
  sampled every 10 degrees so their thin highlights are not missed.
*/
const FILLET = 0.22
const ARC = [90, 80, 70, 60, 50, 40, 30, 20, 10, 0]
const PROFILE: { u: number; b: number }[] = [
  ...ARC.map((d) => ({ u: FILLET * (1 - Math.sin(rad(d))), b: d })),
  ...ARC.slice()
    .reverse()
    .map((d) => ({ u: 1 - FILLET * (1 - Math.sin(rad(d))), b: -d })),
]

type Facet = {
  key: string
  cx: number
  cy: number
  phi: number
  len: number
  /** cross-section gradients at points along the facet (t from 0 at its top to 1) */
  layers: { t: number; bg: string }[]
  side?: 'left' | 'right'
}

const CORNERS = [
  { cx: R, cy: R, from: 180 }, // top left
  { cx: W - R, cy: R, from: 270 }, // top right
  { cx: W - R, cy: H - R, from: 0 }, // bottom right
  { cx: R, cy: H - R, from: 90 }, // bottom left
]

/* buttons on the band, as spans of the body's height */
const BUTTONS: { side: 'left' | 'right'; y0: number; y1: number }[] = [
  { side: 'left', y0: 176, y1: 212 }, // action
  { side: 'left', y0: 252, y1: 318 }, // volume up
  { side: 'left', y0: 334, y1: 400 }, // volume down
  { side: 'right', y0: 266, y1: 372 }, // side button
]
const ANTENNA = [118, H - 118] // thin breaks across the long sides

export function Stage3D({
  width,
  height,
  depth,
  className,
  children,
}: {
  width: number
  height: number
  /** the camera's distance from the stage, in px */
  depth: number
  className?: string
  children: React.ReactNode
}) {
  const cam = React.useMemo(() => ({ cx: width / 2, cy: height / 2, d: depth }), [width, height, depth])
  return (
    <CameraContext.Provider value={cam}>
      <div className={cn('relative isolate', className)} style={{ width, height }}>
        {children}
      </div>
    </CameraContext.Provider>
  )
}
export const useCamera = () => React.useContext(CameraContext)

export function Phone3D({
  pose,
  shadow = true,
  label,
  children,
}: {
  pose: Pose
  shadow?: boolean
  label?: string
  children: React.ReactNode
}) {
  const cam = useCamera()
  const { x, y, z = 0, rx = 0, ry = 0, rz = 0, s } = pose

  const look = React.useMemo(() => {
    const { rot, world } = place({ x, y, z, rx, ry, rz, s })
    const nPhi = (phi: number): V3 => [Math.cos(rad(phi)), Math.sin(rad(phi)), 0]
    // the lit colour at a point of the band (px, py on the outline, pz from the middle plane)
    const lit = (px: number, py: number, pz: number, n: V3) => {
      const p = world(px, py, pz)
      const v = norm([cam.cx - p[0], cam.cy - p[1], cam.d - p[2]])
      return studio(rot(n), v)
    }
    // the band's cross-section at one point of the outline, as a gradient from front to back
    const section = (px: number, py: number, phi: number) =>
      `linear-gradient(90deg, ${PROFILE.map(({ u, b }) => {
        const n = norm(add(mul(nPhi(phi), Math.cos(rad(b))), [0, 0, Math.sin(rad(b))]))
        return `${css(lit(px, py, T / 2 - u * T, n))} ${(u * 100).toFixed(1)}%`
      }).join(', ')})`

    const facets: Facet[] = []
    // the flat sides, sampled at a few points along their length
    const sides: {
      side: 'left' | 'right' | 'top' | 'bottom'
      cx: number
      cy: number
      phi: number
      len: number
      a: [number, number]
      b: [number, number]
      k: number
    }[] = [
      { side: 'left', cx: 0, cy: H / 2, phi: 180, len: H - 2 * R, a: [0, H - R], b: [0, R], k: 5 },
      { side: 'top', cx: W / 2, cy: 0, phi: 270, len: W - 2 * R, a: [R, 0], b: [W - R, 0], k: 3 },
      { side: 'right', cx: W, cy: H / 2, phi: 0, len: H - 2 * R, a: [W, R], b: [W, H - R], k: 5 },
      { side: 'bottom', cx: W / 2, cy: H, phi: 90, len: W - 2 * R, a: [W - R, H], b: [R, H], k: 3 },
    ]
    for (const sd of sides) {
      const layers = Array.from({ length: sd.k }, (_, i) => {
        const t = i / (sd.k - 1)
        return { t, bg: section(sd.a[0] + (sd.b[0] - sd.a[0]) * t, sd.a[1] + (sd.b[1] - sd.a[1]) * t, sd.phi) }
      })
      facets.push({
        key: sd.side,
        side: sd.side === 'left' || sd.side === 'right' ? sd.side : undefined,
        cx: sd.cx,
        cy: sd.cy,
        phi: sd.phi,
        len: sd.len + 1.5,
        layers,
      })
    }
    // the corners: thin facets along each arc, each shaded at both ends
    const step = 90 / FACETS
    const chord = 2 * R * Math.sin(rad(step / 2))
    for (const c of CORNERS) {
      for (let i = 0; i < FACETS; i++) {
        const p0 = c.from + step * i
        const p1 = p0 + step
        const pt = (p: number) => [c.cx + R * Math.cos(rad(p)), c.cy + R * Math.sin(rad(p))] as const
        const [x0, y0] = pt(p0)
        const [x1, y1] = pt(p1)
        facets.push({
          key: `${c.from}-${i}`,
          cx: (x0 + x1) / 2,
          cy: (y0 + y1) / 2,
          phi: p0 + step / 2,
          len: chord + 1.2,
          layers: [
            { t: 0, bg: section(x0, y0, p0) },
            { t: 1, bg: section(x1, y1, p1) },
          ],
        })
      }
    }

    // the rim seen from the front: the band's front fillet, lit round the outline, as conic gradients
    // (an outer ring where it turns toward the side, an inner one where it faces forward)
    const rimAt = (tilt: number) => {
      const stops = CORNERS.flatMap((c) =>
        Array.from({ length: 7 }, (_, i) => {
          const phi = c.from + 15 * i
          const px = c.cx + R * Math.cos(rad(phi))
          const py = c.cy + R * Math.sin(rad(phi))
          const n = norm(add(mul(nPhi(phi), Math.cos(rad(tilt))), [0, 0, Math.sin(rad(tilt))]))
          const ang = (Math.atan2(px - W / 2, -(py - H / 2)) * 180) / Math.PI
          return { ang: (ang + 360) % 360, col: css(lit(px, py, T / 2, n)) }
        }),
      ).sort((a, b) => a.ang - b.ang)
      const ring = [
        { ...stops[stops.length - 1], ang: stops[stops.length - 1].ang - 360 },
        ...stops,
        { ...stops[0], ang: stops[0].ang + 360 },
      ]
      return `conic-gradient(from 0deg at 50% 50%, ${ring.map((st) => `${st.col} ${st.ang.toFixed(2)}deg`).join(', ')})`
    }
    const rim = { outer: rimAt(58), inner: rimAt(82) }

    // buttons: the band's own section where they sit
    const button = (side: 'left' | 'right', yy: number) => section(side === 'left' ? 0 : W, yy, side === 'left' ? 180 : 0)
    return { facets, rim, button }
  }, [x, y, z, rx, ry, rz, s, cam])

  const transform = `translate3d(0px, 0px, ${z}px) rotateZ(${rz}deg) rotateY(${ry}deg) rotateX(${rx}deg) scale3d(${s}, ${s}, ${s})`

  const camera = { perspective: `${cam.d}px`, perspectiveOrigin: `${cam.cx}px ${cam.cy}px` }
  const body = { left: x - W / 2, top: y - H / 2, width: W, height: H, transform }

  return (
    <>
      {/* a soft shadow on the backdrop, falling down and right, away from the key light. It lies under every
          phone on the stage: drawn with its own phone, it greyed the edge of its neighbour's screen */}
      {shadow ? (
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 -z-10"
          style={{
            ...camera,
            filter: `drop-shadow(${30 * s}px ${60 * s}px ${60 * s}px rgb(3 8 36 / 0.55)) drop-shadow(${8 * s}px ${16 * s}px ${16 * s}px rgb(3 8 36 / 0.35))`,
          }}
        >
          <div className="absolute rounded-[60px] bg-black" style={body} />
        </div>
      ) : null}
      {/* the filter changes no colour: with one, the browser draws the phone as a single picture, with smooth edges. Firefox
          draws its planes with rough ones, and all of them anew while the page scrolls: there it is flat, and as tilted */}
      <div className="pointer-events-none absolute inset-0" style={{ ...camera, filter: 'brightness(1)' }}>
        <div role="group" aria-label={label} className="pointer-events-auto absolute select-none transform-3d supports-[-moz-appearance:none]:transform-flat" style={body}>
          {/* the band: every facet stands T deep, centred on the body's middle plane */}
          {look.facets.map((f) => (
            <div
              key={f.key}
              aria-hidden
              className="absolute"
              style={{
                left: f.cx - T / 2,
                top: f.cy - f.len / 2,
                width: T,
                height: f.len,
                transform: `rotateZ(${f.phi}deg) rotateY(90deg)`,
                backfaceVisibility: 'hidden',
                transformStyle: f.side ? 'preserve-3d' : undefined,
                background: f.layers[0].bg,
              }}
            >
              {/* the next samples along the facet, each fading in over the stretch before it */}
              {f.layers.slice(1).map((l, i) => {
                const from = f.layers[i].t * 100
                const mask = `linear-gradient(180deg, transparent ${from.toFixed(1)}%, #000 ${(l.t * 100).toFixed(1)}%)`
                return <span key={l.t} className="absolute inset-0" style={{ background: l.bg, maskImage: mask, WebkitMaskImage: mask }} />
              })}
              {f.side
                ? ANTENNA.map((yy) => (
                    <span
                      key={yy}
                      className="absolute inset-x-0 h-[3px] bg-[#1a2130]/80"
                      style={{ top: (f.side === 'left' ? H - R - yy : yy - R) + 0.75 }}
                    />
                  ))
                : null}
              {f.side
                ? BUTTONS.filter((b) => b.side === f.side).map((b) => {
                    // the left side runs bottom to top in its own frame
                    const top = f.side === 'left' ? H - R - b.y1 : b.y0 - R
                    return (
                      <span
                        key={b.y0}
                        className="absolute rounded-[4px]"
                        style={{
                          left: T * 0.24,
                          width: T * 0.52,
                          top: top + 0.75,
                          height: b.y1 - b.y0,
                          transform: 'translateZ(2.5px)',
                          background: `linear-gradient(0deg, rgb(255 255 255 / 0.08), rgb(255 255 255 / 0.08)), ${look.button(f.side!, (b.y0 + b.y1) / 2)}`,
                          boxShadow: '0 0 0 1px rgb(3 6 14 / 0.6)',
                        }}
                      />
                    )
                  })
                : null}
            </div>
          ))}

          {/* the front: metal rim, black glass, the screen, and the glass's sheen over all of it */}
          <div
            className="absolute inset-0 rounded-[60px]"
            style={{ transform: `translateZ(${T / 2}px)`, backfaceVisibility: 'hidden', background: look.rim.outer }}
          >
            <div className="absolute rounded-[58.5px]" style={{ inset: 1.5, background: look.rim.inner }} />
            <div className="absolute rounded-[56px] bg-[#04060a]" style={{ inset: RIM }} />
            <div className="absolute overflow-hidden rounded-[48px] bg-page" style={{ inset: INSET }}>
              {children}
              <div aria-hidden className="absolute left-1/2 top-3 z-20 h-[34px] w-[120px] -translate-x-1/2 rounded-full bg-black" />
            </div>
            <div
              aria-hidden
              className="absolute rounded-[56px]"
              style={{
                inset: RIM,
                background:
                  'linear-gradient(115deg, rgb(255 255 255 / 0.16) 0%, rgb(255 255 255 / 0.06) 22%, rgb(255 255 255 / 0) 44%)',
              }}
            />
          </div>
        </div>
      </div>
    </>
  )
}
