import assert from 'node:assert/strict'
import test from 'node:test'
import { files } from './browser-storage.mjs' // it takes no files, like Safari in a private window

const { createAccount, deleteAllSaved, savedFile, savePhoto } = await import('../src/lib/account.ts')
const same = async (file, { name, type, words }) => {
  assert.equal(file.name, name)
  assert.equal(file.type, type)
  assert.equal(await file.text(), words)
}

test('a photo is saved in a private window too, and comes back as the file it was', async () => {
  await createAccount('ann@example.com')
  const save = (file) => savePhoto({ kind: 'photo', aspect: '4 / 5', file })
  const named = await save(new File(['a photo'], 'photo-copy.jpg', { type: 'image/jpeg' }))
  const nameless = await save(new Blob(['another'], { type: 'image/png' }))
  await same(await savedFile(named), { name: 'photo-copy.jpg', type: 'image/jpeg', words: 'a photo' })
  await same(await savedFile(nameless), { name: undefined, type: 'image/png', words: 'another' })
  await deleteAllSaved()
  assert.equal(files.size, 0)
  assert.equal(await savedFile(named), undefined)
})

test('a photo that was saved as a file, as all of them were at first, still opens', async () => {
  files.set('old', new File(['a photo'], 'photo-copy.jpg', { type: 'image/jpeg' }))
  await same(await savedFile({ id: 'old' }), { name: 'photo-copy.jpg', type: 'image/jpeg', words: 'a photo' })
})
