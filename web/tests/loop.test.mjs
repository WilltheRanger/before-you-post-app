import test from 'node:test'
import assert from 'node:assert/strict'
import { serverKinds } from './server-kinds.mjs'
const region = { kind: 'house_number', box: [0.1, 0.1, 0.24, 0.18], text: '8072' }
const other = { kind: 'business_name', box: [0.1, 0.6, 0.25, 0.69], text: 'SAMPLE MART' }
const changed = [
  { kind: region.kind, box: region.box, action: 'swapped' },
  { kind: other.kind, box: other.box, action: 'swapped' },
]

test('zoom ignores only the actual replacement in place, never another clue', async () => {
  const { residual } = await import('../src/worker/recheck.ts')
  const replacements = [
    { ...region, text: '9871' },
    { ...other, text: 'OPEN' },
  ]
  const elsewhere = { ...other, box: [0.7, 0.2, 0.8, 0.27], text: 'OPEN' }
  const hits = residual([...replacements, region, elsewhere], replacements, false, false)
  assert.deepEqual(hits, [region, elsewhere])
  // Going online strips even a generated readable number.
  assert.deepEqual(residual(replacements, replacements, true, false), [replacements[0]])
})

test('the notice is allowed only at the expected edge after opt-in', async () => {
  const { residual } = await import('../src/worker/recheck.ts')
  const bottom = { ...other, text: 'Location Withheld', box: [0.82, 0.96, 0.99, 0.99] }
  const top = { ...other, text: 'location withheld' }
  assert.deepEqual(residual([bottom, top], [], false, true), [top])
  assert.equal(residual([bottom], [], false, false).length, 1)
})

test('nothing private and no stale remaining status escapes into the review list', async () => {
  const { review } = await import('../src/worker/recheck.ts')
  const items = review([...changed, { ...region, action: 'filled' }], [other])
  assert.equal(items.length, 2)
  assert.equal(items.find((v) => v.kind === region.kind).action, 'filled')
  assert.equal(items.find((v) => v.kind === other.kind).action, 'remaining')
  assert.ok(!JSON.stringify(items).includes('8072') && !JSON.stringify(items).includes('SAMPLE'))
})

test('zoom re-read cannot silently clear an undecodable code or change a number to another address', async () => {
  const { residual } = await import('../src/worker/recheck.ts')
  const qr = { kind: 'qr_code', box: region.box },
    fake = { ...qr, text: 'DEMO ONLY - LOCATION WITHHELD' }
  assert.deepEqual(residual([qr, fake], [fake], true, false), [qr])
  assert.deepEqual(residual([region], [{ ...region, text: '7971' }], false, true), [region])
})

const cleanReply = {
  band: 'far',
  passed: true,
  reasons: [],
  near_chance: { town: true, street: true },
  clues: [],
  checklist_hits: [],
  hidden_data: [],
  tested_against: 'prescreen',
}
const hitReply = {
  ...cleanReply,
  band: 'block',
  passed: false,
  reasons: ['readable_location_text'],
  clues: [{ box: region.box, kind: region.kind, confirmed: true, warning_only: false, text: 'DO NOT FORWARD' }],
}
const localCopy = {
  jpeg: new Blob(['LOCAL'], { type: 'image/jpeg' }),
  changes: changed,
  remaining: [],
  evidence: [],
  replacements: [],
}
const options = { nano: false, geo: false, deep: false }

test('missing scores, GPS, refusals, unexpected boxes and contradictory passes are never green', async () => {
  const { verdict } = await import('../src/worker/loop.ts')
  assert.equal(verdict(cleanReply).state, 'passed')
  assert.equal(verdict(hitReply).state, 'failed')
  assert.ok(!JSON.stringify(verdict(hitReply)).includes('DO NOT FORWARD'))
  const bad = [
    null,
    {},
    { band: 'unknown' },
    { ...cleanReply, passed: 'true' },
    { ...cleanReply, near_chance: { town: true } },
    { ...cleanReply, reasons: ['scorer_error'] },
    { ...cleanReply, hidden_data: [{ kind: 'gps' }] },
    { ...cleanReply, tested_against: 'local' },
    { ...cleanReply, tested_against: ['local'] },
    { ...cleanReply, tested_against: ['prescreen'] },
    { ...cleanReply, checklist_hits: [false] },
    { ...cleanReply, clues: [{ ...hitReply.clues[0], box: [0.2, 0.3, 2, 1] }] },
    { ...cleanReply, clues: [{ ...hitReply.clues[0], kind: 'invented' }] },
    { ...cleanReply, clues: hitReply.clues },
    { ...cleanReply, band: 'block' },
  ]
  for (const v of bad) assert.equal(verdict(v).state, 'unknown')
})

test('every clue kind the server can name gets a verdict, and an unfamiliar one is never a pass', async () => {
  const { verdict } = await import('../src/worker/loop.ts')
  const clue = { box: region.box, confirmed: null, warning_only: true }
  const failed = (kind) => verdict({ ...hitReply, clues: [{ ...clue, kind }] })
  const passed = (kind) => verdict({ ...cleanReply, clues: [{ ...clue, kind }] })
  // The server fails a photo on these alone, so a pass that lists one contradicts itself.
  const failing = ['house_number', 'street_sign', 'map_or_address_text', 'instruction_text']
  assert.ok(serverKinds.includes('vegetation') && failing.every((kind) => serverKinds.includes(kind)))
  for (const kind of serverKinds) {
    assert.deepEqual(failed(kind), { state: 'failed', band: 'block', hits: [{ kind, box: region.box }] })
    assert.equal(passed(kind).state, failing.includes(kind) ? 'unknown' : 'passed', kind)
  }
  assert.deepEqual(failed('added_later').hits, [{ kind: 'other', box: region.box }])
  assert.equal(passed('added_later').state, 'unknown')
  assert.equal(failed(undefined).state, 'unknown')
})

test('two checks at most, always on the bytes ultimately shown', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  const calls = [],
    steps = []
  const remote = {
    async check(copy, flags) {
      calls.push([await copy.jpeg.text(), flags.geo])
      return calls.length === 1 ? hitReply : cleanReply
    },
    async edit(copy, flags) {
      assert.ok(flags.geo)
      assert.equal(await copy.jpeg.text(), 'CLEAN')
      return { ...copy, jpeg: new Blob(['ENHANCED']) }
    },
    fake: false,
  }
  const outcome = await loop(
    localCopy,
    { ...options, geo: true },
    remote,
    async (copy, hits) => {
      assert.equal(hits[0].kind, 'house_number')
      assert.ok(!('text' in hits[0]))
      return {
        ...copy,
        jpeg: new Blob(['CLEAN']),
        changes: [...copy.changes, { kind: region.kind, box: region.box, action: 'filled' }],
      }
    },
    (s) => steps.push(s),
  )
  assert.deepEqual(steps, [5, 6, 7])
  assert.equal(outcome.state, 'passed')
  assert.equal(await outcome.copy.jpeg.text(), 'ENHANCED')
  assert.deepEqual(calls, [
    ['LOCAL', false],
    ['ENHANCED', true],
  ])
})

test('failed scene or model returns an unscored local copy, never an earlier pass', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  for (const failure of ['edit', 'recheck', 'badscore']) {
    let count = 0
    const remote = {
      fake: false,
      async check() {
        if (++count === 1) return cleanReply
        if (failure === 'recheck') throw Error('offline')
        return { band: 'far', passed: true }
      },
      async edit(copy) {
        if (failure === 'edit') throw Error('scene')
        return { ...copy, jpeg: new Blob(['NEW']) }
      },
    }
    const out = await loop(
      localCopy,
      { ...options, geo: true },
      remote,
      async (copy) => copy,
      () => {},
    )
    assert.equal(out.state, 'unknown')
    assert.equal(out.copy.jpeg, localCopy.jpeg)
  }
})

test('an unchanged copy consumes one check, no fake server can certify it', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  for (const fake of [true, false]) {
    let count = 0
    const remote = {
      fake,
      async check() {
        count++
        return cleanReply
      },
      async edit() {
        assert.fail('unexpected edit')
      },
    }
    const result = await loop(
      localCopy,
      options,
      remote,
      async (copy) => copy,
      () => {},
    )
    assert.equal(result.state, fake ? 'demo' : 'passed')
    assert.equal(count, 1)
    assert.equal(result.crop, null)
  }
})

test('a last resort crop is offered for remaining edge clues, never applied automatically', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  const remote = {
    fake: false,
    async check() {
      return hitReply
    },
  }
  const out = await loop(
    localCopy,
    options,
    remote,
    async (copy) => copy,
    () => {},
  )
  assert.equal(out.state, 'failed')
  assert.ok(out.crop[0] > 0.24 || out.crop[1] > 0.18)
  assert.equal(out.copy.jpeg, localCopy.jpeg)
})

test('unreadable provider replies cannot trigger a stronger edit, location guess or crop', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  let count = 0
  const remote = {
    fake: false,
    async check() {
      count++
      return { band: 'unknown', passed: false }
    },
    async edit() {
      assert.fail('no location recheck without a usable first verdict')
    },
  }
  const out = await loop(
    localCopy,
    { ...options, geo: true },
    remote,
    async () => assert.fail(),
    () => {},
  )
  assert.equal(out.state, 'unknown')
  assert.equal(out.crop, null)
  assert.equal(count, 1)
})

test('only consented, edited metadata-free bytes and bounded surviving evidence enter the request', async () => {
  const { formFor } = await import('../src/worker/transport.ts')
  const copy = { ...localCopy, evidence: [other, { kind: 'qr_code', box: other.box, text: 'PRIVATE BARCODE' }] }
  const access = { latitude: 1.234, longitude: 2.34 }
  const form = formFor(copy, access, options)
  assert.equal(form.get('image').name, 'copy.jpg')
  assert.equal(form.get('consent'), 'true')
  assert.equal(form.get('age_18_plus'), 'true')
  assert.equal(await form.get('image').text(), 'LOCAL')
  assert.equal(form.get('ocr_texts'), '["SAMPLE MART"]')
  assert.equal(form.has('original'), false)
  assert.throws(() => formFor({ ...copy, evidence: [{ ...other, text: 'a'.repeat(130) }] }, access, options))
  assert.throws(() => formFor({ ...copy, jpeg: new Blob(['X']) }, access, options))
  assert.throws(() => formFor(copy, null, options))
})

test('no coordinates, remaining text or file names are sent with optional editing', async () => {
  const { editForm } = await import('../src/worker/transport.ts')
  const form = editForm(localCopy, { ...options, nano: true, geo: true }, region.box)
  assert.equal(form.get('consent_edit'), 'true')
  for (const field of ['lat', 'lon', 'ocr_texts', 'prompt', 'original']) assert.equal(form.has(field), false)
  assert.equal(form.get('image').name, 'copy.jpg')
  assert.deepEqual(JSON.parse(form.get('box')), region.box)
  assert.throws(() => editForm(localCopy, { ...options, nano: true }, null))
})

test('zoom tolerates a minor OCR error only on the faint footer, never a number', async () => {
  const { residual } = await import('../src/worker/recheck.ts')
  const edge = { ...other, box: [0.88, 0.94, 0.99, 0.99] }
  const addr = { ...edge, kind: 'house_number', text: '387' }
  const text = { ...edge, text: 'Locatlon wIthheld' }
  assert.deepEqual(residual([text, addr, other], [], true, true), [addr, other])
  assert.deepEqual(residual([text], [], true, false), [text])
})
test('Nano Banana gets a small eligible mask, even with a larger rejected region first', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  const targets = []
  const overview = [0.1, 0.1, 0.9, 0.8]
  const giant = { ...hitReply.clues[0], box: overview, kind: 'community_sign' }
  const reply = { ...hitReply, clues: [giant, hitReply.clues[0]] }
  const remote = {
    fake: false,
    check: async () => reply,
    async edit(copy, flags, box) {
      targets.push(box)
      return { ...copy, jpeg: new Blob(['EDITED']) }
    },
  }
  const initial = { ...localCopy, image: { width: 1200, height: 800 } }
  const cleaned = async (copy) => copy
  const run = () => loop(initial, { ...options, nano: true }, remote, cleaned, () => {})
  await run()
  assert.deepEqual(targets, [region.box])
  reply.clues = [giant]
  const res = await run()
  assert.equal(targets.length, 1)
  assert.equal(res.state, 'failed')
  assert.equal(res.copy.jpeg, initial.jpeg)
})
test('no selected area can force a malformed or full-frame editor crop', async () => {
  const { nanoTarget } = await import('../src/worker/loop.ts')
  const image = { width: 1200, height: 800 }
  for (const box of [
    [0, 0, 1, 0.07],
    [0.4, 0.4, 0.4, 0.5],
    [0.21, 0.1, 0.2102, 0.1002],
    [0.22, 0.2, 0.94, 0.88],
    [0, 0, 1.5, 0.02],
  ]) {
    assert.equal(nanoTarget([box], image), null)
  }
  assert.deepEqual(nanoTarget([region.box], image), region.box)
})

test('a failed enhancement retains the original warnings and crop without retaining its score', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  for (const failure of ['edit', 'limit', 'second']) {
    let calls = 0
    const remote = {
      fake: false,
      async check() {
        return ++calls === 1 ? hitReply : { band: 'unknown', passed: false }
      },
      async edit(copy) {
        if (failure === 'second') return { ...copy, jpeg: new Blob(['EDIT']) }
        throw Error(failure === 'limit' ? 'limited' : 'scene')
      },
    }
    const out = await loop(
      localCopy,
      { ...options, geo: true },
      remote,
      async (copy) => copy,
      () => {},
    )
    assert.equal(out.state, failure === 'limit' ? 'limited' : 'unknown')
    assert.equal(out.band, 'unknown')
    assert.equal(out.copy.jpeg, localCopy.jpeg)
    assert.deepEqual(out.hits, [{ box: region.box, kind: region.kind }])
    assert.ok(out.crop)
  }
})

test('a second model missing an untouched number cannot turn a noise-only edit into a pass', async () => {
  const { loop } = await import('../src/worker/loop.ts')
  let calls = 0
  const remote = {
    fake: false,
    async check() {
      return ++calls === 1 ? hitReply : cleanReply
    },
    async edit(copy) {
      return { ...copy, jpeg: new Blob(['NEW']) }
    },
  }
  const out = await loop(
    localCopy,
    { ...options, geo: true },
    remote,
    async (copy) => copy,
    () => {},
  )
  assert.equal(out.state, 'failed')
  assert.equal(out.hits[0].kind, 'house_number')
  assert.ok(out.crop)
})

test('a new manual edit retains the accepted repair but starts with no previous watermark or trap', async () => {
  const { paintBuffer } = await import('../src/worker/recheck.ts')
  const initial = new Uint8ClampedArray(10 * 8 * 4).fill(90)
  const saved = new Uint8ClampedArray(10 * 8 * 4).fill(91)
  saved.fill(200, 4 * (10 * 8 - 4))
  saved.fill(130, 4 * 22, 4 * 24)
  const next = paintBuffer(initial, saved, 10, 8, [0.2, 0.25, 0.4, 0.5])
  assert.equal(next[4 * 22], 130)
  assert.equal(next[4 * 9], 90)
  assert.equal(next.at(-4), 90)
  assert.equal(initial[4 * 22], 90)
  assert.equal(paintBuffer(initial, saved, 10, 8, null), initial)
})
