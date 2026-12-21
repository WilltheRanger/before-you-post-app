import { randomUUID } from 'node:crypto'
import { mkdir, readFile, rename, unlink, writeFile } from 'node:fs/promises'
import { join } from 'node:path'

// Dev, build and test can share a live model directory. Existing readers
// should finish with the original bytes even during an upgrade. Stage the
// replacement outside public/ so a concurrent build cannot bundle the draft.
export async function install(file, bytes, stage) {
  try {
    if ((await readFile(file)).equals(bytes)) return
  } catch (error) {
    if (error.code !== 'ENOENT') throw error
  }
  await mkdir(stage, { recursive: true })
  const pending = join(stage, randomUUID())
  try {
    await writeFile(pending, bytes, { flag: 'wx' })
    await rename(pending, file)
  } catch (error) {
    if (error.code !== 'EEXIST') await unlink(pending).catch(() => {})
    throw error
  }
}
