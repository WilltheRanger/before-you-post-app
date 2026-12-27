import test from 'node:test'
import assert from 'node:assert/strict'

const { PART_OF_VIEW, resultSample, uploadSample } = await import('../src/lib/api.ts')
const { listed } = await import('../src/lib/listed.ts')
const { asksFirst, copyOf, missLead, passLead, toSave, unsaved } = await import('../src/lib/outcome.ts')

const after = {
  band: 'town',
  passed: false,
  reasons: ['searchable_town'],
  clues: [],
  checklist_hits: [],
  hidden_data: [],
  near_chance: { town: true, street: true },
  tested_against: 'prescreen',
}
const still = (kind, box) => ({ kind, box, reason: 'still_found' })

const sign = { n: 1, type: 'Street sign', group: 'Text', rect: { x: 10, y: 10, w: 20, h: 10 }, fix: 'A street not near you' }
const hills = { n: 2, type: 'Skyline', group: 'Landmarks', rect: { x: 0, y: 40, w: 100, h: 20 }, fix: PART_OF_VIEW }
const file = { n: 3, type: 'Location in the file', group: 'Hidden data', fix: 'Removed' }

test('leaving asks about a copy that was changed, and about every photo from the app’s own camera', () => {
  for (const clues of [[], [hills]]) {
    assert.equal(unsaved(clues, false), undefined) // it is still where they picked it
    assert.equal(unsaved(clues, true), 'Your photo isn’t saved.')
  }
  for (const clues of [[sign], [hills, file]])
    for (const camera of [false, true]) assert.equal(unsaved(clues, camera), 'Your fixed photo isn’t saved.')
})

test('the way back to the start asks first, except where another photo is all we can suggest', () => {
  assert.deepEqual(['result', 'unscored', 'miss'].map((step) => asksFirst(step, 'max')), [true, true, false])
  // a stronger level is what we suggest then, and today no photo gets a check
  assert.deepEqual(['normal', 'strong'].map((level) => asksFirst('miss', level)), [true, true])
  assert.equal(asksFirst('miss', 'max', 'We’re out of checks for now. Try again tomorrow.'), true)
})

test('two clues of one kind that still show are named once, with a verb to match', () => {
  const lead = (not_fixed, next) => {
    const answer = { photo: 'data:image/jpeg;base64,/9j/2Q==', fixes: [], not_fixed, before: { band: 'block' }, after }
    const { sample, outcome } = resultSample(uploadSample('blob:test', [150, 120]), answer, false)
    assert.equal(outcome, 'miss')
    return missLead(listed(sample.clues), sample.after, next)
  }
  const shops = [still('business_name', [0.1, 0.1, 0.2, 0.2]), still('business_name', [0.6, 0.6, 0.8, 0.7])]
  assert.equal(lead(shops, 'strong'), 'The business name still shows. Strong changes more of the photo.')
  assert.equal(lead(shops), 'The business name still gives your town away, and painting it out would show. Choose a photo without it.')
  // two kinds are two names
  assert.equal(
    lead([...shops, still('yard_sign', [0.3, 0.8, 0.4, 0.9])]),
    'The business name and the yard sign still give your town away, and painting them out would show. Choose a photo without them.',
  )
  // and so are some that are one kind
  const plants = [still('vegetation', [0, 0.4, 1, 0.7])]
  assert.equal(lead(plants, 'strong'), 'The trees or plants still show. Strong changes more of the photo.')
  assert.equal(lead(plants), 'The trees or plants still give your town away, and painting them out would show. Choose a photo without them.')
  assert.match(lead([still('yard_decor', [0.3, 0.8, 0.4, 0.9])]), /^The yard decorations still give /)
})

const left = (type) => ({ ...sign, n: 9, type, fix: 'Kept: it still gives a clue' })

test('what still shows beside a swapped clue of its kind is another one', () => {
  const lead = (type) => missLead([{ ...sign, type }, left(type)], 'town', 'strong')
  assert.equal(lead('Street sign'), 'We swapped the street sign. Another street sign still shows. Strong changes more of the photo.')
  // several things by their name, and one that can't be counted
  assert.match(lead('Trees or plants'), /^We swapped the trees or plants\. Other trees or plants still show\. /)
  assert.match(lead('Yard decorations'), /\. Other yard decorations still show\. /)
  assert.match(lead('Address text'), /\. Other address text still shows\. /)
  assert.equal(
    missLead([sign, left('Skyline'), left('Street sign')], 'town'),
    'We swapped the street sign. The skyline and another street sign still give your town away, and painting them out would show. Choose a photo without them.',
  )
})

test('a pass says that it is no distance and no promise, what stayed in the picture, and what to do about it', () => {
  const far = '“Far off” means it passed our check. It isn’t a distance or a promise'
  const tooBig = (type) => ({ ...left(type), fix: 'Kept: too big to change' })
  assert.equal(passLead([]), `We found nothing to swap. ${far}.`)
  assert.equal(passLead([sign, file]), `${far}, so look it over before you post.`)
  assert.equal(passLead([sign, tooBig('House style')]), `${far}: the house stayed. If people would know it, choose another photo.`)
  // what Normal keeps is the view, in a word
  assert.equal(passLead([hills, { ...hills, type: 'Trees or plants' }]), `${far}: the view stayed. If people would know it, choose another photo.`)
  assert.equal(
    passLead([sign, hills, tooBig('Business name')]),
    `${far}: the view and the business name stayed. If people would know them, choose another photo.`,
  )
  // a sample is nobody's photo to choose again
  assert.equal(passLead([sign, tooBig('House style')], false), `${far}: the house stayed.`)
})

test('a clue’s name keeps its capitals within a sentence, save the first', () => {
  const lead = (type) => missLead([left(type)], 'town', 'strong')
  assert.match(lead('Note aimed at AI checkers'), /^The note aimed at AI checkers still shows\. /)
  assert.match(lead('QR code'), /^The QR code still shows\. /)
})

test('there is a copy to take after every answer, also when the photo still shows', async () => {
  for (const step of ['result', 'unscored', 'miss']) {
    const copy = copyOf(step, new Blob(['copy']), [sign], 'normal')
    assert.deepEqual([copy.type, await copy.text()], ['image/jpeg', 'copy'], step)
  }
  assert.equal(copyOf('unknown', new Blob(['copy']), [sign], 'normal'), null) // no answer
})

test('each level’s copy is a file of its own, so that a message leads to the right one', () => {
  const name = (clues, level) => copyOf('miss', new Blob(), clues, level).name
  assert.deepEqual(['normal', 'strong', 'max'].map((level) => name([sign], level)), ['fixed-photo.jpg', 'fixed-photo-strong.jpg', 'fixed-photo-max.jpg'])
  assert.equal(name([hills], 'normal'), 'photo-copy.jpg') // nothing was changed
})

test('an account keeps the copy, and whether it still gave the place away', () => {
  const copy = new File(['copy'], 'fixed-photo.jpg')
  const sample = { ...uploadSample('blob:original', [4, 5]), after: 'town' }
  for (const [step, still] of [['result', false], ['unscored', false], ['miss', true]])
    assert.deepEqual(toSave(step, sample, copy), { kind: 'photo', aspect: sample.aspect, after: 'town', still, file: copy })
})
