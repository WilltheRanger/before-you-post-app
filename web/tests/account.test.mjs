import assert from 'node:assert/strict'
import test from 'node:test'
import { files, kept, trouble } from './browser-storage.mjs'

// built without a server, an account lives in this browser alone
const { createAccount, deleteAccount, deleteAllSaved, deleteSaved, savePhoto } = await import('../src/lib/account.ts')
const fixed = { kind: 'photo', aspect: '4 / 5', after: 'far', sample: 'porch' }
const own = () => ({ kind: 'photo', aspect: '4 / 5', after: 'far', file: new Blob(['a photo']) })
const listed = () => Object.values(JSON.parse(kept.get('byp-saved') ?? '{}')).flat()

test('deleting the account leaves nothing of it in this browser', async () => {
  await createAccount('ana@example.com')
  await savePhoto(fixed)
  await savePhoto(own())
  assert.match(kept.get('byp-saved'), /ana@example\.com/)
  await deleteAccount()
  for (const [key, value] of kept) assert.doesNotMatch(value, /ana@example\.com/, key)
  assert.equal(files.size, 0)
})

test('an address is no longer kept with the saved photos once its last one is deleted', async () => {
  await createAccount('ben@example.com')
  const { id } = await savePhoto(fixed)
  assert.match(kept.get('byp-saved'), /ben@example\.com/)
  await deleteSaved(id)
  assert.doesNotMatch(kept.get('byp-saved'), /ben@example\.com/)
})

test("a photo whose file can't be deleted stays in the list, where it can be tried again", async (t) => {
  t.after(() => (trouble.stuck = false))
  await createAccount('cy@example.com')
  const { id } = await savePhoto(own())
  const sample = await savePhoto(fixed)
  trouble.stuck = true
  await assert.rejects(deleteSaved(id))
  await assert.rejects(deleteAllSaved())
  await assert.rejects(deleteAccount())
  assert.deepEqual(listed().map((p) => p.id), [sample.id, id])
  assert.match(kept.get('byp-session'), /cy@example\.com/)
  await deleteSaved(sample.id) // it has no file of its own
  assert.deepEqual(listed().map((p) => p.id), [id])
  trouble.stuck = false
  await deleteSaved(id)
  assert.equal(listed().length + files.size, 0)
})

test('a photo is still kept after the browser has closed the store, as it does when a site’s data is cleared', async () => {
  await createAccount('ed@example.com')
  await savePhoto(own())
  trouble.closed = true
  const { id } = await savePhoto(own())
  assert.ok(files.has(id))
  await deleteAllSaved()
})

test('another tab never lists a photo whose file isn’t there yet', async (t) => {
  t.after(() => delete kept.set)
  await createAccount('flo@example.com')
  const early = []
  kept.set = (key, value) => {
    if (key === 'byp-saved') early.push(...Object.values(JSON.parse(value)).flat().filter((p) => !files.has(p.id)))
    return Map.prototype.set.call(kept, key, value)
  }
  await savePhoto(own())
  assert.deepEqual(early, [])
  await deleteAllSaved()
})

test("a photo this browser can't keep isn't called saved, and leaves nothing behind", async (t) => {
  t.after(() => Object.assign(trouble, { full: false, stuck: false }))
  await createAccount('di@example.com')
  const { id } = await savePhoto(own())
  for (const what of ['full', 'stuck']) {
    trouble[what] = true
    await assert.rejects(savePhoto(own()), what)
    trouble[what] = false
    assert.deepEqual([...files.keys()], [id])
    assert.deepEqual(listed().map((p) => p.id), [id])
  }
  await savePhoto(own())
  assert.equal(listed().length, 2)
})
