/*
  The photo the person picked, and the copy of it that is sent. The copy is drawn again from the
  picture, so it holds the picture and nothing else: the location, the time and the camera saved in
  the file never leave this device.
*/

import { isHeic, jpegFromHeic } from './heic.ts'

export const MAX_MB = 40 // more than a phone's camera saves; a much bigger one can stall the browser

const LONG_EDGE = 2048 // the server works at this size, so more pixels would only slow the upload

/** Why a file can't be the photo, before anything opens it. An empty one is mostly a photo that is still online. */
export function refusal({ size }: Blob) {
  if (!size) return 'That file is empty. If the photo is kept online, download it first.'
  if (size > MAX_MB * 1024 * 1024) return `Choose a photo up to ${MAX_MB} MB.`
}

/* The photo as this browser shows it, upright; null when it can't open the file. */
function openPhoto(url: string) {
  return new Promise<HTMLImageElement | null>((resolve) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => resolve(null)
    img.src = url
  })
}

/*
  A photo somebody picked, as this browser can show it: the file itself, or a JPEG made here from an
  iPhone's HEIC. That takes a moment, so `slow` is told first. Null when neither works.
*/
export async function openPicked(file: Blob, slow: () => void) {
  const shown = async (photo: Blob) => {
    const url = URL.createObjectURL(photo)
    const img = await openPhoto(url)
    if (!img) URL.revokeObjectURL(url)
    return img && { photo, url, size: [img.naturalWidth, img.naturalHeight] as [number, number] }
  }
  const asItIs = await shown(file)
  if (asItIs) return asItIs
  try {
    if (!(await isHeic(file))) return null
    slow()
    const jpeg = await jpegFromHeic(file, LONG_EDGE)
    return jpeg && (await shown(jpeg))
  } catch {
    return null
  }
}

/*
  The copy, from the photo itself and not from the address the page shows it at: Safari on an iPhone
  can paint nothing of a photo that is just coming on the screen (seen on iOS 26.5), and it says nothing.
*/
export async function copyToSend(photo: Blob): Promise<{ photo: Blob; size: [number, number] } | null> {
  const url = URL.createObjectURL(photo)
  try {
    const img = await openPhoto(url)
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    if (!img || !ctx) return null
    const { naturalWidth: w, naturalHeight: h } = img
    const scale = Math.min(1, LONG_EDGE / Math.max(w, h))
    canvas.width = Math.max(1, Math.round(w * scale))
    canvas.height = Math.max(1, Math.round(h * scale))
    // strict protection against fingerprinting (Tor Browser) hands a page made-up pixels, and those would be sent
    ctx.fillStyle = '#2468ac'
    ctx.fillRect(0, 0, 1, 1)
    const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data
    if (Math.abs(r - 0x24) + Math.abs(g - 0x68) + Math.abs(b - 0xac) > 24) return null
    ctx.clearRect(0, 0, 1, 1)
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    // an empty copy has no clues to find, so it could pass
    const { data } = ctx.getImageData(0, 0, canvas.width, canvas.height)
    if (!data.some((v, i) => i % 4 === 3 && v > 0)) return null
    // a JPEG has no see-through parts: without a ground behind it, a PNG's would turn black
    ctx.globalCompositeOperation = 'destination-over'
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    const copy = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.95))
    return copy && { photo: copy, size: [canvas.width, canvas.height] }
  } finally {
    URL.revokeObjectURL(url)
  }
}
