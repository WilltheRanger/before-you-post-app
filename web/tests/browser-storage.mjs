import { registerHooks } from 'node:module'

// lib/account.ts names its neighbours without ".ts" and the samples name their pictures by an alias, as the
// build allows. Here a neighbour gets its ".ts" back, and a picture is its own address.
const sources = new URL('../src/', import.meta.url).href
registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier.startsWith('@/assets/'))
      return { url: `data:text/javascript,${encodeURIComponent(`export default ${JSON.stringify(specifier)}`)}`, shortCircuit: true }
    const neighbour = specifier.startsWith('.') && !/\.\w+$/.test(specifier) && context.parentURL?.startsWith(sources)
    return nextResolve(neighbour ? `${specifier}.ts` : specifier, context)
  },
  load(url, context, nextLoad) {
    const loaded = nextLoad(url, context)
    if (!server.address || url !== `${sources}lib/server.ts`) return loaded
    return { ...loaded, source: `import.meta.env = { VITE_API_BASE_URL: ${JSON.stringify(server.address)} };${loaded.source}` }
  },
})

/** Set before the app's code is imported, for a build that is connected to a server. */
export const server = { address: '' }

// the browser's storage, as far as the app uses it: localStorage, and one IndexedDB store for the files
export const kept = new Map()
export const files = new Map()
// localStorage takes nothing more; IndexedDB does nothing; the browser has closed it, and it must be opened again
export const trouble = { full: false, stuck: false, closed: false }

const set = (name, value) => Object.defineProperty(globalThis, name, { configurable: true, value })
set('localStorage', {
  getItem: (key) => kept.get(key) ?? null,
  setItem: (key, value) => {
    if (trouble.full) throw new Error('full')
    kept.set(key, String(value))
  },
})

const db = {
  createObjectStore() {},
  transaction() {
    if (trouble.closed) throw new DOMException('The database connection is closing.', 'InvalidStateError')
    const tx = {}
    const work = []
    const ask = (run) => {
      const request = {}
      work.push(() => (request.result = run()))
      return request
    }
    tx.objectStore = () => ({
      put: (kept, id) => {
        if (kept instanceof Blob) throw new DOMException('BlobURLs are not yet supported.', 'DataCloneError') // as Safari in a private window
        return ask(() => files.set(id, kept))
      },
      get: (id) => ask(() => files.get(id)),
      delete: (id) => ask(() => files.delete(id)),
    })
    setTimeout(() => {
      if (trouble.stuck) return tx.onabort()
      work.forEach((run) => run())
      tx.oncomplete()
    })
    return tx
  },
}
set('indexedDB', {
  open() {
    trouble.closed = false
    const request = { result: db }
    queueMicrotask(() => {
      request.onupgradeneeded()
      request.onsuccess()
    })
    return request
  },
})
