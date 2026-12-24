import assert from 'node:assert/strict'
import test from 'node:test'
import { beforeLeaving, navigate } from '../src/lib/hash-location.ts'
import { askOnce, holdTop, stay } from '../src/lib/leave.ts'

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
    open: (hash) => void entries.splice(++at, Infinity, { hash, state: null }),
    press: () => page.dispatchEvent(new Event('click')),
  })
}

test('going back says first what would be lost, and leaves the second time', () => {
  const page = tab()
  const said = []
  const guard = stay(page, (words) => said.push(words))
  guard.now('being fixed')
  page.back()
  assert.deepEqual([page.location.hash, said], ['#/check', ['being fixed']])
  page.back()
  assert.deepEqual([page.location.hash, said.length], ['#/', 1])
})

test('somebody who went back during the fix is told again once it is something else they would lose', () => {
  const page = tab()
  const said = []
  const guard = stay(page, (words) => said.push(words))
  guard.now('being fixed')
  page.back()
  guard.now('not saved') // the fix is done, and nobody has pressed anything
  page.back()
  assert.deepEqual([page.location.hash, said], ['#/check', ['being fixed', 'not saved']])
  page.back()
  assert.deepEqual([page.location.hash, said.length], ['#/', 2])
})

test('while the next page is coming, nothing is put into the history under its address', () => {
  const page = tab()
  const guard = stay(page, () => {})
  guard.now('being fixed')
  page.open('#/settings')
  page.press()
  guard.now('not saved')
  assert.equal(page.history.state, null)
})

test('somebody who stays is told again the next time', () => {
  const page = tab()
  const said = []
  const guard = stay(page, (words) => said.push(words))
  guard.now('not saved')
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

test('a pull down at the top does not load the page again, and every other movement goes on', () => {
  const page = Object.assign(new EventTarget(), { scrollTop: 0, parentElement: null })
  const free = holdTop(page)
  const heard = (type, ...touches) => {
    const e = Object.assign(new Event(type, { cancelable: true }), { touches: touches.map(([clientX, clientY]) => ({ clientX, clientY })) })
    return page.dispatchEvent(e)
  }
  const pull = (...to) => (heard('touchstart', [100, 200]), to.map((at) => heard('touchmove', at)))
  assert.deepEqual(pull([100, 204], [101, 230], [102, 300]), [true, false, false])
  assert.deepEqual(pull([140, 220], [100, 150]), [true, true]) // sideways, and up
  assert.ok(heard('touchstart', [100, 200], [200, 200]) && heard('touchmove', [100, 260], [200, 160])) // two that zoom
  page.parentElement = { scrollTop: 40, parentElement: null } // the page, or a sheet, that can go back up
  assert.deepEqual(pull([100, 260]), [true])
  page.parentElement = null
  globalThis.visualViewport = { scale: 2 }
  assert.deepEqual(pull([100, 260]), [true])
  delete globalThis.visualViewport
  free()
  assert.deepEqual(pull([100, 260]), [true])
})

test('whoever goes on pressing the link leaves', () => {
  const said = []
  const mayLeave = askOnce(() => 'not saved', (words) => said.push(words))
  assert.deepEqual([1000, 1400, 1800, 2200].map((ms) => mayLeave(ms)), [false, false, false, true])
  assert.equal(said.length, 1)
})

test('once that message has been taken down, the next press is told again', () => {
  const gone = []
  const mayLeave = askOnce(() => 'not saved', (_words, taken) => gone.push(taken))
  assert.equal(mayLeave(1000), false)
  gone[0]() // a sheet was opened, and closed again
  assert.equal(mayLeave(3000), false)
  gone[0]() // the first one, not the one that is there now
  assert.equal(mayLeave(5000), true)
})

test('whatever leads to another page asks the page that is open', (t) => {
  const location = new URL('https://site.example/#/check')
  const history = { pushState: (_state, _title, url) => (location.href = url), replaceState() {} }
  Object.assign(globalThis, { location, history, HashChangeEvent: Event, dispatchEvent() {}, scrollY: 0 })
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
  const said = []
  const guard = stay(page, (words) => said.push(words))
  guard.now('not saved')
  guard.now() // saved
  page.press()
  page.back()
  assert.deepEqual([page.location.hash, said], ['#/', []])

  const other = tab()
  const first = stay(other, () => {})
  first.now('not saved')
  first.stop() // another page was opened, and somebody comes back from it
  const later = stay(other, (words) => said.push(words))
  other.back()
  assert.deepEqual([other.location.hash, said], ['#/', []])
  later.stop()
})
