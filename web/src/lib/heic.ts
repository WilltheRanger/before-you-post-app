/*
  iPhone photos (HEIC) in the browsers that can't open them. Safari can; Chrome, Edge and Firefox
  can't. When one is picked there, a decoder (libheif, 1.5 MB) comes from our own site and opens the
  photo on this device, in the background. The photo isn't sent anywhere for it.
*/

const BRANDS = ['heic', 'heix', 'heim', 'heis', 'hevc', 'hevx', 'mif1', 'msf1']
const LONGEST_MS = 60_000 // a 48 MP photo takes a few seconds, so past this something went wrong

/* Told by the file's first bytes: photos that were sent around often lose their name and type. */
export async function isHeic(file: Blob) {
  const head = await file.slice(4, 12).text()
  return head.startsWith('ftyp') && BRANDS.includes(head.slice(4))
}

const ascii = (words: string) => Array.from(words, (c) => c.charCodeAt(0))

/*
  The same file, with a shorter list of formats at its start. exifr reads the saved location, and it
  takes a HEIC for something else when that list is long, as on the iPhone 17. The rest of the list
  becomes an empty box, so everything after it stays where the file says it is.
*/
export async function shortFormatList(file: Blob) {
  const start = new DataView(await file.slice(0, 16).arrayBuffer())
  const size = start.byteLength === 16 ? start.getUint32(0) : 0
  if (size < 28 || size > 1024 || !(await isHeic(file))) return file
  const box = new Uint8Array(size)
  const words = new DataView(box.buffer)
  box.set(new Uint8Array(start.buffer))
  words.setUint32(0, 20)
  box.set(ascii('heic'), 16)
  words.setUint32(20, size - 20)
  box.set(ascii('free'), 24)
  return new Blob([box, file.slice(size)])
}

/* iPhones save Display P3 colours and say so in the file; read as plain sRGB they would look dull. */
export function isDisplayP3(file: Uint8Array) {
  const holds = (words: number[]) => {
    const [first] = words
    for (let at = file.indexOf(first); at >= 0; at = file.indexOf(first, at + 1))
      if (words.every((b, i) => file[at + i] === b)) return true
    return false
  }
  return (
    holds(ascii('Display P3').flatMap((c, i) => (i ? [0, c] : [c]))) || // a colour profile's name, in UTF-16
    holds([...ascii('nclx'), 0, 12]) // or the standard's number for the same colours
  )
}

/* The photo upright, as a JPEG with its long side at most `edge` pixels. */
export async function jpegFromHeic(file: Blob, edge: number) {
  const bytes = new Uint8Array(await file.arrayBuffer())
  const worker = new Worker(new URL('./heic.worker.ts', import.meta.url), { type: 'module' })
  return new Promise<Blob | null>((resolve) => {
    worker.onmessage = (e: MessageEvent<Blob | null>) => resolve(e.data)
    worker.onerror = () => resolve(null)
    setTimeout(resolve, LONGEST_MS, null)
    worker.postMessage({ bytes, edge, p3: isDisplayP3(bytes) }, [bytes.buffer])
  }).finally(() => worker.terminate()) // and the memory it used goes with it
}
