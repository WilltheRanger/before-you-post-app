import assert from 'node:assert/strict'
import test from 'node:test'
import { createElement } from 'react'
import { components } from './render.mjs'

const later = Math.floor(Date.now() / 1000) + 3600

test('only a session that has not ended counts as logged in', async () => {
  const { isProof } = await import('../src/lib/login.ts')
  assert.equal(isProof({ session: 'a.b', ends: later }), true)
  for (const bad of [{}, { email: 'ana@example.com' }, { session: '', ends: later }, { session: 'a.b' }, { session: 'a.b', ends: 1000 }, { session: 'a.b', ends: '9999999999' }])
    assert.equal(isProof(bad), false)
})

test('the code field keeps the keyboard while a code is checked', async (t) => {
  const { load, html } = await components(t)
  const { CodeInput } = await load('components/ui/code-input.tsx')
  const field = /<input[^>]*>/.exec(html(CodeInput, { value: '123456', onChange() {}, readOnly: true }))[0]
  assert.match(field, / aria-readonly="true"/)
  assert.doesNotMatch(field, / (disabled|readonly)=/i) // a phone puts its keyboard away for either
})

test('a code that takes the place of a wrong one is sent, as the first one is', async (t) => {
  const { load, html } = await components(t)
  const { CodeInput } = await load('components/ui/code-input.tsx')
  let now, sent
  const field = (value, more) => {
    now = value
    sent = []
    let input
    html(() => ((input = CodeInput({ value, onChange: (v) => (now = v), onComplete: (v) => sent.push(v), ...more })), null))
    return input.props
  }
  /** Whether the browser puts it in itself. */
  const comes = (event) => (text, value, more) => {
    let itself = true
    const stop = () => (itself = false)
    field(value, more)[event]({ data: text, clipboardData: { getData: () => text }, preventDefault: stop, stopPropagation: stop })
    return itself
  }
  const paste = comes('onPasteCapture')
  const press = comes('onBeforeInput') // a key, or what a phone's keyboard puts in at once
  /** The browser changed what is in the field, and the caret is there now. */
  const type = (text, caret, value) => {
    const props = field(value)
    const currentTarget = { value: text, selectionStart: caret }
    props.onInput({ currentTarget })
    if (currentTarget.value !== value) props.onChange(currentTarget.value)
    return [now, sent]
  }
  for (const text of ['123457', ' 123457\n', '123 457', '654321']) {
    assert.equal(paste(text, '123456'), false) // the browser would put it where the caret is
    assert.deepEqual([now, sent], [text.replace(/\D/g, ''), [now]])
  }
  assert.equal(paste('12', '123456'), true) // and does so with anything else
  assert.equal(paste('654321', '123456', { readOnly: true }), false) // being checked: neither a paste nor a key changes it
  assert.deepEqual([now, sent], ['123456', []])
  field('123456', { readOnly: true }).onChange('12345')
  assert.deepEqual([now, sent], ['123456', []])
  paste('654321', '12')
  assert.deepEqual([now, sent], ['654321', []]) // the field itself reports the first whole one

  assert.equal(press('654321', '123456'), false)
  assert.deepEqual([now, sent], ['654321', ['654321']])
  assert.equal(press('6', '123456'), true)
  assert.equal(press('a', '123456'), false)
  assert.deepEqual([now, sent], ['123456', []])

  assert.deepEqual(type('654321', 6, '123456'), ['654321', ['654321']]) // filled in by the phone
  assert.deepEqual(type('123457', 6, '123456'), ['123457', ['123457']]) // typed as far as the last box
  assert.deepEqual(type('123456', 6, '123456'), ['123456', ['123456']]) // where the same digit was
  assert.deepEqual(type('193456', 2, '123456'), ['193456', []]) // there may be more to come
  assert.deepEqual(type('13456', 1, '123456'), ['1', []]) // the 2 is taken out: 3456 would be in the wrong boxes
  assert.deepEqual(type('12345', 5, '123456'), ['12345', []])
})

test('a tablet can be turned while somebody types: both layouts are the same elements', async (t) => {
  const { load, html } = await components(t)
  const { AccountSplit } = await load('components/account/split.tsx')
  const { CompactContext } = await load('components/product/layout-context.ts')
  const [narrow, wide] = [true, false].map((value) => html(CompactContext.Provider, { value }, createElement(AccountSplit, null, createElement('input'))))
  const elements = (page) => page.replace(/ [^>]*/g, '')
  assert.notEqual(narrow, wide)
  assert.equal(elements(narrow), elements(wide))
})

test('a build without a server asks nobody for a code', async (t) => {
  const { askForCode, LoginError } = await import('../src/lib/login.ts')
  const fetch = t.mock.method(globalThis, 'fetch', async () => new Response('{}'))
  globalThis.location ??= { origin: 'https://app.example' }
  await assert.rejects(askForCode('ana@example.com'), LoginError)
  assert.equal(fetch.mock.callCount(), 0)
})
