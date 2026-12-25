import assert from 'node:assert/strict'
import test from 'node:test'
import { copyToSend, MAX_MB, openPicked, refusal } from '../src/lib/photo.ts'

test('an empty file is called empty, and only a big one too big', () => {
  assert.match(refusal({ size: 0 }), /empty/)
  assert.equal(refusal({ size: 1 }), undefined)
  assert.equal(refusal({ size: MAX_MB * 1024 * 1024 }), undefined)
  assert.match(refusal({ size: MAX_MB * 1024 * 1024 + 1 }), new RegExp(`up to ${MAX_MB} MB`))
})

// a browser with just enough in it to open a photo and draw it; `paints` is whether drawing leaves anything, `hands` what
// it says is there
function browser(t, paints, hands = (pixel) => pixel) {
  const opened = []
  let pixel = [0, 0, 0, 0] // of the canvas: the white ground counts as well, if it comes before the look
  const ctx = {
    drawImage: () => paints && (pixel = [90, 80, 70, 255]),
    fillRect: () => (pixel = [...ctx.fillStyle.match(/\w{2}/g).map((x) => parseInt(x, 16)), 255]),
    clearRect: () => (pixel = [0, 0, 0, 0]),
    getImageData: () => ({ data: hands(pixel) }),
  }
  const canvas = { getContext: () => ctx, toBlob: (done, type) => done(new Blob(['copy'], { type })) }
  globalThis.document = { createElement: () => canvas }
  globalThis.Image = class {
    naturalWidth = 4032
    naturalHeight = 3024
    set src(url) {
      opened.push(url)
      queueMicrotask(() => this.onload())
    }
  }
  t.after(() => {
    delete globalThis.document
    delete globalThis.Image
  })
  return opened
}

// Safari on an iPhone drew nothing of a photo that the page was putting on the screen at that moment, and said nothing
test('the copy to send is not drawn from the picture on the page', async (t) => {
  const opened = browser(t, true)
  const gone = t.mock.method(URL, 'revokeObjectURL')
  const file = new File(['a photo'], 'x.jpg', { type: 'image/jpeg' })
  const picked = await openPicked(file, () => {})
  assert.equal(picked.photo, file)
  const copy = await copyToSend(picked.photo)
  assert.deepEqual(copy.size, [2048, 1536])
  assert.equal(copy.photo.type, 'image/jpeg')
  assert.equal(opened.length, 2)
  assert.notEqual(opened[1], picked.url)
  assert.deepEqual(gone.mock.calls.map((c) => c.arguments[0]), [opened[1]]) // the page still shows the other one
})

test('a copy with nothing on it is never sent', async (t) => {
  browser(t, false)
  assert.equal(await copyToSend(new Blob(['a photo'])), null)
})

// as Tor Browser does, against fingerprinting
test('nor is one from a browser that hands out made-up pixels', async (t) => {
  browser(t, true, () => [212, 9, 140, 255])
  assert.equal(await copyToSend(new Blob(['a photo'])), null)
})
