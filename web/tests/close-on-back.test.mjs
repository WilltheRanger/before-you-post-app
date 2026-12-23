import assert from 'node:assert/strict'
import test from 'node:test'
import { closeOnBack } from '../src/lib/close-on-back.ts'

/* A phone's Back, as a browser with close watchers deals with it: the newest gets it and is used up, or the page goes back. */
const watchers = []
class CloseWatcher {
  constructor() {
    watchers.push(this)
  }
  destroy() {
    if (watchers.includes(this)) watchers.splice(watchers.indexOf(this), 1)
  }
}
function back() {
  const newest = watchers.pop()
  newest?.onclose?.()
  return newest ? 'closed' : 'left'
}
/* Something open over the page. It lets go of Back once it has closed, as its component does. */
function opened(name, open, stays = () => false) {
  open.push(name)
  const stop = closeOnBack(() => {
    if (stays()) return
    open.splice(open.indexOf(name), 1)
    stop()
  })
  return stop
}

test('Back closes what was opened last, then what is under it, and then leaves', () => {
  globalThis.CloseWatcher = CloseWatcher
  const open = []
  opened('a photo', open)
  opened('delete it?', open)
  assert.deepEqual([back(), ...open], ['closed', 'a photo'])
  assert.deepEqual([back(), ...open], ['closed'])
  assert.equal(back(), 'left')
})

test('what was closed in another way has no part in it any more', () => {
  const stop = opened('the menu', [])
  stop()
  assert.equal(back(), 'left')
})

test('a question that is being carried out stays, and still closes once it can', () => {
  const open = []
  let busy = true
  opened('delete it?', open, () => busy)
  assert.deepEqual([back(), ...open], ['closed', 'delete it?'])
  busy = false
  assert.deepEqual([back(), ...open], ['closed'])
  assert.equal(back(), 'left')
})

test('a browser without close watchers goes back as it always did', () => {
  delete globalThis.CloseWatcher
  assert.equal(closeOnBack(() => assert.fail()), undefined)
})
