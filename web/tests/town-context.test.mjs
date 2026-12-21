import test from 'node:test'
import assert from 'node:assert/strict'
import { contextual, townAction } from '../src/worker/town.ts'

const plane = 64 * 64
const present = new Float32Array(5).fill(1)

function maps() {
  return Array.from({ length: 3 }, () => new Float32Array(plane * 6))
}

function put(view, k, x, y, w, h, p) {
  for (let r = y; r < y + h; r++) {
    const start = k * plane + r * 64 + x
    view.fill(p, start, start + w)
  }
}

test('local texture or a strong scene without a confident object cannot trigger a fix', () => {
  const [whole, context, local] = maps()
  for (const view of [context, local]) put(view, 4, 18, 20, 10, 8, 1)
  put(whole, 4, 18, 20, 10, 8, 0.42)
  assert.deepEqual(contextual(whole, context, local, present), [])
  put(whole, 4, 21, 21, 1, 1, 1)
  assert.deepEqual(contextual(whole, context, local, present), [])
  for (const x of [2, 7, 12]) put(whole, 4, x, 2, 1, 1, 1)
  assert.deepEqual(contextual(whole, context, local, present), [])
})

test('a marginal signal needs corroboration from the wider view', () => {
  const views = maps()
  put(views[0], 5, 14, 10, 4, 6, 0.92)
  put(views[1], 5, 14, 10, 4, 6, 0.94)
  put(views[2], 5, 14, 10, 4, 6, 0.89)
  assert.deepEqual(contextual(...views, new Float32Array(5)), [])
  const hits = contextual(...views, present)
  assert.equal(hits.length, 1)
  assert.equal(hits[0].kind, 'signal')
  assert.equal(townAction(hits[0], true, 0.25), 'recoloured')
})

test('a second small object needs evidence at its own position and can only be recoloured', () => {
  const views = maps()
  for (const view of views) {
    put(view, 1, 4, 4, 10, 10, 0.998)
    put(view, 1, 30, 30, 3, 4, 0.85)
    put(view, 4, 40, 40, 3, 4, 0.72)
  }
  // Unsupported pixels alongside a credible object.
  put(views[0], 1, 40, 16, 4, 4, 0.8)
  const hits = contextual(...views, present)
  assert.deepEqual(
    hits.map((h) => h.kind),
    ['bin', 'bin'],
  )
  assert.deepEqual(hits[1].box, [30 / 64, 30 / 64, 33 / 64, 34 / 64])
  assert.equal(townAction(hits[0], true, 0.25), 'filled')
  assert.equal(townAction(hits[1], true, 0.25), 'recoloured')
})

test('recognition can correct a bin outline without expanding it or allowing erasure', () => {
  const views = maps()
  const scores = new Float32Array(5 * plane)
  for (const view of views) put(view, 1, 12, 7, 8, 8, 0.998)
  put(scores, 1, 36, 24, 11, 11, 0.71)
  assert.deepEqual(
    contextual(...views, present, scores).map((hit) => hit.kind),
    ['bin'],
  )
  put(scores, 1, 7, 4, 18, 20, 0.74)
  const [hit] = contextual(...views, present, scores)
  assert.equal(hit.kind, 'mailbox')
  assert.equal(
    hit.mask.reduce((a, b) => a + b),
    64,
  )
  assert.equal(hit.canErase, false)
  assert.equal(hit.fringe, undefined)
  assert.equal(townAction(hit, true, 0.25), 'recoloured')
  put(scores, 0, 7, 4, 18, 20, 0.73)
  assert.equal(contextual(...views, present, scores)[0].kind, 'bin')
})

test('a mailbox or meter needs a matching shape at the same location and cannot add an automatic edit', () => {
  for (const [channel, name] of [
    [1, 'mailbox'],
    [2, 'meter'],
  ]) {
    const [whole, patch, local] = maps()
    const scores = new Float32Array(5 * plane)
    put(scores, channel, 17, 9, 12, 16, 0.78)
    put(local, 1, 18, 10, 8, 8, 0.99)
    put(whole, 1, 45, 12, 8, 8, 0.64)
    assert.deepEqual(contextual(whole, patch, local, present, scores), [])
    put(whole, 1, 20, 10, 6, 9, 0.55)
    put(patch, 1, 20, 10, 6, 9, 0.45)
    const hits = contextual(whole, patch, local, present, scores)
    assert.equal(hits.length, 1)
    assert.equal(hits[0].kind, name)
    assert.equal(hits[0].reviewOnly, true)
    assert.equal(townAction(hits[0], false, 1), 'remaining')
    assert.equal(townAction(hits[0], true, 1), 'remaining')
    assert.deepEqual(hits[0].box, [20 / 64, 10 / 64, 26 / 64, 19 / 64])
  }
})

test('category hints cannot split a sign, duplicate an existing meter, or override a strong bin on weak evidence', () => {
  const views = maps()
  const scores = new Float32Array(5 * plane)
  for (const view of views) {
    put(view, 4, 12, 7, 8, 8, 0.998)
    put(view, 1, 30, 14, 9, 8, 0.998)
  }
  put(scores, 1, 6, 3, 36, 21, 0.55)
  assert.deepEqual(
    contextual(...views, present, scores).map((h) => h.kind),
    ['sign', 'bin'],
  )
  for (const view of views) put(view, 3, 42, 32, 4, 10, 0.997)
  put(scores, 2, 27, 11, 24, 35, 0.81)
  assert.deepEqual(
    contextual(...views, present, scores).map((h) => h.kind),
    ['sign', 'bin', 'meter'],
  )
})

test('a meter needs local detail or a matching category at the same position', () => {
  const [whole, patch, local] = maps()
  const scores = new Float32Array(5 * plane)
  for (const view of [whole, patch]) put(view, 3, 12, 20, 8, 16, 0.99)
  put(scores, 2, 12, 20, 8, 16, 0.39)
  put(scores, 2, 38, 30, 7, 15, 0.73)
  assert.deepEqual(contextual(whole, patch, local, present, scores), [])
  put(scores, 2, 12, 20, 8, 16, 0.71)
  assert.equal(contextual(whole, patch, local, present, scores)[0]?.kind, 'meter')
  // A post with a similar signal response needs its own confirming detail.
  put(scores, 4, 12, 20, 8, 16, 0.62)
  assert.deepEqual(contextual(whole, patch, local, present, scores), [])
  scores.fill(0)
  put(local, 3, 12, 20, 8, 16, 0.97)
  assert.equal(contextual(whole, patch, local, present, scores)[0]?.kind, 'meter')
})

test('a competing container excludes only the bin outline that overlaps it', () => {
  const views = maps()
  const recognition = new Float32Array(plane * 6)
  for (const view of views) {
    put(view, 1, 4, 6, 10, 10, 0.998)
    put(view, 1, 32, 20, 8, 10, 0.998)
    put(view, 4, 52, 6, 6, 10, 0.998)
  }
  put(recognition, 5, 4, 6, 10, 5, 1)
  put(recognition, 5, 32, 20, 2, 10, 1)
  put(recognition, 5, 52, 6, 6, 10, 1)
  const hits = contextual(...views, present, recognition)
  assert.deepEqual(
    hits.map((hit) => hit.kind),
    ['sign', 'bin'],
  )
  assert.equal(hits[1].mask[20 * 64 + 32], 1)
  // The rejected object cannot anchor a second weak object.
  for (const view of views) put(view, 1, 32, 20, 8, 10, 0.75)
  assert.deepEqual(
    contextual(...views, present, recognition).map((hit) => hit.kind),
    ['sign'],
  )
})

test('an unclear bin needs a consistent outline and a clear class lead to reach review', () => {
  const [whole, patch, local] = maps()
  const recognition = new Float32Array(6 * plane)
  const scene = new Float32Array(5)
  const bin = (view, k, value) => put(view, k, 12, 5, 8, 9, value)
  const detect = () => contextual(whole, patch, local, scene, recognition)
  bin(whole, 1, 0.65)
  bin(patch, 1, 0.96)
  bin(recognition, 0, 0.34)
  assert.deepEqual(detect(), [])
  bin(local, 1, 0.25)
  bin(recognition, 1, 0.3)
  assert.deepEqual(detect(), [])
  bin(recognition, 1, 0.12)
  bin(recognition, 5, 1)
  assert.deepEqual(detect(), [])
  bin(recognition, 5, 0)
  const [hit] = detect()
  assert.equal(hit?.kind, 'bin')
  assert.equal(hit.reviewOnly, true)
  assert.equal(townAction(hit, true, 0.25), 'remaining')
  assert.equal(townAction(hit, false, 0.25), 'remaining')
  // An isolated high patch score is insufficient. The new outline
  // cannot lend its confidence to a second, ambiguous shape.
  bin(patch, 1, 0.5)
  put(patch, 1, 12, 5, 2, 2, 0.96)
  assert.deepEqual(detect(), [])
  bin(patch, 1, 0.96)
  for (const view of [whole, patch, local]) put(view, 1, 42, 18, 5, 6, 0.84)
  assert.equal(detect().length, 1)
  for (const view of [whole, patch, local]) put(view, 1, 42, 18, 5, 6, 1)
  const hits = detect()
  assert.equal(hits.length, 1)
  assert.equal(hits[0].box[0], 42 / 64)
})

test('malformed recognition outputs do not silently disable the extra check', () => {
  for (const invalid of [
    new Float32Array(5),
    new Float32Array(5 * plane).fill(NaN),
    new Float32Array(5 * plane).fill(1.1),
    new Float32Array(6 * plane).fill(Infinity, 5 * plane),
    new Float32Array(7 * plane),
  ]) {
    assert.throws(() => contextual(...maps(), present, invalid), /Invalid town/)
  }
})

test('a weak bridge between objects is excluded from both silhouettes', () => {
  const views = maps()
  for (const view of views) {
    put(view, 4, 12, 12, 7, 9, 0.997)
    put(view, 4, 21, 12, 7, 9, 0.994)
    put(view, 4, 19, 15, 2, 2, 0.51)
  }
  const hits = contextual(...views, present)
  assert.equal(hits.length, 2)
  for (const hit of hits) {
    assert.equal(hit.mask[15 * 64 + 19], 0)
    assert.equal(
      hit.mask.reduce((a, b) => a + b),
      63,
    )
    assert.notEqual(townAction(hit, true, 0.25), 'filled')
  }
})

test('a large sign does not hide a distant, independently supported sign', () => {
  const [whole, patch, local] = maps()
  for (const view of [whole, patch, local]) put(view, 4, 3, 2, 21, 17, 0.998)
  for (const view of [whole, patch]) {
    put(view, 4, 42, 10, 4, 4, 0.96)
    put(view, 4, 42, 21, 4, 4, 0.89)
    put(view, 4, 42, 30, 3, 3, 0.99)
  }
  // A nearby object must not lend its confidence to a one-view response.
  put(whole, 4, 42, 40, 4, 4, 0.998)
  put(patch, 4, 42, 40, 4, 4, 0.86)
  const hits = contextual(whole, patch, local, present)
  assert.equal(hits.length, 2)
  assert.deepEqual(hits[1].box, [42 / 64, 10 / 64, 46 / 64, 14 / 64])
  assert.equal(hits[1].reviewOnly, true)
  assert.equal(hits[1].canErase, false)
  assert.equal(townAction(hits[1], true, 0.25), 'remaining')
  assert.equal(townAction(hits[1], false, 0.25), 'remaining')
})

test('a small sign with a weak outline needs a clear class lead and local detail', () => {
  const [whole, patch, local] = maps()
  const recognition = new Float32Array(6 * plane)
  const scene = new Float32Array([0, 0, 0, 0.6, 0])
  const detect = () => contextual(whole, patch, local, scene, recognition)
  for (const view of [whole, patch]) put(view, 4, 25, 11, 4, 6, 0.67)
  put(recognition, 3, 25, 11, 4, 6, 0.47)
  assert.deepEqual(detect(), [])
  put(local, 4, 25, 11, 4, 6, 0.6)
  put(recognition, 4, 25, 11, 4, 6, 0.4)
  assert.deepEqual(detect(), [])
  put(recognition, 4, 25, 11, 4, 6, 0.24)
  const [hit] = detect()
  assert.equal(hit?.kind, 'sign')
  assert.equal(hit.reviewOnly, true)
  assert.equal(townAction(hit, true, 0.25), 'remaining')
  scene[3] = 0.25
  assert.deepEqual(detect(), [])
})

test('a compact sign needs both scene-independent detail and category support to reach review', () => {
  const [whole, patch, local] = maps()
  const scene = new Float32Array(5)
  const scores = new Float32Array(5 * plane)
  for (const v of [whole, patch]) put(v, 4, 10, 14, 7, 4, 0.94)
  put(scores, 3, 10, 14, 7, 4, 0.41)
  assert.deepEqual(contextual(whole, patch, local, scene, scores), [])
  put(local, 4, 10, 14, 7, 4, 0.65)
  assert.deepEqual(contextual(whole, patch, local, scene), [])
  put(scores, 4, 10, 14, 7, 4, 0.4)
  assert.deepEqual(contextual(whole, patch, local, scene, scores), [])
  scores.fill(0)
  put(scores, 3, 10, 14, 7, 4, 0.41)
  put(whole, 4, 25, 12, 8, 8, 0.81)
  put(patch, 4, 25, 12, 8, 8, 0.81)
  put(local, 4, 25, 12, 8, 8, 0.81)
  const hits = contextual(whole, patch, local, scene, scores)
  assert.equal(hits.length, 1)
  assert.equal(hits[0].kind, 'sign')
  assert.equal(hits[0].canErase, false)
  assert.equal(townAction(hits[0], false, 1), 'remaining')
  assert.equal(townAction(hits[0], true, 1), 'remaining')
})

test('a second sign needs category support across its outline and cannot trigger an edit', () => {
  const [whole, patch, local] = maps()
  const scores = new Float32Array(5 * plane)
  for (const x of [6, 18, 30]) {
    put(whole, 4, x, 7, 6, 5, 0.66)
    put(patch, 4, x, 7, 6, 5, 0.45)
    put(local, 4, x, 7, 6, 5, 0.52)
  }
  put(scores, 3, 6, 7, 6, 5, 0.68)
  put(scores, 3, 18, 7, 2, 2, 0.99)
  put(scores, 3, 30, 7, 6, 5, 0.61)
  put(scores, 0, 30, 7, 6, 5, 0.55)
  assert.deepEqual(contextual(whole, patch, local, present, scores), [])
  for (const v of [whole, patch, local]) put(v, 4, 12, 22, 10, 9, 0.997)
  const hits = contextual(whole, patch, local, present, scores)
  assert.equal(hits.length, 2)
  assert.equal(hits[0].mask[7 * 64 + 6], 1)
  assert.equal(hits[0].canErase, false)
  assert.equal(townAction(hits[0], true, 1), 'remaining')
  assert.equal(townAction(hits[0], false, 1), 'remaining')
  assert.equal(townAction(hits[1], true, 1), 'filled')
})

test('a real sign cannot lend its confidence to fragments in other parts of the photo', () => {
  const views = maps()
  for (const view of views) {
    put(view, 4, 5, 7, 12, 10, 0.996)
    put(view, 4, 45, 51, 5, 5, 0.74)
    put(view, 4, 30, 33, 3, 2, 0.88)
    put(view, 4, 30, 49, 4, 4, 0.94)
  }
  const hits = contextual(...views, present)
  assert.deepEqual(
    hits.map((h) => h.box),
    [
      [5 / 64, 7 / 64, 17 / 64, 17 / 64],
      [30 / 64, 49 / 64, 34 / 64, 53 / 64],
    ],
  )
})

test('a discarded scene-sized response cannot authorise a weak patch elsewhere', () => {
  const views = maps()
  for (const view of views) {
    put(view, 1, 0, 0, 64, 48, 1)
    put(view, 1, 2, 50, 8, 8, 0.72)
  }
  assert.deepEqual(contextual(...views, present), [])
})

test('a faint bridge cannot carry confidence from a rejected region into another core', () => {
  const views = maps()
  for (const view of views) {
    put(view, 4, 0, 0, 64, 43, 0.999)
    put(view, 4, 10, 43, 4, 6, 0.46)
    put(view, 4, 8, 49, 8, 9, 0.79)
  }
  assert.deepEqual(contextual(...views, present), [])
})

test('a compact high-confidence object remains eligible even on a tiny grid footprint', () => {
  const views = maps()
  for (const view of views) put(view, 3, 52, 44, 2, 4, 0.98)
  const hits = contextual(...views, present)
  assert.equal(hits.length, 1)
  assert.equal(hits[0].kind, 'meter')
  assert.equal(townAction(hits[0], true, 0.25), 'recoloured')
})

test('an isolated shape that disagrees with the scene is never erased', () => {
  const views = maps()
  for (const view of views) put(view, 1, 21, 27, 8, 12, 0.999)
  const [hit] = contextual(...views, new Float32Array(5).fill(0.15))
  assert.equal(hit.kind, 'bin')
  assert.equal(townAction(hit, true, 0.25), 'recoloured')
})

test('a tiny, confident centre alone cannot erase a nearly empty outline', () => {
  const views = maps()
  for (const view of views) {
    put(view, 4, 19, 19, 14, 2, 0.997)
    put(view, 4, 19, 19, 2, 15, 0.997)
  }
  const [hit] = contextual(...views, present)
  assert.equal(hit.kind, 'sign')
  assert.equal(townAction(hit, true, 0.25), 'recoloured')
})

test('a large uncertain region cannot be shrunk into an automatic edit', () => {
  const views = maps()
  for (const view of views) {
    put(view, 1, 10, 10, 32, 26, 0.71)
    put(view, 1, 16, 12, 11, 11, 0.998)
  }
  for (const hit of contextual(...views, present)) assert.equal(townAction(hit, true, 0.25), 'remaining')
  for (const view of views) view.fill(1, plane, plane * 2)
  assert.deepEqual(contextual(...views, present), [])
})

test('a group keeps both well-defined objects for review without authorising an edit', () => {
  const views = maps()
  for (const view of views) {
    put(view, 1, 4, 6, 31, 28, 0.999)
    put(view, 1, 35, 12, 2, 8, 0.52)
    put(view, 1, 37, 12, 12, 16, 0.89)
  }
  const hits = contextual(...views, present)
  assert.equal(hits.length, 2)
  assert.equal(hits[0].mask[16 * 64 + 17], 1)
  assert.equal(hits[1].mask[16 * 64 + 39], 1)
  for (const hit of hits) {
    assert.equal(hit.mask[16 * 64 + 35], 0)
    assert.equal(townAction(hit, true, 0.25), 'remaining')
    assert.equal(townAction(hit, false, 0.25), 'remaining')
  }
})

test('a large group can retain one separate outline beyond the locally familiar object', () => {
  const [whole, patch, local] = maps()
  const scores = new Float32Array(5 * plane)
  for (const v of [whole, patch, local]) put(v, 1, 3, 4, 22, 28, 0.997)
  for (const v of [whole, patch]) {
    put(v, 1, 25, 13, 6, 3, 0.4)
    put(v, 1, 31, 10, 6, 8, 0.95)
    put(v, 1, 13, 32, 4, 3, 0.49)
    put(v, 1, 12, 35, 5, 4, 0.79)
  }
  const hits = contextual(whole, patch, local, present, scores)
  assert.equal(hits.length, 2)
  assert.equal(hits[1].kind, 'bin')
  assert.deepEqual(hits[1].box, [31 / 64, 10 / 64, 37 / 64, 18 / 64])
  for (const h of hits) {
    assert.equal(h.reviewOnly, true)
    assert.equal(h.canErase, false)
    assert.equal(townAction(h, true, 1), 'remaining')
    assert.equal(h.mask[14 * 64 + 28], 0)
    assert.equal(h.mask[36 * 64 + 13], 0)
  }
  local.fill(0)
  assert.deepEqual(contextual(whole, patch, local, present, scores), [])
})

test('a confident outer rim of an object must not create duplicate review boxes', () => {
  const [whole, patch, local] = maps()
  for (const v of [whole, patch]) put(v, 4, 8, 8, 31, 28, 0.95)
  put(local, 4, 13, 13, 21, 18, 0.995)
  const hits = contextual(whole, patch, local, present, new Float32Array(5 * plane))
  assert.equal(hits.length, 1)
  assert.equal(hits[0].mask[14 * 64 + 15], 1)
  assert.equal(hits[0].reviewOnly, true)
})

test('a distant signal with a clear scene and category can reach review but cannot become an anchor', () => {
  const [whole, patch, local] = maps()
  const scores = new Float32Array(5 * plane)
  put(whole, 5, 10, 20, 4, 8, 0.75)
  put(patch, 5, 10, 20, 4, 8, 0.95)
  for (const v of [whole, patch, local]) put(v, 5, 40, 11, 8, 9, 0.81)
  assert.deepEqual(contextual(whole, patch, local, present, scores), [])
  put(scores, 4, 10, 20, 4, 8, 0.5)
  assert.deepEqual(contextual(whole, patch, local, new Float32Array(5).fill(0.3), scores), [])
  const hits = contextual(whole, patch, local, present, scores)
  assert.equal(hits.length, 1)
  assert.equal(hits[0].kind, 'signal')
  assert.equal(hits[0].canErase, false)
  assert.equal(townAction(hits[0], false, 1), 'remaining')
  put(scores, 3, 10, 20, 4, 8, 0.66)
  assert.deepEqual(contextual(whole, patch, local, present, scores), [])
})

test('a distant lamp needs a compact coloured centre and a highlight in the same faint outline', () => {
  const [whole, patch, local] = maps()
  const recognition = new Float32Array(6 * plane)
  const scene = new Float32Array([0, 0, 0, 0.1, 0.76])
  const photo = new Float32Array(3 * 256 * 256)
  const detect = () => contextual(whole, patch, local, scene, recognition, photo)
  const mark = (x, y, w, h, colour) => {
    for (let j = y; j < y + h; j++)
      colour.forEach((v, c) => {
        const i = c * 256 * 256 + j * 256 + x
        photo.fill(v, i, i + w)
      })
  }
  put(whole, 5, 10, 10, 3, 4, 0.26)
  put(patch, 5, 10, 10, 3, 4, 0.32)
  put(local, 5, 10, 10, 3, 4, 0.85)
  put(recognition, 4, 10, 10, 3, 4, 0.42)
  assert.deepEqual(detect(), [])
  for (const colour of [
    [0.94, 0.12, 0.04],
    [0.04, 0.9, 0.85],
  ]) {
    photo.fill(0)
    mark(42, 42, 5, 5, colour)
    assert.deepEqual(detect(), [])
    mark(45, 47, 3, 2, [1, 1, 0.94])
    const [hit] = detect()
    assert.equal(hit?.kind, 'signal')
    assert.equal(hit.reviewOnly, true)
    assert.equal(hit.canErase, false)
    assert.equal(townAction(hit, false, 0.25), 'remaining')
    assert.equal(townAction(hit, true, 0.25), 'remaining')
    assert.deepEqual(contextual(whole, patch, local, scene, recognition), [])
    mark(34, 40, 5, 6, colour)
    assert.deepEqual(detect(), [])
  }
  photo.fill(0)
  mark(42, 42, 2, 2, [0, 1, 0])
  mark(45, 47, 3, 2, [1, 1, 1])
  assert.deepEqual(detect(), [])
  mark(42, 42, 5, 5, [0, 1, 0])
  assert.deepEqual(detect(), [])
  mark(42, 42, 5, 5, [0, 0.9, 0.5])
  assert.equal(detect().length, 1)
  // A resolved shape rejected by the ordinary checks cannot be
  // reintroduced as a distant light.
  put(whole, 5, 10, 10, 3, 4, 0.65)
  assert.deepEqual(detect(), [])
  put(whole, 5, 10, 10, 3, 4, 0.26)
  put(recognition, 3, 10, 10, 3, 4, 0.44)
  assert.deepEqual(detect(), [])
  recognition.fill(0)
  put(recognition, 4, 10, 10, 3, 4, 0.42)
  scene[4] = 0.2
  assert.deepEqual(detect(), [])
  scene[4] = 0.8
  put(local, 5, 10, 10, 3, 4, 0.2)
  assert.deepEqual(detect(), [])
})

test('lamp evidence must use the same three colour planes as the model', () => {
  for (const invalid of [
    new Float32Array(3 * 64 * 64),
    new Float32Array(3 * 256 * 256).fill(NaN),
    new Float32Array(3 * 256 * 256).fill(255),
  ]) {
    assert.throws(() => contextual(...maps(), present, new Float32Array(6 * plane), invalid), /Invalid town/)
  }
})

test('an oversized silhouette needs local and scene support in addition to a strong centre', () => {
  const views = maps()
  for (const view of views) put(view, 4, 10, 12, 32, 30, 0.999)
  assert.deepEqual(contextual(...views, new Float32Array(5).fill(0.22)), [])
  views[2].fill(0)
  assert.deepEqual(contextual(...views, present), [])
})

test('a broken or partial set of context scores is rejected', () => {
  const views = maps()
  assert.throws(() => contextual(views[0], views[1], views[2].subarray(1), present))
  assert.throws(() => contextual(...views, present.subarray(1)))
  assert.throws(() =>
    contextual(
      ...views,
      present.map(() => Infinity),
    ),
  )
  views[1][plane + 2] = NaN
  assert.throws(() => contextual(...views, present))
})
