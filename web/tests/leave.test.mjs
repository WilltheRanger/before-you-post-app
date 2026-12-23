import assert from 'node:assert/strict'
import test from 'node:test'
import { beforeLeaving, navigate } from '../src/lib/hash-location.ts'
import { askOnce, stay } from '../src/lib/leave.ts'

/* A tab that came to the check page from the first page. `back` is the browser's button. */
function tab() {
  const page = new EventTarget()
  const entries = [{ hash: '#/' }, { hash: '#/check', state: null }]
  let at = 1
  const go = (step) => {
    if (!entries[at + step]) return
    at += step
    page.dispatchEvent(new Event('popstate'))
  }
  return Object.assign(page, {
    location: { get hash() { return entries[at].hash } },
    history: {
      get state() { return entries[at].state },
      pushState(state) { entries.splice(++at, Infinity, { hash: entries[at - 1].hash, state }) },
      back: () => go(-1),
    },
    back: () => go(-1),
    forward: () => go(1),
    press: () => page.dispatchEvent(new Event('click')),
  })
}

test('going back says first what would be lost, and leaves the second time', () => {
  const page = tab()
  const said = []
  let lose
  const guard = stay(page, () => lose, (words) => said.push(words))
  lose = 'being fixed'
  guard.arm()
  page.back()
  assert.deepEqual([page.location.hash, said], ['#/check', ['being fixed']])
  page.back()
  assert.deepEqual([page.location.hash, said.length], ['#/', 1])
})

test('somebody who stays is told again the next time', () => {
  const page = tab()
  const said = []
  const guard = stay(page, () => 'not saved', (words) => said.push(words))
  guard.arm()
  page.back()
  page.press()
  page.back()
  page.forward() // and changes their mind
  page.back()
  assert.deepEqual([page.location.hash, said.length], ['#/check', 3])
})

test('a link on the page says it too, and leaves with the next press while the message is there', () => {
  const said = []
  let lose = 'being fixed'
  const mayLeave = askOnce(() => lose, (words) => said.push(words))
  assert.deepEqual([1000, 1150, 1800].map(mayLeave), [false, false, false]) // a double press, and a third from somebody who isn't quick
  assert.equal(said.length, 1)
  assert.equal(mayLeave(3000), true)

  assert.deepEqual([20000, 26100].map(mayLeave), [false, false]) // the first message was gone by then
  lose = 'not saved'
  assert.equal(mayLeave(27500), false) // the message was about something else
  assert.deepEqual(said, ['being fixed', 'being fixed', 'being fixed', 'not saved'])
  lose = undefined
  assert.equal(mayLeave(28300), true)
})

test('whatever leads to another page asks the page that is open', (t) => {
  const location = new URL('https://site.example/#/check')
  const history = { pushState: (_state, _title, url) => (location.href = url) }
  Object.assign(globalThis, { location, history, HashChangeEvent: Event, dispatchEvent() {} })
  let may = false
  beforeLeaving(() => may)
  navigate('/')
  assert.equal(location.hash, '#/check')
  may = true
  navigate('/')
  assert.equal(location.hash, '#/')
  may = false
  beforeLeaving() // that page is closed
  navigate('/photos')
  assert.equal(location.hash, '#/photos')
})

test('without anything to lose one press is enough, wherever the page stands in the history', () => {
  const page = tab()
  let lose = 'not saved'
  const said = []
  const guard = stay(page, () => lose, (words) => said.push(words))
  guard.arm()
  lose = undefined // saved
  page.press()
  page.back()
  assert.deepEqual([page.location.hash, said], ['#/', []])

  const other = tab()
  const first = stay(other, () => 'not saved', () => {})
  first.arm()
  first.stop() // another page was opened, and somebody comes back from it
  const later = stay(other, () => undefined, (words) => said.push(words))
  other.back()
  assert.deepEqual([other.location.hash, said], ['#/', []])
  later.stop()
})
