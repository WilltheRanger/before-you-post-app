import assert from 'node:assert/strict'
import { resolveObjectURL } from 'node:buffer'
import test from 'node:test'
import { files, kept, trouble } from './browser-storage.mjs'

// built without a server, an account lives in this browser alone
const { createAccount, deleteAccount, deleteAllSaved, deleteSaved, savedFile, savedFileName, savePhoto, showFile, shownUrl } = await import('../src/lib/account.ts')
const fixed = { kind: 'photo', aspect: '4 / 5', after: 'far', sample: 'porch' }
const own = () => ({ kind: 'photo', aspect: '4 / 5', after: 'far', file: new Blob(['a photo'], { type: 'image/jpeg' }) })
const listed = () => Object.values(JSON.parse(kept.get('byp-saved') ?? '{}')).flat()
// waits until the photo's file was looked for, and gives back what to call when it is no longer shown there
const show = async (id) => {
  let gone
  await new Promise((told) => (gone = showFile(id, told)))
  return gone
}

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

test('a copy that still gave the place away is kept as one, and so is one from before that was kept', async () => {
  await createAccount('gil@example.com')
  await savePhoto({ ...own(), still: true })
  await savePhoto({ ...own(), still: false })
  assert.deepEqual(listed().map((p) => p.still), [undefined, true])
  const [passed, still] = listed()
  // the next visit reads the list from storage, where anything else may have been written meanwhile
  kept.set('byp-saved', JSON.stringify({ 'gil@example.com': [passed, still, { ...still, still: 'yes' }] }))
  const nextVisit = await import('../src/lib/account.ts?next-visit')
  await nextVisit.savePhoto(fixed)
  assert.deepEqual(listed().slice(1), [passed, still])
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

test('all the places that show a saved photo have one address, released when the last of them is gone', async () => {
  await createAccount('gus@example.com')
  const { id } = await savePhoto(own())
  const small = await show(id)
  const url = shownUrl(id)
  const large = showFile(id, () => {})
  assert.equal(shownUrl(id), url) // at once: the file isn't read again
  small()
  assert.equal(await resolveObjectURL(url).text(), 'a photo')
  large()
  assert.equal(shownUrl(id), undefined)
  assert.equal(resolveObjectURL(url), undefined)
  await deleteAllSaved()
})

test('a photo is kept as bytes, and one kept as a file before is still there', async () => {
  await createAccount('hana@example.com')
  const [now, before] = [await savePhoto(own()), await savePhoto(own())]
  files.set(before.id, new Blob(['an older photo'], { type: 'image/jpeg' }))
  const file = await savedFile(now)
  assert.deepEqual([await file.text(), file.type], ['a photo', 'image/jpeg'])
  assert.equal(await (await savedFile(before)).text(), 'an older photo')
  await deleteAllSaved()
})

test('a photo that is gone from the page before its file was read gets no address', async (t) => {
  await createAccount('hal@example.com')
  const [first, second] = [await savePhoto(own()), await savePhoto(own())]
  const made = t.mock.method(URL, 'createObjectURL')
  showFile(first.id, () => {})()
  const gone = await show(second.id)
  assert.equal(made.mock.callCount(), 1)
  gone()
  await deleteAllSaved()
})

test('a photo whose file is missing is known to be, and looked for again the next time it is shown', async () => {
  await createAccount('ida@example.com')
  const { id } = await savePhoto(own())
  const file = files.get(id)
  files.delete(id)
  const places = [await show(id)]
  assert.equal(shownUrl(id), null)
  files.set(id, file)
  places.push(await show(id))
  assert.ok(resolveObjectURL(shownUrl(id)))
  places.forEach((gone) => gone())
  assert.equal(shownUrl(id), undefined)
  await deleteAllSaved()
})

test('a copy leaves the account under the name it came in with, which only says fixed where something was', async () => {
  await createAccount('hal@example.com')
  const photo = await savePhoto({ ...own(), file: new File(['a photo'], 'photo-copy.jpg') })
  assert.equal(savedFileName(photo, await savedFile(photo)), 'photo-copy.jpg')
  const sample = await savePhoto(fixed)
  assert.equal(savedFileName(sample), 'fixed-photo.webp')
  await deleteAccount()
})
