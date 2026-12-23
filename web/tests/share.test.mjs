import assert from 'node:assert/strict'
import test from 'node:test'
import { download, share } from '../src/lib/share.ts'

const photo = new File(['jpeg'], 'fixed-photo.jpg', { type: 'image/jpeg' })

/* A device's share sheet: it takes one photo at a time, and `end` is what the person did with it. */
function sheet(t) {
  let open
  const now = t.mock.method(performance, 'now', () => 1000)
  Object.defineProperty(globalThis, 'navigator', {
    configurable: true,
    value: {
      share: () => {
        if (open) return Promise.reject(new DOMException('An earlier share has not yet completed', 'InvalidStateError'))
        return new Promise((resolve, reject) => {
          open = (name) => {
            open = undefined
            if (name) reject(new DOMException('', name))
            else resolve()
          }
        })
      },
    },
  })
  return { end: (name) => open(name), later: (ms) => now.mock.mockImplementation(() => 1000 + ms) }
}

test('a second press while the share sheet opens is not a failure', async (t) => {
  const device = sheet(t)
  const first = share(photo)
  device.later(200)
  assert.equal(await share(photo), 'left')
  device.end()
  assert.equal(await first, 'shared')
})

test('a sheet that was closed is no failure, one that is refused or stuck is', async (t) => {
  const device = sheet(t)
  device.later(3000)
  const closed = share(photo)
  device.end('AbortError')
  assert.equal(await closed, 'left')
  device.later(6000)
  const refused = share(photo)
  device.end('NotAllowedError')
  assert.equal(await refused, 'refused')
  device.later(9000)
  void share(photo) // some phones never say that a sheet has closed
  device.later(19000)
  assert.equal(await share(photo), 'refused')
})

test('a photo is saved once when the button is pressed twice', (t) => {
  const now = t.mock.method(performance, 'now', () => 1000)
  const saved = []
  globalThis.document = { createElement: () => ({ click() { saved.push([this.href, this.download]) } }) }
  t.after(() => delete globalThis.document)
  assert.equal(download('blob:one', 'fixed-photo.jpg'), true)
  now.mock.mockImplementation(() => 1300)
  assert.equal(download('blob:one', 'fixed-photo.jpg'), false)
  assert.equal(download('blob:two', 'fixed-photo.jpg'), true) // another photo
  now.mock.mockImplementation(() => 4000)
  assert.equal(download('blob:two', 'fixed-photo.jpg'), true) // asked for again
  assert.deepEqual(saved, [['blob:one', 'fixed-photo.jpg'], ['blob:two', 'fixed-photo.jpg'], ['blob:two', 'fixed-photo.jpg']])
})
