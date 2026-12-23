import assert from 'node:assert/strict'
import test from 'node:test'
import { refuseFiles } from '../src/lib/stray-drop.ts'

const drag = (types) => Object.assign(new Event('dragover', { cancelable: true }), { dataTransfer: { types, dropEffect: 'copy' } })

test('a file isn’t opened in place of the page, and words can still be dragged into a field', () => {
  const [file, words] = [drag(['Files']), drag(['text/plain'])]
  refuseFiles(file)
  refuseFiles(words)
  assert.deepEqual([file.defaultPrevented, file.dataTransfer.dropEffect], [true, 'none'])
  assert.deepEqual([words.defaultPrevented, words.dataTransfer.dropEffect], [false, 'copy'])
})
