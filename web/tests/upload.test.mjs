import assert from 'node:assert/strict'
import test from 'node:test'
import { serverKinds } from './server-kinds.mjs'

// a photo the server fixed and then passed
const passing = {
  photo: 'data:image/jpeg;base64,/9j/2Q==',
  fixes: [],
  not_fixed: [],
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

test('a server address must be configured before any photo can leave the device', async () => {
  const { endpoint } = await import('../src/lib/server.ts')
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

test('location matching rejects missing, stale, remote and inaccurate readings', async () => {
  const { permittedPosition } = await import('../src/lib/phone-access.ts')
  const gps = { latitude: 1.234567, longitude: 2.345678, accuracy: 5, timestamp: 100000 }
  assert.ok(permittedPosition(gps, gps, false, 100000))
  assert.notEqual(permittedPosition(gps, gps, false, 100000).latitude, gps.latitude)
  assert.equal(permittedPosition(gps, null, false, 100000), null)
  assert.equal(permittedPosition(gps, { ...gps, latitude: 3 }, false, 100000), null)
  assert.equal(permittedPosition(gps, null, true, 300000), null)
  assert.equal(permittedPosition({ ...gps, accuracy: 900 }, null, true, 100000), null)
  assert.ok(permittedPosition(gps, null, true, 100000))
})

test('only a matching library photo or a direct capture gets a rounded location for a score', async () => {
  const { eligibleUpload } = await import('../src/lib/phone-access.ts')
  const live = { latitude: 0.01012345, longitude: 0.01056789, accuracy: 5, timestamp: Date.now() }
  const shot = (minutes) => new File(['x'], 'capture.jpg', { lastModified: Date.now() - minutes * 60_000 })
  const position = await eligibleUpload(shot(0), true, async () => live)
  assert.ok(position)
  assert.notEqual(position.lat, live.latitude)
  assert.notEqual(position.lon, live.longitude)
  assert.equal(await eligibleUpload(shot(0), true, async () => null), null)
  // Somebody who comes back to a photo later may have left the place it shows. The same photo a
  // minute on, at a stronger level, still counts.
  assert.ok(await eligibleUpload(shot(5), true, async () => live))
  assert.equal(await eligibleUpload(shot(11), true, () => assert.fail('asked for the location')), null)
  // no location in the file, so the person isn't asked for theirs
  assert.equal(await eligibleUpload(new Blob(), false, () => assert.fail('asked for the location')), null)
})

test('a question about the location that nobody answers does not hold the photo up', async (t) => {
  const { locationReading } = await import('../src/lib/phone-access.ts')
  const real = Object.getOwnPropertyDescriptor(globalThis, 'navigator')
  t.after(() => Object.defineProperty(globalThis, 'navigator', real))
  Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { geolocation: { getCurrentPosition() {} } } })
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const reading = locationReading()
  t.mock.timers.tick(60_000)
  assert.equal(await Promise.race([reading, new Promise((done) => setImmediate(done, 'still waiting'))]), null)
})

test('a photo from somewhere else is sent without any location, and never half of one', async () => {
  const { fixForm } = await import('../src/lib/api.ts')
  const photo = new File(['photo'], 'IMG_0001.jpg', { type: 'image/jpeg' })
  const [here, elsewhere] = [{ lat: 0.01, lon: 0.02 }, null].map((where) =>
    Object.fromEntries(fixForm(photo, where, 'proof', 'strong')),
  )
  assert.deepEqual([here.lat, here.lon, here.compare], ['0.01', '0.02', 'true'])
  for (const key of ['lat', 'lon', 'compare']) assert.equal(key in elsewhere, false, key)
  for (const form of [here, elsewhere]) {
    for (const key of ['consent', 'consent_original', 'age_18_plus', 'stream']) assert.equal(form[key], 'true', key)
    assert.equal(form.level, 'strong')
    assert.equal(form.turnstile_token, 'proof')
    assert.equal(form.image.name, 'photo')
    assert.match(form.visit, /^[0-9a-f]{32}$/)
  }
  assert.equal(here.visit, elsewhere.visit) // the same made-up names in every photo, until the page opens again
  const { fixForm: opened } = await import('../src/lib/api.ts?again')
  assert.notEqual(opened(photo, null, null, 'normal').get('visit'), here.visit)
})

test('the server path only displays a pass for a complete, consistent live result', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const before = uploadSample('blob:test', [150, 120])
  const reply = passing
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

test('a location saved in the file is listed as removed, after what the server changed', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const plate = { kind: 'license_plate', box: [0.2, 0.4, 0.6, 0.8], action: 'swapped' }
  const list = (located) =>
    resultSample(uploadSample('blob:test', [150, 120], located), { ...passing, fixes: [plate] }, false).sample.clues.map(
      (c) => [c.n, c.type, c.fix],
    )
  const swapped = [1, 'Licence plate', 'An ordinary look-alike']
  assert.deepEqual(list(false), [swapped])
  assert.deepEqual(list(true), [swapped, [2, 'Location in the file', 'Removed']])
})

test('an example answer shows no band at all', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const reply = { ...passing, before: { band: 'block' } }
  const { sample } = resultSample(uploadSample('blob:test', [150, 120]), reply, true)
  assert.deepEqual([sample.before, sample.after], [undefined, undefined])
})

test('a photo sent without a location comes back fixed, with no band before or after', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const sign = { kind: 'street_sign', box: [0.2, 0.4, 0.6, 0.8], action: 'swapped' }
  const answer = (reasons) => ({
    ...passing,
    before: null,
    fixes: [sign],
    after: { ...passing.after, band: 'unknown', passed: false, reasons, near_chance: { town: false, street: false } },
  })
  const run = (reasons) => resultSample(uploadSample('blob:test', [150, 120]), answer(reasons), false)
  const { sample, outcome, why } = run(['no_location'])
  assert.equal(outcome, 'unscored')
  assert.match(why, /taken where you are now/)
  assert.deepEqual([sample.before, sample.after], [undefined, undefined])
  // nobody compared the made-up name with a place, so the list doesn't say it isn't near
  assert.equal(sample.clues[0].fix, 'Another street name')
  assert.match(run(['no_checks_left']).why, /this week/)
  assert.equal(run(['no_checks_left']).sample.clues[0].fix, 'A street not near you')
  assert.equal(run(['no_location', 'searchable_spot']).outcome, 'miss')
  assert.equal(run(['no_location', 'clue_finder_error']).outcome, 'unknown')
})

test('the photo shows each clue the server names, and each part once it has changed', async () => {
  const { track } = await import('../src/lib/api.ts')
  const found = [
    { kind: 'house_number', box: [0.1, 0.1, 0.2, 0.2] },
    { kind: 'street_sign', box: [0.6, 0.1, 0.8, 0.2] },
    { kind: 'business_name', box: [0.62, 0.22, 0.78, 0.3] },
    { kind: 'skyline', box: [0.1, 0.1, 5, 0.2] },
  ]
  let clues = track([], { type: 'found', clues: found })
  const state = () => clues.map((c) => [c.n, c.type, !!c.changed])
  assert.deepEqual(state(), [[1, 'House number', false], [2, 'Street sign', false], [3, 'Business name', false]])
  assert.deepEqual(clues[0].rect, { x: 10, y: 10, w: 10, h: 10 })
  // one change covers the sign and the name under it
  clues = track(clues, { type: 'fixed', kind: 'street_sign', box: [0.55, 0.05, 0.85, 0.35] })
  assert.deepEqual(state(), [[1, 'House number', false], [2, 'Street sign', true], [3, 'Business name', true]])
  assert.equal(track(clues, { type: 'checking' }), clues)
  assert.equal(track(clues, { type: 'fixed', kind: 'street_sign', box: [0.5, 0.5, 0.5, 0.5] }), clues)
  // a change to something the first look missed joins the list; a kind from a newer server still has a name
  clues = track(clues, { type: 'fixed', kind: 'added_later', box: [0.4, 0.8, 0.5, 0.9] })
  assert.deepEqual(state().at(-1), [4, 'Scene detail', true])
})

test('a clue that was changed and still shows is one clue, and says so', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const { missLead } = await import('../src/lib/outcome.ts')
  const name = { kind: 'business_name', box: [0.6, 0.6, 0.8, 0.7] }
  const run = (left) =>
    resultSample(
      uploadSample('blob:test', [150, 120]),
      {
        ...passing,
        fixes: [{ ...name, action: 'swapped' }],
        not_fixed: [{ ...name, reason: 'still_found', ...left }],
        after: { ...passing.after, passed: false, band: 'town', reasons: ['searchable_town'] },
      },
      false,
    ).sample.clues
  const list = (left) => run(left).map((c) => [c.n, c.type, c.fix])
  assert.deepEqual(list({ box: [0.61, 0.59, 0.8, 0.7] }), [[1, 'Business name', 'Changed, but it still gives a clue']])
  assert.equal(missLead(run({}), 'town'), 'The business name still gives your town away, and painting it out would show. Choose a photo without it.')
  // another one somewhere else, or something else in the same place, is a clue of its own
  assert.equal(list({ box: [0.1, 0.1, 0.2, 0.2] }).length, 2)
  assert.equal(list({ kind: 'street_sign' }).length, 2)
  assert.throws(() => run({ kind: 'added_later' }))
})

test('each change says what is there now: a stand-in, nothing to read, or nothing at all', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const box = [0.2, 0.4, 0.6, 0.8]
  const said = (kind, action) =>
    resultSample(uploadSample('blob:test', [120, 80]), { ...passing, fixes: [{ kind, box, action }] }, false).sample.clues[0].fix
  assert.equal(said('business_name', 'filled'), 'Cleared')
  // a garden ornament or a tower is gone: there is no "it" left to read
  for (const kind of ['yard_decor', 'tower', 'road_marking', 'instruction_text'])
    assert.equal(said(kind, 'filled'), 'Taken out')
  assert.equal(said('yard_decor', 'swapped'), 'An ordinary look-alike')
  assert.equal(said('house_number', 'swapped'), 'A made-up number')
  assert.equal(said('boarding_pass', 'swapped'), 'Made-up details')
  assert.equal(said('qr_code', 'swapped'), 'Redrawn with fake data')
  assert.equal(said('qr_code', 'filled'), 'Cleared')
})

test('an absent first result cannot become a fake before and after comparison', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const original = uploadSample('blob:test', [120, 80])
  const input = passing
  for (const before of [null, { band: 'unknown' }, { band: 'other' }]) {
    const { sample, outcome } = resultSample(original, { ...input, before }, false)
    // the fixed photo did pass; there is just nothing to compare it with
    assert.deepEqual([outcome, sample.before, sample.after], ['result', undefined, 'far'])
  }
  for (const entry of [
    { kind: 'untrusted', box: [0.2, 0.4, 0.6, 0.8], action: 'filled' },
    { kind: 'house_number', box: [1, 0.2, 4, 0.8], action: 'filled' },
    { kind: 'house_number', box: [0.2, 0.4, 0.6, 0.8], action: 'new' },
  ])
    assert.throws(() => resultSample(original, { ...input, before: { band: 'town' }, fixes: [entry] }, false))
})

test('every clue kind the server can name shows up in the result', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const box = [0.2, 0.4, 0.6, 0.8]
  const reply = {
    photo: 'data:image/jpeg;base64,/9j/2Q==',
    fixes: serverKinds.map((kind) => ({ kind, box, action: 'swapped' })),
    not_fixed: serverKinds.map((kind) => ({ kind, box: [0.7, 0.1, 0.9, 0.3], reason: 'still_found' })), // another one
    before: { band: 'block' },
    after: {
      band: 'town',
      passed: false,
      reasons: ['searchable'],
      clues: serverKinds.map((kind) => ({ kind, box, confirmed: null, warning_only: false })),
      hidden_data: [],
      near_chance: { town: false, street: true },
      checklist_hits: [],
      tested_against: 'prescreen',
    },
  }
  const { outcome, sample } = resultSample(uploadSample('blob:test', [150, 120]), reply, false)
  assert.equal(outcome, 'miss')
  assert.equal(sample.clues.length, 2 * serverKinds.length)
  assert.ok(sample.clues.every((clue) => clue.type && clue.group && clue.fix))
})

test('a check that breaks ends on "couldn\'t check", and only what the person can fix goes back', async () => {
  const { afterError } = await import('../src/lib/outcome.ts')
  const { ApiError } = await import('../src/lib/api.ts')
  for (const status of [400, 403, 429]) assert.equal(afterError(new ApiError('', status)), 'consent')
  for (const status of [0, 404, 500, 503]) assert.equal(afterError(new ApiError('', status)), 'unknown')
  // the server can't be reached: fetch throws a TypeError, a slow one a TimeoutError
  assert.equal(afterError(new TypeError('Failed to fetch')), 'unknown')
  assert.equal(afterError(new DOMException('', 'TimeoutError')), 'unknown')
  // a stronger level that breaks leaves the answer there was, and the copy it is about
  for (const status of [0, 429, 503]) assert.equal(afterError(new ApiError('', status), 'miss'), 'miss')
})

test('too many photos from one network at once is not reported as the hourly limit', async () => {
  const { refused } = await import('../src/lib/api.ts')
  const soon = refused(new Response('', { status: 429, headers: { 'Retry-After': '60' } }))
  assert.match(soon.message, /from your network\. Try again in a minute/)
  assert.match(refused(new Response('', { status: 429 })).message, /Try again in an hour/)
  // the header alone doesn't mean it
  assert.match(refused(new Response('', { status: 503, headers: { 'Retry-After': '60' } })).message, /tomorrow/)
})

test('a server that breaks says when to try again, and nothing about what is saved', async () => {
  const { refused } = await import('../src/lib/api.ts')
  // an earlier answer can stand beside it, with "Saved to your account"
  assert.equal(refused(new Response('', { status: 500 })).message, 'Something went wrong on our side. Try again in a few minutes.')
})

test('a stream that breaks part way is not reported as the daily limit', async () => {
  const { readFix } = await import('../src/lib/api.ts')
  const stream = (...lines) =>
    new Response(lines.map((l) => JSON.stringify(l) + '\n').join(''), {
      headers: { 'content-type': 'application/x-ndjson' },
    })
  const seen = []
  await assert.rejects(
    readFix(stream({ type: 'found', clues: [] }, { type: 'error', detail: 'today' }), (e) => seen.push(e.type)),
    (e) => e.status === 500 && !/today|tomorrow/i.test(e.message),
  )
  assert.deepEqual(seen, ['found'])
  await assert.rejects(readFix(stream({ type: 'checking' })), (e) => e.status === 0)
  // unless it says so itself: the account that pays for the AI ran dry, and trying again would end the same way
  await assert.rejects(
    readFix(stream({ type: 'found', clues: [] }, { type: 'error', status: 503, detail: 'today' })),
    (e) => e.status === 503 && e.over && /out of checks for now\. Try again tomorrow/.test(e.message),
  )
})

test('the same lines are read as events, in any pieces, or as plain lines from an older server', async () => {
  const { readFix } = await import('../src/lib/api.ts')
  const lines = [
    { type: 'found', clues: [{ kind: 'street_sign', box: [0.1, 0.1, 0.2, 0.2] }] },
    { type: 'fixed', kind: 'street_sign', box: [0.1, 0.1, 0.2, 0.2] },
    { type: 'checking' },
    { type: 'again' },
    { type: 'checking' },
  ]
  const answer = (type, text, size) => {
    const bytes = new TextEncoder().encode(text)
    const body = new ReadableStream({
      start(c) {
        for (let i = 0; i < bytes.length; i += size) c.enqueue(bytes.slice(i, i + size))
        c.close()
      },
    })
    return new Response(body, { headers: { 'content-type': type } })
  }
  const all = [...lines, { type: 'error' }].map((l) => JSON.stringify(l))
  const kinds = {
    // the empty lines keep the connection open while the server paints
    'text/event-stream; charset=utf-8': all.map((l) => `\ndata: ${l}\n\n`).join(''),
    'application/x-ndjson': all.map((l) => `\n${l}\n`).join(''),
  }
  for (const [type, text] of Object.entries(kinds))
    for (const size of [1, 7, 5000]) {
      const seen = []
      await assert.rejects(readFix(answer(type, text, size), (p) => seen.push(p)), (e) => e.status === 500)
      assert.deepEqual(seen, lines, `${type}, ${size} bytes at a time`)
    }
})

test('a connection that goes quiet counts as lost, and one that is only slow does not', async (t) => {
  const { readFix } = await import('../src/lib/api.ts')
  t.mock.timers.enable({ apis: ['setInterval'] })
  let line
  const body = new ReadableStream({ start: (c) => void (line = (text) => c.enqueue(new TextEncoder().encode(text))) })
  let ended
  readFix(new Response(body, { headers: { 'content-type': 'text/event-stream' } })).catch((e) => (ended = e))
  const pass = async (seconds) => {
    for (let s = 0; s < seconds; s += 5) t.mock.timers.tick(5000)
    await new Promise((done) => setTimeout(done, 5))
  }
  // the server sends an empty line every ten seconds while the image model works
  for (let i = 0; i < 12; i++) {
    line('\n')
    await pass(20)
  }
  assert.equal(ended, undefined)
  await pass(60)
  assert.equal(ended?.status, 0)
  assert.match(ended.message, /lost the connection/)
})

test('another round of swaps leaves the list of clues as it is', async () => {
  const { track } = await import('../src/lib/api.ts')
  const box = [0.1, 0.1, 0.2, 0.2]
  const clues = [{ type: 'found', clues: [{ kind: 'street_sign', box }] }, { type: 'fixed', kind: 'street_sign', box }].reduce(track, [])
  for (const type of ['checking', 'again']) assert.equal(track(clues, { type }), clues)
})

test('the reason a photo stays findable names what was swapped only when something was', async () => {
  const { missLead } = await import('../src/lib/outcome.ts')
  const rect = { x: 1, y: 1, w: 1, h: 1 }
  const sign = { n: 1, type: 'Street sign', group: '', rect, fix: 'Swapped' }
  const tower = { n: 2, type: 'Skyline', group: '', rect, fix: 'Kept' }
  const gps = { n: 3, type: 'Location in the file', group: '', fix: 'Removed' }
  assert.equal(
    missLead([tower, gps], 'town'),
    'The skyline still gives your town away, and painting it out would show. Choose a photo without it.',
  )
  assert.match(missLead([tower], 'block'), /gives your block away/)
  assert.match(missLead([tower]), /gives the place away/) // no score, so no telling how near
  assert.match(missLead([sign, sign, tower]), /^We swapped the street sign\. /)
  assert.match(missLead([sign, tower]), /^We swapped the street sign\. The skyline still gives/)
  assert.match(missLead([sign, gps]), /^The view itself/)
})

test('a fix that was not enough offers the next level, and only the last one gives up', async () => {
  const { missLead, missTitle } = await import('../src/lib/outcome.ts')
  const rect = { x: 1, y: 1, w: 1, h: 1 }
  const sign = { n: 1, type: 'Street sign', group: '', rect, fix: 'Swapped' }
  const tower = { n: 2, type: 'Skyline', group: '', rect, fix: 'Kept: it still gives a clue' }
  assert.equal(missTitle([sign, tower], 'town', 'strong'), 'It still gives your town away')
  assert.equal(missTitle([sign], undefined, 'max'), 'It still gives the place away') // no score, so no telling how near
  assert.equal(missTitle([sign, tower], 'town'), 'We can’t hide this one')
  assert.equal(
    missLead([sign, tower], 'town', 'strong'),
    'We swapped the street sign. The skyline still shows. Strong changes more of the photo.',
  )
  assert.equal(
    missLead([sign], 'town', 'max'),
    'We swapped the street sign. What’s left is the view itself. Max changes more of the photo. It may look edited.',
  )
})

test('a photo where every clue had to stay is not one without a clue', async () => {
  const { leftIn } = await import('../src/lib/outcome.ts')
  const { PART_OF_VIEW } = await import('../src/lib/api.ts')
  const rect = { x: 1, y: 1, w: 1, h: 1 }
  const stayed = { n: 1, type: 'Street sign', group: '', rect, fix: 'Kept: it still gives a clue' }
  const swapped = { n: 2, type: 'House number', group: '', rect, fix: 'A made-up number' }
  const hills = { n: 3, type: 'Skyline', group: '', rect, fix: PART_OF_VIEW }
  const gps = { n: 4, type: 'Location in the file', group: '', fix: 'Removed' }
  assert.equal(leftIn([]), undefined)
  assert.equal(leftIn([stayed]), 'What we left in')
  assert.equal(leftIn([stayed, swapped]), undefined) // the list says it, beside what was swapped
  assert.equal(leftIn([stayed, hills]), 'The view')
  // what went from the file was never in the picture
  assert.equal(leftIn([stayed, gps]), 'What we left in')
  assert.equal(leftIn([gps]), undefined)
})

test('what Normal left in because it is the view is named, and blamed only if nothing else still shows', async () => {
  const { resultSample, uploadSample } = await import('../src/lib/api.ts')
  const { missLead, missTitle, viewLeft } = await import('../src/lib/outcome.ts')
  const part = (kind, x) => ({ kind, box: [x, 0.1, x + 0.1, 0.2], reason: 'part_of_the_scene' })
  const sign = { kind: 'street_sign', box: [0.8, 0.8, 0.9, 0.9] }
  const run = (left, after = {}) =>
    resultSample(
      uploadSample('blob:test', [150, 120]),
      { ...passing, fixes: [{ ...sign, action: 'swapped' }], not_fixed: left, after: { ...passing.after, ...after } },
      false,
    )
  const names = (...kinds) => viewLeft(run(kinds.map((kind, i) => part(kind, i / 5))).sample.clues)
  assert.equal(names('skyline', 'vegetation', 'skyline'), 'The view')
  assert.equal(names('landmark'), 'The landmark')
  assert.equal(names('house', 'house'), 'The house')
  assert.equal(names('house', 'skyline'), 'The view')
  assert.equal(names(), undefined)
  // it doesn't stand in the way of a pass: our check missed with it
  assert.equal(run([part('skyline', 0)]).outcome, 'result')
  const failed = { passed: false, band: 'town', reasons: ['searchable_town'] }
  const miss = (...left) => {
    const { outcome, sample } = run(left, failed)
    assert.equal(outcome, 'miss')
    return [missTitle(sample.clues, sample.after, 'strong'), missLead(sample.clues, sample.after, 'strong')]
  }
  assert.deepEqual(miss(part('landmark', 0)), ['The landmark still gives your town away', 'Normal keeps it. Strong changes it.'])
  const [title, lead] = miss(part('skyline', 0), { ...part('business_name', 0.3), reason: 'still_found' })
  assert.equal(title, 'It still gives your town away')
  assert.match(lead, /The skyline and the business name still show\. Strong changes more/)
})

test('the receipt says what left the device, what stayed and what is kept', async () => {
  const { receipt } = await import('../src/lib/outcome.ts')
  const lines = (sent) => Object.fromEntries(receipt({ size: [1536, 2048], located: true, saved: [], ...sent }))
  const here = lines({ saved: ['location', 'time', 'camera'] })
  assert.deepEqual(here.Sent, [
    'A copy of the picture, 1,536 × 2,048 pixels, for our server and the AI services it uses',
    'Your location, rounded to about 100 m',
    'A random number for this visit, so your photos get the same new names',
  ])
  assert.deepEqual(here['Stayed here'], ['The original, with the location, time and camera saved in it'])
  assert.deepEqual(here['Kept by us'], ['Counts, and a photo fingerprint for seven days'])
  assert.deepEqual(here['AI services'], ['Also got the names of streets and towns around you', 'May keep both for up to 55 days, to look for abuse'])
  const elsewhere = lines({ located: false, saved: ['camera'] })
  assert.equal(elsewhere.Sent[1], 'No location')
  assert.deepEqual(elsewhere['Stayed here'], ['The original, with the camera saved in it'])
  assert.deepEqual(elsewhere['Kept by us'], ['Counts only'])
  assert.deepEqual(elsewhere['AI services'], ['May keep a copy for up to 55 days, to look for abuse'])
  assert.deepEqual(lines({})['Stayed here'], ['The original'])
})
