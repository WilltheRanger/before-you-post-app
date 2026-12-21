import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import * as ort from 'onnxruntime-web/wasm'
import { contextual } from '../src/worker/town.ts'

const side = 256
const area = side * side

function example(signal) {
  const data = new Float32Array(3 * area)
  for (let y = 0; y < side; y++) {
    for (let x = 0; x < side; x++) {
      let colour = [125 + y / 3, 172 + y / 5, 203 + y / 7]
      if (signal) {
        if (y > 123 && Math.abs(x - 128) <= 3) colour = [81, 84, 84]
        if (y >= 44 && y < 137 && x >= 111 && x < 146) colour = [34, 33, 35]
        for (const [row, lens] of [
          [62, [238, 38, 27]],
          [90, [80, 71, 38]],
          [118, [26, 61, 51]],
        ]) {
          if ((x - 128) ** 2 + (y - row) ** 2 <= 11 ** 2) colour = lens
        }
      }
      for (let c = 0; c < 3; c++) data[c * area + y * side + x] = colour[c] / 255
    }
  }
  return new ort.Tensor('float32', data, [1, 3, side, side])
}

test('a new graph changes the worker cache key and its integrity check together', async () => {
  const { default: configure } = await import('../vite.config.ts')
  const graph = await readFile(new URL('../public/town.onnx', import.meta.url))
  const digest = createHash('sha256').update(graph).digest('base64')
  const build = configure({ mode: 'test' })
  assert.equal(build.define['import.meta.env.TOWN_SHA256'], JSON.stringify(digest))
  const headers = await readFile(new URL('../public/_headers', import.meta.url), 'utf8')
  const rule = headers.split('\n/town.onnx\n')[1]?.split('\n/')[0]
  assert.match(rule ?? '', /Cache-Control: public, max-age=604800/)
})

test('the bundled model runs in single-threaded WebAssembly, rejects sky and outlines a traffic light', async () => {
  const graph = await readFile(new URL('../public/town.onnx', import.meta.url))
  assert.ok(graph.length < 25 * 1024 * 1024)
  ort.env.wasm.numThreads = 1
  ort.env.wasm.wasmPaths = new URL('../public/models/', import.meta.url).href
  const session = await ort.InferenceSession.create(graph, { executionProviders: ['wasm'] })
  try {
    async function detect(signal) {
      const image = example(signal)
      const { masks, patch, local, scene, recognition } = await session.run({ image })
      for (const output of [masks, patch, local, recognition]) assert.deepEqual(output?.dims, [1, 6, 64, 64])
      assert.deepEqual(scene.dims, [1, 5])
      return contextual(masks.data, patch.data, local.data, scene.data, recognition.data, image.data)
    }
    assert.deepEqual(await detect(false), [])
    const hits = await detect(true)
    assert.ok(hits.some((h) => h.kind === 'signal' && h.mask[22 * 64 + 32]))
    assert.ok(hits.every((h) => !h.mask[5 * 64 + 32]))
  } finally {
    await session.release()
  }
})
