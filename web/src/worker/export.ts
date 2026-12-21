// The server exports one upright baseline JPEG. Check before decoding or
// offering those exact bytes to Share. Re-encoding them on the phone would
// invalidate both the model check and the social-compression test.
export async function plainExport(jpeg: Blob, width: number, height: number) {
  if (jpeg.type !== 'image/jpeg' || !jpeg.size || jpeg.size > 15 * 1024 * 1024) return false
  const frame = exportFrame(new Uint8Array(await jpeg.arrayBuffer()))
  return !!frame && frame.width === width && frame.height === height
}
export function exportFrame(bytes: Uint8Array) {
  if (!bytes.length || bytes.length > 15 * 1024 * 1024) return false
  const word = (i: number) => bytes[i] * 256 + bytes[i + 1]
  if (word(0) !== 0xffd8 || word(bytes.length - 2) !== 0xffd9) return false
  let frame: { width: number; height: number } | undefined,
    jfif = false
  for (let i = 2; i + 4 < bytes.length; ) {
    if (bytes[i++] !== 255) return false
    const marker = bytes[i++],
      size = word(i)
    if (size < 2 || i + size > bytes.length) return false
    if (marker === 0xe0) {
      // Only the thumbnail-free JFIF header. Reject extra application markers,
      // including EXIF, XMP, JUMBF, colour profiles and comments.
      if (
        jfif ||
        size !== 16 ||
        word(i + 14) !== 0 ||
        ![74, 70, 73, 70, 0].every((b, k) => bytes[i + 2 + k] === b)
      )
        return false
      jfif = true
    } else if (marker === 0xc0) {
      if (frame || size !== 17 || bytes[i + 2] !== 8 || bytes[i + 7] !== 3) return false
      const height = word(i + 3),
        width = word(i + 5)
      if (Math.min(width, height) < 16 || width * height > 48_000_000) return false
      frame = { width, height }
    } else if (marker === 0xda) {
      if (!frame || !jfif || size !== 12 || i + size >= bytes.length - 2) return false
      // In a single entropy-coded scan 0xff is escaped as 0xff00.
      for (let j = i + size; j < bytes.length - 2; j++) {
        if (bytes[j] === 255 && bytes[++j] !== 0) return false
      }
      return frame
    } else if (marker !== 0xdb && marker !== 0xc4) return false
    i += size
  }
  return false
}
