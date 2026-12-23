import test from 'node:test'
import assert from 'node:assert/strict'

const { resultSample, uploadSample } = await import('../src/lib/api.ts')
const { listed } = await import('../src/lib/listed.ts')
const { missLead } = await import('../src/lib/outcome.ts')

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

test('two clues of one kind that still show are named once, with a verb to match', () => {
  const lead = (not_fixed, next) => {
    const answer = { photo: 'data:image/jpeg;base64,/9j/2Q==', fixes: [], not_fixed, before: { band: 'block' }, after }
    const { sample, outcome } = resultSample(uploadSample('blob:test', [150, 120]), answer, false)
    assert.equal(outcome, 'miss')
    return missLead(listed(sample.clues), sample.after, next)
  }
  const shops = [still('business_name', [0.1, 0.1, 0.2, 0.2]), still('business_name', [0.6, 0.6, 0.8, 0.7])]
  assert.equal(lead(shops, 'strong'), 'The business name still shows. Strong changes more of the photo.')
  assert.equal(lead(shops), 'The business name still gives your town away, and painting it out would show.')
  // two kinds are two names
  assert.equal(
    lead([...shops, still('yard_sign', [0.3, 0.8, 0.4, 0.9])]),
    'The business name and the yard sign still give your town away, and painting them out would show.',
  )
  // and so are some that are one kind
  const plants = [still('vegetation', [0, 0.4, 1, 0.7])]
  assert.equal(lead(plants, 'strong'), 'The trees or plants still show. Strong changes more of the photo.')
  assert.equal(lead(plants), 'The trees or plants still give your town away, and painting them out would show.')
  assert.match(lead([still('yard_decor', [0.3, 0.8, 0.4, 0.9])]), /^The yard decorations still give /)
})
