/*
  The photo the person picked, and the copy of it that is sent. The copy is drawn again from the
  picture, so it holds the picture and nothing else: the location, the time and the camera saved in
  the file never leave this device.
*/

export const MAX_MB = 40 // more than a phone's camera saves; a much bigger one can stall the browser

const LONG_EDGE = 2048 // the server works at this size, so more pixels would only slow the upload

/* The photo as this browser shows it, upright; null when it can't open the file. */
export function openPhoto(url: string) {
  return new Promise<HTMLImageElement | null>((resolve) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => resolve(null)
    img.src = url
  })
}

export async function copyToSend(url: string): Promise<Blob | null> {
  const img = await openPhoto(url)
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  if (!img || !ctx) return null
  const { naturalWidth: w, naturalHeight: h } = img
  const scale = Math.min(1, LONG_EDGE / Math.max(w, h))
  canvas.width = Math.max(1, Math.round(w * scale))
  canvas.height = Math.max(1, Math.round(h * scale))
  // a JPEG has no see-through parts: without a ground, a PNG's would turn black
  ctx.fillStyle = '#fff'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
  return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.95))
}
