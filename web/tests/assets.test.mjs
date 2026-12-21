import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtemp, open, readFile, readdir, rm, stat } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { install } from '../scripts/install.mjs'

test('an in-flight model read stays complete across updates and identical builds do no writes', async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'phone-assets-'))
  t.after(() => rm(dir, { recursive: true }))
  const asset = join(dir, 'detector.wasm')
  const stage = join(dir, 'staging')
  const before = Buffer.alloc(8192, 1),
    after = Buffer.alloc(4096, 2)
  await install(asset, before, stage)
  const reader = await open(asset, 'r')
  try {
    const first = await reader.stat()
    await install(asset, Buffer.from(before), stage)
    assert.equal((await stat(asset)).ino, first.ino)
    await install(asset, after, stage)
    assert.deepEqual(await readFile(asset), after)
    assert.deepEqual(await reader.readFile(), before)
    assert.deepEqual(await readdir(stage), [])
  } finally {
    await reader.close()
  }
})
