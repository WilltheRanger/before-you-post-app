/*
  How a fixed photo leaves the page: through the device's share sheet, or as a download. Pressed twice in one go,
  either happens once.
*/
const TWICE_MS = 1000

let asked = -Infinity

/** What came of the share sheet. `left`: closed again, or it is just opening because of an earlier press. */
export async function share(file: File): Promise<'shared' | 'left' | 'refused'> {
  const again = performance.now() - asked < TWICE_MS
  asked = performance.now()
  try {
    await navigator.share({ files: [file] })
    return 'shared'
  } catch (e) {
    const why = e instanceof DOMException ? e.name : ''
    return why === 'AbortError' || (why === 'InvalidStateError' && again) ? 'left' : 'refused'
  }
}

let last = { url: '', time: -Infinity }

/** False when it is being saved already. */
export function download(url: string, name: string) {
  const time = performance.now()
  const again = url === last.url && time - last.time < TWICE_MS
  last = { url, time }
  if (again) return false
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  return true
}
