import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import test from 'node:test'
import { townWeights } from '../src/worker/model-cache.ts'

const base = 'https://example.test/preview/'
const checksum = (bytes) => createHash('sha256').update(bytes).digest('base64')

function worker(t) {
  const assets = new Map(),
    calls = []
  const graph = new Uint8Array([10, 20, 30])
  const cache = {
    get(key) {
      return { result: assets.get(key)?.slice(0) }
    },
    put(data, key) {
      assets.set(key, data.slice(0))
      return {}
    },
  }
  const storage = {
    open() {
      const request = {
        result: {
          createObjectStore() {},
          transaction() {
            const tx = { objectStore: () => cache }
            queueMicrotask(() => tx.oncomplete?.())
            return tx
          },
          close() {},
        },
      }
      queueMicrotask(() => request.onsuccess())
      return request
    },
  }
  globalThis.location = new URL(base)
  globalThis.indexedDB = storage
  t.after(() => {
    delete globalThis.indexedDB
    delete globalThis.location
  })
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    calls.push({ url, options })
    return new Response(graph)
  })
  return { assets, cache, storage, calls, graph }
}

test('successive photos reuse only verified public weights and replace stale or damaged bytes', async (t) => {
  const { graph, assets, calls } = worker(t)
  const digest = checksum(graph)
  assert.deepEqual(await townWeights(base, digest), graph)
  assert.deepEqual(await townWeights(base, digest), graph)
  assert.equal(calls.length, 1)
  assert.deepEqual([...assets.keys()], [base + 'town.onnx'])
  assert.equal(calls[0].url.searchParams.get('v'), digest)
  assert.equal(calls[0].options.mode, 'same-origin')
  assets.set(base + 'town.onnx', new Uint8Array([10, 21, 30]).buffer)
  assert.deepEqual(await townWeights(base, digest), graph)
  assert.equal(calls.length, 2)
  graph[2]++
  assert.deepEqual(await townWeights(base, checksum(graph)), graph)
  assert.equal(calls.length, 3)
  assert.notEqual(calls[0].url.href, calls[2].url.href)
  assert.equal(assets.size, 1)
})

test('denied storage and an exhausted quota still allow on-device detection', async (t) => {
  const { graph, calls, cache, storage } = worker(t)
  cache.put = () => {
    throw new Error('quota')
  }
  assert.deepEqual(await townWeights(base, checksum(graph)), graph)
  storage.open = () => {
    throw new Error('storage disabled')
  }
  assert.deepEqual(await townWeights(base, checksum(graph)), graph)
  assert.equal(calls.length, 2)
})

test('reject a different host or a corrupted download without caching it', async (t) => {
  const { graph, calls, assets } = worker(t)
  await assert.rejects(townWeights('https://other.test/', checksum(graph)))
  assert.equal(calls.length, 0)
  await assert.rejects(townWeights(base, checksum(new Uint8Array([11, 20, 30]))))
  assert.equal(calls.length, 1)
  assert.equal(assets.size, 0)
})
