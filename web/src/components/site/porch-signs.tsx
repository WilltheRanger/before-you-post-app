import * as React from 'react'
import signFrom from '@/assets/photos/night/sign-from.webp'
import signTo from '@/assets/photos/night/sign-to.webp'
import crossFrom from '@/assets/photos/night/cross-from.webp'
import crossTo from '@/assets/photos/night/cross-to.webp'
import numberFrom from '@/assets/photos/night/number-from.webp'
import numberTo from '@/assets/photos/night/number-to.webp'

/*
  The porch photo's three clues as loose pieces, so each can be lit on its own: the originals, or their
  stand-ins. Everything is placed in the photo's own pixels (928 by 1152), so a parent only has to scale
  the box. The small sign stands square to the big one, so it is seen from almost edge on: the camera's
  distance and vanishing point were solved from its four corners. Every piece lies exactly over its
  own pixels.
*/
export const PORCH = { w: 928, h: 1152 }
export type PorchClue = 'street' | 'corner' | 'door'

const CAMERA = { perspective: '1140.4px', perspectiveOrigin: '463.8px 563.6px' }
const PIECES: { id: PorchClue; from: string; to: string; box: React.CSSProperties }[] = [
  { id: 'street', from: signFrom, to: signTo, box: { left: 25, top: 237, width: 327, height: 81.5 } },
  { id: 'corner', from: crossFrom, to: crossTo, box: { left: 30.6, top: 325.2, width: 296.2, height: 72.6, transformOrigin: '155.4px 50%', transform: 'rotateY(89.69deg)' } },
  { id: 'door', from: numberFrom, to: numberTo, box: { left: 662.33, top: 554.33, width: 67.33, height: 31.33 } },
]

export function PorchSigns({ fixed = false, look }: { fixed?: boolean; look?: (id: PorchClue) => React.CSSProperties }) {
  return (
    <div aria-hidden className="pointer-events-none absolute left-0 top-0" style={{ width: PORCH.w, height: PORCH.h, ...CAMERA }}>
      {PIECES.map(({ id, from, to, box }) => (
        <img key={id} src={fixed ? to : from} alt="" draggable={false} className="absolute max-w-none select-none" style={{ ...box, ...look?.(id) }} />
      ))}
    </div>
  )
}
