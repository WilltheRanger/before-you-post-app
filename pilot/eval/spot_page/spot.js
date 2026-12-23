// The spot-the-edit test. spot_the_edit.py puts the pairs into index.html, and adds up what comes back. Which photo of
// a pair we edited isn't in here: the server knows, and says so after the last pair.

const test = JSON.parse(document.getElementById('test').textContent)
const KEY = `spot-the-edit-go-${test.id}`
const $ = (id) => document.getElementById(id)
const photos = [$('photo-a'), $('photo-b')]

// One person's go: a random number, the pairs in the order they come, and the picks so far. The device keeps it,
// so a reload goes on where it was and nobody counts twice.
let go = JSON.parse(kept() ?? 'null')
let shownAt = Infinity // nothing to pick from yet
let sending = null

function kept() {
  try {
    return localStorage.getItem(KEY)
  } catch {
    return null
  }
}

function keep() {
  try {
    localStorage.setItem(KEY, JSON.stringify(go))
  } catch {
    // Some private windows refuse. The test works without it.
  }
}

function shuffled(list) {
  const out = [...list]
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

function begin() {
  const [first, ...rest] = shuffled(test.pairs.filter((p) => !p.blurred)).slice(0, test.each)
  const blurred = shuffled(test.pairs.filter((p) => p.blurred)).slice(0, test.checks)
  go = {
    id: Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join(''),
    // A blurred photo never comes first, or people would look for blur from then on.
    pairs: [first, ...shuffled([...rest, ...blurred])].map((p) => ({ pair: p.id, photos: shuffled(p.photos) })),
    picks: [],
    unsent: 0,
  }
  keep()
  show()
}

function page(id) {
  if (!$(id).hidden) return
  for (const main of document.querySelectorAll('main')) main.hidden = main.id !== id
  $(id).focus()
  scrollTo(0, 0)
}

async function show() {
  const at = go.picks.length
  if (at === go.pairs.length) return finish()
  page('pair')
  $('where').textContent = `${at + 1} of ${go.pairs.length}`
  $('done').style.width = `${(100 * at) / go.pairs.length}%`
  $('two').className = 'waiting'
  try {
    // Both at once: the one that came first would stand out.
    go.pairs[at].photos.forEach((file, i) => (photos[i].src = file))
    await Promise.all(photos.map((img) => img.decode()))
  } catch {
    return ask("The photos didn't load", false)
  }
  ask('Which one was edited?', true)
  arrange()
  $('two').classList.remove('waiting')
  shownAt = performance.now()
  go.pairs[at + 1]?.photos.forEach((file) => (new Image().src = file))
}

function ask(question, ready) {
  $('question').textContent = question
  $('picks').hidden = !ready
  $('again').hidden = ready
}

/** One above the other or side by side, whichever shows them larger. */
function arrange() {
  const { width, height } = $('two').getBoundingClientRect()
  const gap = 10
  const shape = photos[0].naturalWidth / photos[0].naturalHeight
  const stacked = Math.min(width, ((height - gap) / 2) * shape)
  const beside = Math.min((width - gap) / 2, height * shape)
  $('two').classList.toggle('beside', beside > stacked)
  for (const { parentElement: frame } of photos) {
    frame.style.width = `${Math.max(stacked, beside)}px`
    frame.style.height = `${Math.max(stacked, beside) / shape}px`
  }
}

function pick(i) {
  const looked = performance.now() - shownAt
  if (looked < 400) return // the second half of a double tap, not a look at this pair
  shownAt = Infinity
  const { pair, photos: files } = go.pairs[go.picks.length]
  const seconds = Math.min(3600, Math.round(looked / 1000))
  go.picks.push({ pair, photo: files[i], seconds })
  go.unsent++
  keep()
  send()
  show()
}

function post(where, picks) {
  return fetch(where, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ test: go.id, picks }),
    keepalive: true, // for somebody who closes the page right after
  })
}

/** Hand in every pick that isn't in yet. */
function send() {
  sending ??= (async () => {
    const picks = go.picks.slice(go.picks.length - go.unsent)
    try {
      if (!picks.length) return
      if ((await post(test.server, picks)).ok) go.unsent -= picks.length
      keep()
    } catch {
      // They go along with the next pick.
    } finally {
      await null // so that this ends after `sending` is set
      sending = null
    }
  })()
  return sending
}

const pause = (ms) => new Promise((done) => setTimeout(done, ms))

/** Which photos we edited, for each pick in turn, or nothing if the server can't be reached. */
async function askAnswers() {
  for (const wait of [0, 2000, 6000]) {
    await pause(wait)
    try {
      const reply = await post(`${test.server}/answers`, go.picks)
      if (reply.ok) return (await reply.json()).answers
    } catch {
      // Once more.
    }
  }
}

async function result() {
  $('retry').hidden = true
  $('score').textContent = 'Checking your picks'
  const answers = await askAnswers()
  $('retry').hidden = !!answers
  if (!answers) return ($('score').textContent = "We couldn't load your result")
  const right = answers.filter((a, i) => a.edited === go.picks[i].photo).length
  $('score').textContent = `You found ${right} of ${go.picks.length}`
  $('coin').textContent = `Flipping a coin finds about ${go.picks.length / 2}`
  $('answers').replaceChildren(...answers.map((a, i) => answer(a, go.pairs[i].photos, go.picks[i].photo)))
}

async function finish() {
  page('end')
  result()
  for (const wait of [0, 0, 2000, 6000]) {
    if (!go.unsent) break
    $('saved').textContent = 'Saving your picks'
    await pause(wait)
    await send()
  }
  $('copy').hidden = !go.unsent
  $('saved').textContent = go.unsent
    ? "We couldn't save your picks. Copy them, and send them to whoever sent you this link."
    : "Your picks are saved, thank you. Everyone counts once, so there's no second go."
}

function link(href, words) {
  const a = document.createElement('a')
  a.href = href
  a.textContent = words
  return a
}

/** A pair with its answer, and what this person said (nothing, when the team looks through all of them). */
function answer({ pair, edited, blurred, changed, credit }, files, picked) {
  const letter = 'AB'[files.indexOf(edited)]
  const what = blurred ? 'Blurred, to see who was looking' : `We changed the ${new Intl.ListFormat('en').format(changed)}`
  const said = document.createElement('p')
  const verdict = document.createElement('strong')
  verdict.textContent = !picked ? `${pair} ` : picked === edited ? 'You found it. ' : `It was ${letter}. `
  said.append(verdict, blurred || changed.length ? what : '')
  const two = document.createElement('div')
  files.forEach((file, i) => {
    const figure = document.createElement('figure')
    const img = document.createElement('img')
    const label = document.createElement('figcaption')
    img.src = file
    img.alt = `Photo ${'AB'[i]}`
    label.textContent = file === edited ? `${letter}, edited` : 'AB'[i]
    figure.className = file === edited ? 'edited' : ''
    figure.append(img, label)
    two.append(figure)
  })
  const item = document.createElement('li')
  item.append(said, two)
  if (credit) {
    const by = document.createElement('p')
    by.className = 'small'
    by.append('Photo: ', link(credit.page, credit.by), ', ', link(credit.licence_url, credit.licence), '. Our copy has the same licence.')
    item.append(by)
  }
  return item
}

const photosOf = (pair) => test.pairs.find((p) => p.id === pair).photos

/** The picks as one word that survives any messenger: x or y for the photo. spot_the_edit.py reads it. */
function asText() {
  const said = go.picks.map(({ pair, photo, seconds }) => `${pair}${'xy'[photosOf(pair).indexOf(photo)]}${seconds}`)
  return ['BYP', go.id, ...said].join('-')
}

// A closer look: both photos at the spot that was tapped, following the finger or the mouse.
let from = [0, 0]
function look(e) {
  const box = e.currentTarget.getBoundingClientRect()
  $('two').style.setProperty('--x', `${(100 * (e.clientX - box.left)) / box.width}%`)
  $('two').style.setProperty('--y', `${(100 * (e.clientY - box.top)) / box.height}%`)
}
for (const { parentElement: frame } of photos) {
  frame.addEventListener('pointerdown', (e) => (from = [e.clientX, e.clientY]))
  frame.addEventListener('pointermove', (e) => $('two').classList.contains('close') && look(e))
  frame.addEventListener('click', (e) => {
    const byKey = !e.detail
    const dragged = !byKey && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 8
    if (dragged && $('two').classList.contains('close')) return
    if (byKey) for (const axis of ['--x', '--y']) $('two').style.setProperty(axis, '50%')
    else look(e)
    $('two').classList.toggle('close')
  })
}

$('begin').addEventListener('click', begin)
$('again').addEventListener('click', show)
$('retry').addEventListener('click', finish)
;[...$('picks').children].forEach((button, i) => button.addEventListener('click', () => pick(i)))
addEventListener('resize', () => $('pair').hidden || arrange())
$('app').href = test.app
$('credits').hidden = !test.credits
$('how-many').textContent = test.each + test.checks
$('copy').addEventListener('click', async () => {
  await navigator.clipboard.writeText(asText())
  $('copy').textContent = 'Copied'
})
$('share').addEventListener('click', async () => {
  const link = location.href.split('#')[0]
  if (navigator.share) return navigator.share({ title: 'Can you spot the edit?', url: link }).catch(() => {})
  await navigator.clipboard.writeText(link)
  $('share').textContent = 'Link copied'
})

if (test.answers) {
  // review.html, for the team before the link goes out: every pair, the untouched photo first.
  page('end')
  $('score').textContent = `All ${test.answers.length} pairs`
  document.querySelector('.next').hidden = true
  const untouchedFirst = (a) => [photosOf(a.pair).find((file) => file !== a.edited), a.edited]
  $('answers').append(...test.answers.map((a) => answer(a, untouchedFirst(a))))
} else if (go) show()
