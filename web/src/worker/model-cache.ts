// Keep just one revision of the public graph per installation. A new
// build replaces the old bytes at the same key. No photo enters storage.
function stored(key: string, bytes?: ArrayBuffer) {
  return new Promise<ArrayBuffer | undefined>((resolve, reject) => {
    const open = indexedDB.open('before-you-post-town', 1)
    let expired = false
    function unavailable() {
      clearTimeout(limit)
      expired = true
      reject(new Error('Model storage unavailable'))
    }
    // A locked database must not hold up photo processing indefinitely.
    const limit = setTimeout(unavailable, 2000)
    open.onblocked = open.onerror = unavailable
    open.onupgradeneeded = () => open.result.createObjectStore('weights')
    open.onsuccess = () => {
      const db = open.result
      try {
        if (expired) return
        const tx = db.transaction('weights', bytes ? 'readwrite' : 'readonly')
        const store = tx.objectStore('weights')
        const request = bytes ? store.put(bytes, key) : store.get(key)
        tx.onabort = unavailable
        tx.oncomplete = () => {
          clearTimeout(limit)
          resolve(request.result instanceof ArrayBuffer ? request.result : undefined)
        }
      } catch {
        unavailable()
      } finally {
        db.close()
      }
    }
  })
}

export async function townWeights(base: string, digest: string) {
  const key = new URL('town.onnx', base)
  if (key.origin !== location.origin || !digest) throw new Error('Invalid town model')
  async function matches(data: ArrayBuffer) {
    const hash = await crypto.subtle.digest('SHA-256', data)
    return btoa(String.fromCharCode(...new Uint8Array(hash))) === digest
  }
  let cache = !!globalThis.crypto?.subtle
  if (cache) {
    try {
      const saved = await stored(key.href)
      if (saved && (await matches(saved))) return new Uint8Array(saved)
    } catch {
      cache = false
    }
  }

  const url = new URL(key)
  url.searchParams.set('v', digest)
  const response = await fetch(url, {
    mode: 'same-origin',
    cache: cache ? 'no-store' : 'default',
    integrity: 'sha256-' + digest,
  })
  if (!response.ok) throw new Error('Invalid town model')
  const data = await response.arrayBuffer()
  if (globalThis.crypto?.subtle && !(await matches(data))) throw new Error('Invalid town model')
  // A full disk should not prevent the current check from finishing.
  if (cache) await stored(key.href, data).catch(() => undefined)
  return new Uint8Array(data)
}
