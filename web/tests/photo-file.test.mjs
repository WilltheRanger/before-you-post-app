import assert from 'node:assert/strict'
import test from 'node:test'
import { MAX_MB, refusal } from '../src/lib/photo.ts'

test('an empty file is called empty, and only a big one too big', () => {
  assert.match(refusal({ size: 0 }), /empty/)
  assert.equal(refusal({ size: 1 }), undefined)
  assert.equal(refusal({ size: MAX_MB * 1024 * 1024 }), undefined)
  assert.match(refusal({ size: MAX_MB * 1024 * 1024 + 1 }), new RegExp(`up to ${MAX_MB} MB`))
})
