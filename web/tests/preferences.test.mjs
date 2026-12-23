import assert from 'node:assert/strict'
import test from 'node:test'
import './browser-storage.mjs'
import { components } from './render.mjs'

test('the next photo starts on the person’s own level, whatever was tried on the last one', async (t) => {
  const { load } = await components(t)
  const { levelAt, setPrefs } = await load('lib/preferences.ts')
  assert.equal(levelAt('scan', null, 'strong'), 'strong') // the same photo, once more
  assert.equal(levelAt('start', null, 'strong'), 'normal')
  setPrefs({ level: 'max' })
  assert.equal(levelAt('start', null, 'strong'), 'max') // picked in Settings
  assert.equal(levelAt('start', 'strong', 'max'), 'strong') // a level on the link wins
  assert.equal(levelAt('start', 'loud', 'strong'), 'max') // and that isn't one
})
