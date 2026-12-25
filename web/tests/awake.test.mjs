import assert from 'node:assert/strict'
import { beforeEach, test } from 'node:test'
import { setImmediate as soon } from 'node:timers/promises'
import { stayAwake } from '../src/lib/awake.ts'

let locks, refuse
beforeEach(() => {
  locks = []
  refuse = false
  globalThis.document = Object.assign(new EventTarget(), { visibilityState: 'visible' })
  const wakeLock = {
    request: async (type) => {
      if (refuse) throw new Error('NotAllowedError')
      const lock = { type, on: true, release: async () => (lock.on = false) }
      locks.push(lock)
      return lock
    },
  }
  Object.defineProperty(globalThis, 'navigator', { value: { wakeLock }, configurable: true })
})
const look = (state) => {
  document.visibilityState = state
  document.dispatchEvent(new Event('visibilitychange'))
}
const on = () => locks.map((l) => l.on)

test('the screen stays on until the work is over, also after a look at another app', async () => {
  const sleep = stayAwake()
  await soon()
  assert.deepEqual(locks, [{ type: 'screen', on: true, release: locks[0].release }])
  look('hidden')
  locks[0].on = false // as the browser does
  look('visible')
  await soon()
  assert.deepEqual(on(), [false, true])
  sleep()
  look('visible')
  await soon()
  assert.deepEqual(on(), [false, false])
})

test('work that is over before the browser has answered leaves the screen alone', async () => {
  stayAwake()()
  await soon()
  assert.deepEqual(on(), [false])
})

test('a browser that refuses, or knows nothing of it, changes nothing', async () => {
  refuse = true
  stayAwake()()
  navigator.wakeLock = undefined
  stayAwake()()
  await soon()
  assert.deepEqual(locks, [])
})
