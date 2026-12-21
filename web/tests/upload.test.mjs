import assert from 'node:assert/strict'
import test from 'node:test'

test('a server address must be configured before any photo can leave the device', async () => {
  const { endpoint } = await import('../src/worker/transport.ts')
  const origin = 'https://app.example'
  assert.equal(endpoint('/', origin), origin)
  assert.equal(endpoint('https://check.example/app/', origin), 'https://check.example/app')
  assert.equal(endpoint('http://127.0.0.1:8096', origin), 'http://127.0.0.1:8096')
  for (const cfg of [
    '',
    'ftp://localhost/',
    'http://check.example',
    'https://test@check.example/',
    '/?key=value',
  ]) {
    assert.throws(() => endpoint(cfg, origin))
  }
})

test('only a matching library photo or a direct capture gets a rounded location for a server fix', async () => {
  const { eligibleUpload } = await import('../src/lib/phone-access.ts')
  const live = { latitude: 0.01012345, longitude: 0.01056789, accuracy: 5, timestamp: Date.now() }
  const position = await eligibleUpload(new Blob(), true, async () => live)
  assert.ok(position)
  assert.notEqual(position.lat, live.latitude)
  assert.notEqual(position.lon, live.longitude)
  assert.equal(await eligibleUpload(new Blob(), false, async () => live), null)
  assert.equal(await eligibleUpload(new Blob(), true, async () => null), null)
})

test('the server path only displays a pass for a complete, consistent live result', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const before = uploadSample('blob:test', [150, 120])
  const reply = {
    photo: 'data:image/jpeg;base64,/9j/2Q==',
    fixes: [],
    not_fixed: [],
    hidden_data: [],
    before: { band: 'block' },
    after: {
      band: 'far',
      passed: true,
      reasons: [],
      clues: [],
      hidden_data: [],
      near_chance: { town: true, street: true },
      checklist_hits: [],
      tested_against: 'prescreen',
    },
  }
  assert.equal(resultSample(before, reply, false).outcome, 'result')
  assert.equal(resultSample(before, reply, true).outcome, 'unknown')
  for (const change of [
    { band: 'unknown' },
    { band: 'block' },
    { hidden_data: [{ kind: 'gps' }] },
    { reasons: ['failed'] },
    { near_chance: { town: true } },
    { tested_against: 'local' },
  ]) {
    assert.equal(
      resultSample(before, { ...reply, after: { ...reply.after, ...change } }, false).outcome,
      'unknown',
    )
  }
  assert.equal(
    resultSample(before, { ...reply, after: { ...reply.after, passed: false, band: 'town' } }, false).outcome,
    'miss',
  )
  assert.throws(() => resultSample(before, { ...reply, photo: 'https://elsewhere.example/track' }, false))
})
test('an absent first result cannot become a fake before and after comparison', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const original = uploadSample('blob:test', [120, 80])
  const after = {
    band: 'far',
    passed: true,
    reasons: [],
    clues: [],
    hidden_data: [],
    near_chance: { town: true, street: true },
    checklist_hits: [],
    tested_against: 'prescreen',
  }
  const input = { after, photo: 'data:image/jpeg;base64,/9j/2Q==', hidden_data: [], fixes: [], not_fixed: [] }
  for (const before of [null, { band: 'unknown' }, { band: 'other' }]) {
    assert.equal(resultSample(original, { ...input, before }, false).outcome, 'unknown')
  }
  for (const entry of [
    { kind: 'untrusted', box: [0.2, 0.4, 0.6, 0.8], action: 'filled' },
    { kind: 'house_number', box: [1, 0.2, 4, 0.8], action: 'filled' },
    { kind: 'house_number', box: [0.2, 0.4, 0.6, 0.8], action: 'new' },
  ])
    assert.throws(() => resultSample(original, { ...input, before: { band: 'town' }, fixes: [entry] }, false))
})
