import test from 'node:test'
import assert from 'node:assert/strict'

test('prices, times and road orders are not read as addresses, streets or plates', async () => {
  const { classify } = await import('../src/worker/regions.ts')
  for (const text of ['$4.99', '10.30', '2.5 KG', 'ONE WAY', 'WRONG WAY', 'DRIVE THRU', 'DRIVE-IN', 'ROAD WORK AHEAD'])
    assert.equal(classify(text), 'business_name', text)
  for (const text of ['LIMIT 25', 'EXIT 12', 'GATE B', 'ROUTE 7']) assert.equal(classify(text), 'business_name', text)
})

test('a street, web address or unit number next to an ordinary phrase still fails', async () => {
  const { classify, hard } = await import('../src/worker/regions.ts')
  assert.equal(classify('ONE WAY EXAMPLE ST'), 'street_sign')
  assert.equal(classify('SAMPLE WAY'), 'street_sign')
  assert.equal(classify('EXAMPLE DRIVE'), 'street_sign')
  for (const text of ['sample.test', 'www.sample.test', 'name@sample.test', 'APT 4B', 'Suite #210', 'Unit 7'])
    assert.equal(classify(text), 'map_or_address_text', text)
  for (const text of ['ONE WAY EXAMPLE ST', 'APT 4B', '101 EXAMPLE ST']) assert.ok(hard(classify(text)), text)
  assert.equal(classify('7ABC123'), 'license_plate')
  assert.equal(classify('AB 123 CD'), 'license_plate')
})

test('words found in every town stay as they are, however the reader spaced or misread them', async () => {
  const { common } = await import('../src/worker/common.ts')
  for (const text of ['STOP', 'Stop.', 'ST0P', 'EX1T', 'ONEWAY', 'Do Not Enter', 'HAPPYBIRTHDAY', 'Happy Birthday!', '4-WAY', 'SPEED LIMIT 25'])
    assert.ok(common(text), text)
})

test('names, trades, places, listings, other languages and bare numbers are never waved through', async () => {
  const { common } = await import('../src/worker/common.ts')
  for (const text of ['STOP & SAMPLE', 'SAMPLE HOME', 'FOR SALE', 'DEAD END', 'SCHOOL', 'PIZZA', 'ALTO', 'PARE', 'ARRÊT', '1', '15', '0', '1010', '25', 'EXIT 12', 'O', ''])
    assert.equal(common(text), false, text)
})

test('only a round number right under the word is a speed limit', async () => {
  const { withoutCommon } = await import('../src/worker/common.ts')
  const line = (kind, text, box) => ({ kind, text, box })
  const speed = line('business_name', 'SPEED', [0.4, 0.2, 0.5, 0.23])
  const limit = line('business_name', 'LIMIT', [0.4, 0.24, 0.5, 0.27])
  const kept = (...hits) => withoutCommon(hits).map((h) => h.text)
  assert.deepEqual(kept(speed, limit, line('house_number', '25', [0.41, 0.28, 0.49, 0.34])), [])
  // beside the sign, far below it, not a limit, or with no sign at all: still a number that must fail
  assert.deepEqual(kept(limit, line('house_number', '25', [0.7, 0.28, 0.78, 0.34])), ['25'])
  assert.deepEqual(kept(limit, line('house_number', '25', [0.41, 0.6, 0.49, 0.66])), ['25'])
  assert.deepEqual(kept(limit, line('house_number', '28', [0.41, 0.28, 0.49, 0.34])), ['28'])
  assert.deepEqual(kept(line('house_number', '25', [0.41, 0.28, 0.49, 0.34])), ['25'])
})

test('a common word cut from a longer name does not hide the rest of the name', async () => {
  const { withoutCommon } = await import('../src/worker/common.ts')
  const { unique } = await import('../src/worker/regions.ts')
  const whole = { kind: 'business_name', text: 'STOP & SAMPLE', box: [0.2, 0.2, 0.6, 0.3] }
  const cut = { kind: 'business_name', text: 'STOP', box: [0.2, 0.2, 0.32, 0.3] }
  assert.deepEqual(
    unique(withoutCommon([cut, whole])).map((h) => h.text),
    ['STOP & SAMPLE'],
  )
})
