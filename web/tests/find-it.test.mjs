import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const { LEVELS, clueAt, left, level, nothingAt, score, tells, won } = await import('../src/lib/find-it.ts')
const TALL = 1152 / 928
const [porch, pass] = LEVELS
const orders = (rest) => (rest.length ? rest.flatMap((id) => orders(rest.filter((o) => o !== id)).map((after) => [id, ...after])) : [[]])

test('the house number and its street are the front door, and a number alone is nothing', () => {
  assert.equal(level(porch, []), 0)
  assert.equal(level(porch, ['number']), 0)
  assert.equal(level(porch, ['street']), 1)
  assert.equal(level(porch, ['street', 'corner']), 2)
  assert.ok(won(porch, ['number', 'street']))
  assert.equal(level(porch, ['number', 'corner', 'skyline']), 2)
})

test('a booking opens with the name and the code, or with the barcode, which holds both', () => {
  assert.equal(level(pass, ['name']), 0)
  assert.equal(level(pass, ['code', 'route']), 1)
  assert.equal(level(pass, ['name', 'flight']), 2)
  assert.ok(won(pass, ['name', 'code']))
  assert.ok(won(pass, ['barcode']))
})

for (const l of LEVELS) {
  const all = orders(l.clues.map((c) => c.id))
  test(`${l.id}: in every order a clue never takes you further away, and all of them win`, () => {
    for (const order of all) {
      const levels = order.map((_, i) => level(l, order.slice(0, i + 1)))
      assert.deepEqual(levels, [...levels].sort(), order.join(' '))
      assert.ok(won(l, order))
    }
  })

  test(`${l.id}: the words read out agree with the level`, () => {
    for (const order of all)
      order.forEach((id, i) => {
        const before = order.slice(0, i)
        if (won(l, before)) return
        const says = /front door|opens the booking/.test(tells(l.clues.find((c) => c.id === id), before))
        assert.equal(says, won(l, [...before, id]), `${id} after ${before}`)
      })
  })

  test(`${l.id}: a tap in the middle of a clue finds it`, () => {
    for (const c of l.clues) assert.equal(clueAt(l, c.box.x + c.box.w / 2, c.box.y + c.box.h * (c.box.r ? 0.5 : 0.7), 5, TALL)?.id, c.id)
  })
}

test('a fingertip beside a clue finds it, a box that lies at an angle is hit where it is drawn, and a miss says what is there', () => {
  assert.equal(clueAt(porch, 75, 53.5, 5, TALL)?.id, 'number')
  assert.equal(clueAt(porch, 62, 55, 5, TALL), undefined)
  assert.match(nothingAt(porch, 62, 55), /door/)
  // the barcode's right end hangs lower than its left one
  assert.equal(clueAt(pass, 40, 74.5, 0, TALL)?.id, 'barcode')
  assert.equal(clueAt(pass, 14, 74.5, 0, TALL), undefined)
  assert.match(nothingAt(pass, 75, 30), /coffee/)
})

test('only the photo our server really answered says what the AI found, and it found these clues', () => {
  const recording = JSON.parse(readFileSync(new URL('../src/assets/recordings/porch.json', import.meta.url)))
  const boxes = recording.lines.find((l) => l.type === 'found').clues.map((c) => c.box)
  assert.equal(boxes.length, porch.clues.length)
  for (const { id, box } of porch.clues) {
    const [x, y] = [(box.x + box.w / 2) / 100, (box.y + box.h / 2) / 100]
    assert.ok(boxes.some(([x0, y0, x1, y1]) => x > x0 && x < x1 && y > y0 && y < y1), id)
  }
  assert.match(score(porch, ['number', 'street']), /The AI found all 4/)
  for (const order of orders(pass.clues.map((c) => c.id))) assert.doesNotMatch(score(pass, order), /AI/)
  assert.equal(score(pass, ['barcode']), 'One barcode was enough.')
})

for (const l of LEVELS)
  test(`${l.id}: the swap changes every clue once, and each stop takes you further away`, () => {
    assert.deepEqual(l.swaps.flatMap((s) => s.ids).sort(), l.clues.map((c) => c.id).sort())
    const steps = l.swaps.map((_, i) => left(l, l.swaps.slice(0, i + 1).flatMap((s) => s.ids)))
    assert.deepEqual(steps, [2, 1, 0])
  })
