// Exercise the production thresholds and connectivity on probability maps
// from Python. With --wasm, run the bundled phone runtime on RGB instead.
// Input and output are binary pipes. No example is written to disk.
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { applyTown, components, contextual, townWindows } from '../web/src/worker/town.ts'

const data = readFileSync(0)
const size = 64 * 64
const pixels = 256 * 256
const classes = ['background', 'bin', 'mailbox', 'meter', 'sign', 'signal']
const context = process.argv.includes('--context')
const wasm = process.argv.indexOf('--wasm')
const paint = process.argv.includes('--paint')
const views = context ? 3 : 1 + townWindows.length
const floats = size * classes.length
const kinds = classes.length - 1
const hints = process.argv.includes('--containers') ? kinds + 1 : process.argv.includes('--recognition') ? kinds : 0
const hintOffset = floats * views + (context ? kinds : 0)
const rgbOffset = hintOffset + hints * size
const withRGB = process.argv.includes('--rgb')
const bytes = wasm >= 0 ? pixels * 3 * (context ? 1 : views) : (rgbOffset + (withRGB ? pixels * 3 : 0)) * 4
if (!data.length || data.length % bytes) throw new Error('Truncated town evaluation batch')

function labels(hits) {
  const out = Buffer.alloc(size)
  for (const hit of hits) {
    const code = classes.indexOf(hit.kind)
    for (let j = 0; j < size; j++) if (hit.mask[j]) out[j] = code
  }
  return out
}

function raw(masks) {
  const out = Buffer.alloc(size)
  for (let i = 0; i < size; i++)
    for (let k = 1; k < classes.length; k++) if (masks[k * size + i] > masks[out[i] * size + i]) out[i] = k
  return out
}

// Evaluate normal recolouring and count Max fill proposals separately.
// Return the accepted masks separately so review-only shapes cannot count as edits.
function changes(start, hits) {
  const source = { data: new Uint8ClampedArray(4 * pixels), width: 256, height: 256 }
  for (let i = 0; i < pixels; i++) {
    for (let c = 0; c < 3; c++) source.data[4 * i + c] = data[start + 3 * i + c]
    source.data[4 * i + 3] = 255
  }
  const output = source.data.slice()
  const result = applyTown(source, output, hits, false, 0.25)
  const max = applyTown(source, source.data.slice(), hits, true, 0.25)
  const bytes = Buffer.alloc(pixels + 8)
  bytes[0] = result.recoloured.length
  bytes[1] = max.filled.length
  // A boundary should follow a material change. Count horizontal and
  // vertical pairs where the source was smooth (all channels within 6)
  // but the applied colour shift jumps by 12 or more on any channel.
  function sharp(a, b) {
    let peak = 0
    for (let c = 0; c < 3; c++) {
      const before = source.data[a + c] - source.data[b + c]
      if (Math.abs(before) > 6) return 0
      peak = Math.max(peak, Math.abs(output[a + c] - output[b + c] - before))
    }
    return Number(peak >= 12)
  }
  let light = 0,
    transitions = 0
  for (let i = 0; i < pixels; i++) {
    const j = 4 * i
    const r = output[j] - source.data[j]
    const g = output[j + 1] - source.data[j + 1]
    const b = output[j + 2] - source.data[j + 2]
    bytes[8 + i] = Math.max(Math.abs(r), Math.abs(g), Math.abs(b))
    if (i % 256) transitions += sharp(j, j - 4)
    if (i >= 256) transitions += sharp(j, j - 4 * 256)
    light = Math.max(light, Math.abs(2126 * r + 7152 * g + 722 * b))
  }
  bytes.writeUInt16LE(light, 2)
  bytes.writeUInt32LE(transitions, 4)
  return Buffer.concat([bytes, labels(result.recoloured)])
}

async function runGraph(path) {
  const require = createRequire(new URL('../web/package.json', import.meta.url))
  const ort = require('onnxruntime-web/wasm')
  ort.env.wasm.numThreads = 1
  ort.env.wasm.wasmPaths = new URL('../web/public/models/', import.meta.url).href
  const session = await ort.InferenceSession.create(readFileSync(path), { executionProviders: ['wasm'] })
  const rgb = new Float32Array(pixels * 3)
  const image = new ort.Tensor('float32', rgb, [1, 3, 256, 256])
  async function predict(start) {
    for (let i = 0; i < pixels; i++) for (let c = 0; c < 3; c++) rgb[c * pixels + i] = data[start + 3 * i + c] / 255
    return session.run({ image })
  }
  try {
    for (let i = 0; i < data.length; i += bytes) {
      const { masks, patch, local, scene, recognition } = await predict(i)
      process.stdout.write(raw(masks.data))
      let hits
      if (context) hits = contextual(masks.data, patch.data, local.data, scene.data, recognition?.data, rgb)
      else {
        const windows = []
        if (masks.data.subarray(size).some((p) => p > 0.6))
          for (let v = 1; v < views; v++) windows.push((await predict(i + v * pixels * 3)).masks.data)
        hits = components(masks.data, windows)
      }
      process.stdout.write(labels(hits))
      if (paint) process.stdout.write(changes(i, hits))
    }
  } finally {
    await session.release()
  }
}

if (wasm >= 0) await runGraph(process.argv[wasm + 1])
else {
  for (let i = 0; i < data.length; i += bytes) {
    const offset = data.byteOffset + i
    const [base, ...tiles] = Array.from(
      { length: views },
      (_, v) => new Float32Array(data.buffer, offset + v * floats * 4, floats),
    )
    const hits = context
      ? contextual(
          base,
          tiles[0],
          tiles[1],
          new Float32Array(data.buffer, offset + 3 * floats * 4, classes.length - 1),
          hints ? new Float32Array(data.buffer, offset + 4 * hintOffset, hints * size) : undefined,
          withRGB ? new Float32Array(data.buffer, offset + 4 * rgbOffset, pixels * 3) : undefined,
        )
      : components(base, tiles)
    process.stdout.write(labels(hits))
  }
}
