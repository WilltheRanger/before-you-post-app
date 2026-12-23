import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import test from 'node:test'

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
})

// the browser's storage, as far as the app uses it. Built without a server, an account lives in it alone.
const kept = new Map()
Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: { getItem: (key) => kept.get(key) ?? null, setItem: (key, value) => void kept.set(key, String(value)) },
})

const { createAccount, deleteAccount, deleteSaved, savePhoto } = await import('../src/lib/account.ts')
const fixed = { kind: 'photo', aspect: '4 / 5', after: 'far', sample: 'porch' }

test('deleting the account leaves nothing of it in this browser', async () => {
  await createAccount('ana@example.com')
  await savePhoto(fixed)
  assert.match(kept.get('byp-saved'), /ana@example\.com/)
  await deleteAccount()
  for (const [key, value] of kept) assert.doesNotMatch(value, /ana@example\.com/, key)
})

test('an address is no longer kept with the saved photos once its last one is deleted', async () => {
  await createAccount('ben@example.com')
  const { id } = await savePhoto(fixed)
  assert.match(kept.get('byp-saved'), /ben@example\.com/)
  await deleteSaved(id)
  assert.doesNotMatch(kept.get('byp-saved'), /ben@example\.com/)
})
