// Exercise the exact production thresholds and connectivity code. Receives
// scores over stdin, emits a class id at every 64 x 64 output cell.
import { readFileSync } from 'node:fs'
import { components, townWindows } from '../web/src/worker/town.ts'

const data = readFileSync(0)
const size = 64 * 64
const labels = ['background', 'bin', 'mailbox', 'meter', 'sign', 'signal']
const views = 1 + townWindows.length
const floats = size * labels.length
const bytes = floats * views * 4
if (data.length % bytes) throw new Error('Truncated probability map')
const out = Buffer.alloc((data.length / bytes) * size)
for (let i = 0; i < data.length / bytes; i++) {
  const [base, ...tiles] = Array.from(
    { length: views },
    (_, v) => new Float32Array(data.buffer, data.byteOffset + i * bytes + v * floats * 4, floats),
  )
  for (const hit of components(base, tiles)) {
    for (let j = 0; j < size; j++) if (hit.mask[j]) out[i * size + j] = labels.indexOf(hit.kind)
  }
}
process.stdout.write(out)
