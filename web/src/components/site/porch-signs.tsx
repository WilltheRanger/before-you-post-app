import * as React from 'react'
import signFrom from '@/assets/photos/night/sign-from.webp'
import signTo from '@/assets/photos/night/sign-to.webp'
import crossFrom from '@/assets/photos/night/cross-from.webp'
import crossTo from '@/assets/photos/night/cross-to.webp'
import numberFrom from '@/assets/photos/night/number-from.webp'
import numberTo from '@/assets/photos/night/number-to.webp'

/*
  The porch photo's three clues as real pieces: the two street signs turn on their pole and the house
  number turns over on the wall, each with its stand-in on the back. Everything is placed in the
  photo's own pixels (928 by 1152), so a parent only has to scale the box.

  The camera is the photo's: its distance and vanishing point were solved from the four corners of
  the small sign, which stands square to the big one. So at rest every piece lies exactly over its
  own pixels, and half a turn later it lies exactly over the fixed photo's.
*/
export const PORCH = { w: 928, h: 1152 }
export type PorchClue = 'street' | 'corner' | 'door'

const POLE = 186
const CAMERA = { perspective: '1140.4px', perspectiveOrigin: '463.8px 563.6px' }
const SIGN = { left: 25, top: 237, width: 327, height: 81.5 }
const CROSS = { left: 30.6, top: 325.2, width: 296.2, height: 72.6 }
const NUMBER = { left: 663.33, top: 555.33, width: 65.33, height: 29.33 }

const SIGNS: { id: PorchClue; src: string; box: typeof SIGN; at: number }[] = [
  { id: 'street', src: signFrom, box: SIGN, at: 0 },
  { id: 'street', src: signTo, box: SIGN, at: 180 },
  { id: 'corner', src: crossFrom, box: CROSS, at: 89.69 },
  { id: 'corner', src: crossTo, box: CROSS, at: 269.69 },
]

/** `turns` counts half turns: even shows the original names, odd the stand-ins. It only ever goes up,
    so the signs keep turning the same way. */
export function PorchSigns({
  turns,
  look,
  duration = 1300,
}: {
  turns: number
  look?: (id: PorchClue) => React.CSSProperties
  duration?: number
}) {
  const turn = (delay: number): React.CSSProperties => ({
    transformStyle: 'preserve-3d',
    transition: `transform ${duration}ms cubic-bezier(0.5, 0, 0.12, 1) ${delay}ms`,
  })
  return (
    <div aria-hidden className="pointer-events-none absolute left-0 top-0" style={{ width: PORCH.w, height: PORCH.h, ...CAMERA }}>
      <div className="absolute inset-0" style={{ ...turn(0), transformOrigin: `${POLE}px 50%`, transform: `rotateY(${turns * 180}deg)` }}>
        {SIGNS.map(({ id, src, box, at }) => (
          <img
            key={src}
            src={src}
            alt=""
            draggable={false}
            className="absolute max-w-none select-none [backface-visibility:hidden]"
            style={{ ...box, transformOrigin: `${POLE - box.left}px 50%`, transform: `rotateY(${at}deg)`, ...look?.(id) }}
          />
        ))}
      </div>
      <div className="absolute" style={{ ...NUMBER, ...turn(180), transform: `rotateX(${turns * -180}deg)` }}>
        {[numberFrom, numberTo].map((src, i) => (
          <img
            key={src}
            src={src}
            alt=""
            draggable={false}
            className="absolute inset-0 size-full max-w-none select-none [backface-visibility:hidden]"
            style={{ transform: `rotateX(${i * 180}deg)`, ...look?.('door') }}
          />
        ))}
      </div>
    </div>
  )
}
