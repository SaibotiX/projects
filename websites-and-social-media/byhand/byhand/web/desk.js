// The desk in the browser. The server sends the whole state after every change; the lists are drawn anew
// from it, while the sheet somebody types on and the visitor's window are never touched.

const room = document.querySelector('#room')
const trouble = document.querySelector('#trouble')
const page = location.pathname
document.querySelectorAll('nav a').forEach(a => a.dataset.page === page && a.setAttribute('aria-current', 'page'))

const make = (tag, given = {}, ...inside) => {
  const node = document.createElement(tag)
  for (const [name, value] of Object.entries(given)) {
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value)
    else if (name in node && typeof value !== 'string') node[name] = value
    else if (value !== null && value !== undefined && value !== false) node.setAttribute(name, value)
  }
  node.append(...inside.flat(9).filter(x => x !== null && x !== undefined && x !== false))
  return node
}
const press = (key, name, act, more = {}) => make('button', { type: 'button', 'data-k': key, onclick: act, ...more }, name)
const small = (...inside) => make('p', { class: 'small' }, ...inside)

/** Draws a list anew and keeps the keyboard focus and opened folds where they were. */
function draw(place, ...inside) {
  const held = place.contains(document.activeElement) ? document.activeElement.dataset.k : null
  const folds = new Map([...place.querySelectorAll('details')].map(d => [d.dataset.k, d.open]))
  const notes = [...place.querySelectorAll('.note')].map(n => n.previousSibling.dataset.k)
  place.replaceChildren(...inside.flat(9).filter(Boolean))
  place.querySelectorAll('details').forEach(d => { if (folds.has(d.dataset.k)) d.open = folds.get(d.dataset.k) })
  const find = key => place.querySelector(`[data-k="${CSS.escape(key)}"]`)
  notes.forEach(key => find(key)?.click())
  if (held) find(held)?.focus()
}

function complain(text) { trouble.textContent = text || ''; trouble.hidden = !text }

let me = null // the desk this window sits at: {id, key, kind, name, visitor}
async function ask(path, wish) {
  const headers = { 'Content-Type': 'application/json' }
  if (me) headers.Authorization = `Bearer ${me.id}.${me.key}`
  let answer
  try {
    answer = await fetch(path, wish === undefined ? {} : { method: 'POST', headers, body: JSON.stringify(wish) })
  } catch {
    throw new Error('The desk does not answer. Is the program still running?')
  }
  const said = await answer.json()
  if (!answer.ok) throw Object.assign(new Error(said.error), { status: answer.status })
  return said
}
/** Does something at the desk and shows what went wrong, if anything. */
async function act(action, wish = {}) {
  try { const said = await ask('/api/do/' + action, wish); complain(); return said } catch (error) { complain(error.message); return null }
}

let state = null, book = null, clockGap = 0
const saved = {
  get: name => { try { return JSON.parse(localStorage.getItem('byhand-' + name)) } catch { return null } },
  set: (name, value) => { try { localStorage.setItem('byhand-' + name, JSON.stringify(value)) } catch { complain('This browser keeps nothing, so write your key down.') } },
}

/** Follows the desk for ever; returns only when the desk no longer knows the key. */
async function watch(redraw) {
  for (;;) {
    try {
      const answer = await fetch('/api/watch', { headers: { Authorization: `Bearer ${me.id}.${me.key}` } })
      if (answer.status === 401) return
      const reader = answer.body.pipeThrough(new TextDecoderStream()).getReader()
      let rest = ''
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        const lines = (rest + value).split('\n')
        rest = lines.pop()
        const last = lines.filter(Boolean).pop()
        if (!last) continue
        state = JSON.parse(last)
        clockGap = Date.now() / 1000 - state.now
        if (trouble.dataset.lost) { delete trouble.dataset.lost; complain() }
        try { redraw() } catch (error) { console.error(error) } // a fault in drawing is not a lost line
      }
    } catch (error) { if (!(error instanceof TypeError)) console.error(error) } // a TypeError is a lost connection
    complain('The desk does not answer. Is the program still running? Trying again…')
    trouble.dataset.lost = '1'
    await new Promise(r => setTimeout(r, 1500))
  }
}

// Words for times and people

const since = at => Math.max(0, Math.round(Date.now() / 1000 - clockGap - at))
const span = s => s === 1 ? '1 second' : s < 90 ? `${s} seconds` : s < 5400 ? `${Math.round(s / 60)} minutes` : s < 172800 ? `${Math.round(s / 3600)} hours` : `${Math.round(s / 86400)} days`
const ticking = at => make('span', { 'data-since': at }, span(since(at)))
setInterval(() => document.querySelectorAll('[data-since]').forEach(n => { n.textContent = span(since(Number(n.dataset.since))) }), 1000)
const day = at => new Date(at * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const nameOf = letter => letter.who === 'browser' ? (me.kind === 'practice' ? 'Your browser' : 'A visitor')
  : letter.who === 'cottage' ? 'A cottage guest (computer)' : `${book.guests[letter.who].name} (computer)`
const lower = name => name.replace(/^\w/, c => c.toLowerCase())

// Notes in the margin

const CLASSES = { 1: 'wait, more follows', 2: 'it went well', 3: 'go elsewhere', 4: 'the visitor made a mistake', 5: 'the server made a mistake' }
function noteFor(line, first, reply) {
  const margin = book.margin
  if (line === '') return margin.empty
  if (first) {
    const status = line.match(/^HTTP\/\S+ (\d{3})/)
    if (status) return margin.status[status[1]] || [`A number that begins with ${status[1][0]} means: ${CLASSES[status[1][0]] || 'nothing that is defined'}.`, ['RFC 9110, 15', 'https://www.rfc-editor.org/rfc/rfc9110#section-15']]
    if (reply) return ['A first line without a proper status.', null]
    const [method, target, version] = line.split(' ')
    const known = margin.methods[method] || ['A kind of request this margin does not know.', null]
    return [`${known[0]} The address is ${target}${version ? `, and it speaks ${version}` : ', and there is no version: a letter as in 1991'}.`, known[1]]
  }
  const name = line.slice(0, Math.max(0, line.indexOf(':'))).toLowerCase()
  const known = margin.fields[name]
  if (!known) return [margin.unknown, null]
  const basic = name === 'authorization' && line.match(/basic\s+(\S+)/i)
  if (basic) { try { return [`${known[0]} It says: ${atob(basic[1])}`, known[1]] } catch { return known } }
  return known
}

/** Lines every browser sends every time. They are folded away so that what is new stands out. */
const USUAL = /^(user-agent|accept|accept-encoding|connection|upgrade-insecure-requests|priority|pragma|cache-control|dnt|sec-[\w-]+):/i
const unfolded = new Set()

/** A letter or reply whose lines explain themselves when clicked. */
function typed(text, reply, key) {
  const lines = text.split('\n'), end = lines.indexOf('')
  const head = !reply || text.startsWith('HTTP/') ? lines.slice(0, end < 0 ? lines.length : end + 1) : []
  const body = lines.slice(head.length).join('\n')
  const place = make('div', { class: 'type bars' + (reply ? ' mine' : '') })
  head.forEach((line, i) => place.append(press(key + i, line || String.fromCharCode(160), event => {
    const button = event.currentTarget
    const wasOpen = button.nextSibling?.className === 'note'
    place.querySelectorAll('.note').forEach(n => n.remove())
    if (wasOpen) return
    const [say, source] = noteFor(line, i === 0, reply)
    button.after(make('div', { class: 'note', role: 'note' }, say, ' ', source && make('a', { href: source[1], target: '_blank', rel: 'noopener noreferrer' }, source[0])))
  }, { title: 'What does this line say?' })))
  if (body) place.append(make('div', {}, body))
  const usual = reply ? [] : [...place.children].filter(n => USUAL.test(n.textContent))
  if (usual.length > 4 && !unfolded.has(key + text)) {
    usual.forEach(n => { n.hidden = true })
    usual[0].before(press(key + 'fold', `… and ${usual.length} lines that a browser always sends`, event => {
      unfolded.add(key + text)
      event.currentTarget.remove()
      usual.forEach(n => { n.hidden = false })
    }, { class: 'fold' }))
  }
  return place
}

// The sheet

const sheet = { letter: null, target: null, question: '', edit: false, mode: 'hand', after: null }
/** The person has just called somebody, so the next letter to arrive goes on the sheet. */
const expect = () => { sheet.after = Math.max(0, ...(state?.letters || []).map(l => l.id)) }
const ui = {}

function buildSheet() {
  ui.theirs = make('div')
  ui.text = make('textarea', { spellcheck: 'false', autocapitalize: 'off', autocomplete: 'off', 'aria-label': 'Your reply, exactly as it is sent', oninput: weigh })
  ui.title = make('input', { type: 'text', 'aria-label': 'Heading', placeholder: 'Heading', oninput: weigh })
  ui.words = make('textarea', { 'aria-label': 'Your answer in plain words', placeholder: 'Write as you would on a card. An empty line begins a new paragraph.', oninput: weigh })
  ui.count = make('input', { type: 'checkbox', onchange: weigh })
  ui.keep = make('input', { type: 'checkbox' })
  ui.hint = make('p', { class: 'small', 'aria-live': 'polite' })
  ui.send = press('send', 'Send', () => send(false), { class: 'main' })
  ui.more = press('more', 'Send and stay on the line', () => send(true))
  ui.hang = press('hang', 'Hang up', () => act('hangup', { id: sheet.letter }))
  ui.modes = make('span', { class: 'modes', role: 'group', 'aria-label': 'How to write' },
    [['hand', 'By hand'], ['plain', 'In plain words']].map(([mode, name]) => press('m' + mode, name, () => setMode(mode), { 'data-mode': mode })))
  ui.plainBox = make('div', { class: 'controls' }, ui.title)
  ui.countBox = make('label', { class: 'check' }, ui.count, 'Count for me (adds Content-Length if it is missing)')
  ui.keepBox = make('label', { class: 'check' }, ui.keep, 'Keep this answer for the next one who asks for this address')
  return make('div', { class: 'paper' }, ui.theirs, make('div', { class: 'row between replyhead' }, make('h2', {}, 'Your reply'), ui.modes),
    ui.plainBox, ui.text, ui.words,
    make('div', { class: 'controls' }, ui.hint, ui.countBox, ui.keepBox, make('div', { class: 'row' }, ui.send, ui.more, ui.hang)))
}

function setMode(mode) {
  sheet.mode = mode
  ui.modes.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === mode))
  const hand = mode === 'hand'
  ui.text.hidden = ui.countBox.hidden = !hand
  ui.words.hidden = ui.plainBox.hidden = hand
  weigh()
  drawSheet()
}

function put(text) { ui.text.value = text; setMode('hand') }

/** Says what a browser would stumble over. It never forbids: a wrong reply is worth sending too. */
function weigh() {
  const tell = (text, odd) => { ui.hint.textContent = text; ui.hint.classList.toggle('hint', Boolean(odd)) }
  if (sheet.mode === 'plain') return tell('The desk writes the status line, the notes and the page around your words. You see all of it on the tape once it is sent.')
  const text = ui.text.value
  if (OPEN.includes(current()?.status)) return tell('The line is open. Whatever you send now is added to what you sent before.')
  if (!text) return tell('The sheet is empty.', true)
  if (!text.startsWith('HTTP/')) return tell('There is no first line such as HTTP/1.1 200 OK. Only a very old browser accepts that.', true)
  if (!/^HTTP\/\d(\.\d)? \d{3}/.test(text)) return tell('After HTTP/1.1 comes a number with three digits, such as 200.', true)
  if (!text.includes('\n\n')) return tell('There is no empty line yet, so the other side takes everything for notes.', true)
  const at = text.indexOf('\n\n'), notes = text.slice(0, at).split('\n').slice(1)
  const bytes = new TextEncoder().encode(text.slice(at + 2)).length
  const odd = notes.find(line => !line.includes(':')), promised = text.slice(0, at).match(/^content-length:\s*(\d+)/im)
  if (odd !== undefined) return tell(`"${odd.slice(0, 40)}" has no colon. Every note is a name, a colon and a value.`, true)
  if (promised && Number(promised[1]) !== bytes) return tell(`You promise ${promised[1]} bytes, and ${bytes} are on the sheet.`, true)
  tell(`Status line, ${notes.length} ${notes.length === 1 ? 'note' : 'notes'}, empty line, ${bytes} bytes of content.`)
}

const OPEN = ['open', 'short']
const live = () => (state?.letters || []).filter(l => !l.ended && ['waiting', 'open', 'short', 'arriving'].includes(l.status))
const current = () => live().find(l => l.id === sheet.letter)

function leadOf(letter) {
  const who = nameOf(letter)
  if (letter.status === 'arriving') return [who, ' has been writing for ', ticking(letter.at), ' and has not finished.']
  if (letter.status === 'short') return [`You promised more than you sent, so ${lower(who)} waits for the rest.`]
  if (letter.status === 'open') return [`The line to ${lower(who)} is open.`]
  return [who, ' has been waiting for ', ticking(letter.at), `, on line ${letter.line}.`, me.kind === 'practice' && ' Click a line to learn what it says.']
}

function drawSheet() {
  if (!state) return
  const waiting = live()
  const called = sheet.after !== null && waiting.find(l => l.id > sheet.after)
  if (called) Object.assign(sheet, { letter: called.id, target: null, after: null })
  if (called) weigh()
  if (!current()) {
    sheet.letter = waiting.length && !sheet.target ? waiting[0].id : null
    weigh()
  }
  const letter = current(), house = me.kind === 'house'
  const queue = waiting.length > 1 && make('div', { class: 'queue', role: 'group', 'aria-label': 'Letters waiting' }, waiting.map(l =>
    press('q' + l.id, house ? l.question : `${l.method} ${l.target}`, () => { sheet.letter = l.id; sheet.target = null; weigh(); drawSheet() }, { 'aria-pressed': String(l.id === sheet.letter) })))
  if (letter) {
    const raw = typed(letter.letter, false, 'l')
    draw(ui.theirs, queue, make('h2', { class: house && 'question' }, house ? letter.question : 'A letter has come'), make('p', { class: 'talk' }, leadOf(letter)),
      house ? make('details', { 'data-k': 'raw' }, make('summary', { class: 'talk' }, 'Show the letter as it came'), raw) : raw,
      letter.reply && [make('p', { class: 'talk' }, 'Sent so far:'), typed(letter.reply, true, 's')])
  } else if (sheet.target) {
    draw(ui.theirs, queue, make('h2', { class: 'question' }, sheet.question), make('p', { class: 'talk' },
      sheet.edit ? 'You are changing the answer that is kept at this address. ' : 'Nobody is waiting on the line now. Your answer will be there when somebody comes. ',
      press('away', 'Put it away', () => { sheet.target = null; drawSheet() }, { class: 'plain' })))
  } else {
    draw(ui.theirs, make('h2', {}, 'Nobody is waiting'), make('p', { class: 'talk' }, house
      ? 'You can write a page before anybody asks: type its address below your pages.' : 'Send your browser to an address with Go, ring for a guest, or open the book.'))
  }
  ui.send.disabled = !letter && !sheet.target || letter?.status === 'arriving'
  ui.send.textContent = !letter ? (sheet.target ? 'Keep' : 'Send') : OPEN.includes(letter.status) ? 'Send and finish' : 'Send'
  ui.more.hidden = !letter || letter.status === 'arriving' || sheet.mode === 'plain'
  ui.hang.hidden = !letter
  ui.keepBox.hidden = !letter || letter.method !== 'GET'
}

async function send(more) {
  const plain = sheet.mode === 'plain' ? { title: ui.title.value, text: ui.words.value } : null
  let text = ui.text.value
  if (plain) {
    if (!plain.title.trim() && !plain.text.trim()) return complain('The sheet is empty. Write an answer first.')
    text = (await act('plain', plain))?.text
    if (!text) return
  }
  const letter = current(), begun = OPEN.includes(letter?.status)
  const said = await act('answer', { id: sheet.letter, target: sheet.target, text, more, plain,
    count: Boolean(plain) || ui.count.checked && !more && !begun, keep: letter ? ui.keep.checked : true })
  if (!said || more) return
  if (me.kind === 'practice' && letter?.who === 'browser') show('visitor') // matters only where one part is seen at a time
  Object.assign(sheet, { letter: null, target: null })
  if (me.kind === 'house') ui.title.value = ui.words.value = ''
  drawSheet()
}

// The tape and the kept answers

const ENDS = { waiting: 'waiting', sending: 'on its way', open: 'line open', short: 'waits for the rest', arriving: 'still writing', done: 'answered by hand', gone: 'the visitor left', silent: 'nobody answered in time', kept: 'served from a kept answer' }
function drawTape() {
  const past = [...new Map(state.letters.map(l => [l.id, l])).values()].sort((a, b) => b.id - a.id)
  if (!past.length) return draw(ui.tape, small('Every letter and every reply is printed here.'))
  draw(ui.tape, make('ul', { class: 'tape' }, past.map(l => make('li', {}, make('details', { 'data-k': 't' + l.id },
    make('summary', {}, `${l.method} ${l.target} `, l.reply && make('span', { class: 'mine-ink' }, `→ ${l.reply.match(/^HTTP\/\S+ (\d{3})/)?.[1] || 'text'} `),
      make('span', { class: 'small' }, `${nameOf(l)}, line ${l.line}, ${ENDS[l.status]}${l.ended && l.status === 'done' ? ` after ${span(Math.round(l.ended - l.at))}` : ''}`)),
    typed(l.letter, false, `tl${l.id}-`), l.reply && typed(l.reply, true, `tr${l.id}-`),
    l.reply && make('div', { class: 'row' }, press('tp' + l.id, 'Put it on the sheet again', () => { put(l.reply); show('desk') }),
      me.kind === 'practice' && l.method === 'GET' && l.ended && l.status !== 'kept' && press('tk' + l.id, 'Keep this answer', () => act('keep', { id: l.id }))))))))
}

function drawPages(empty) {
  draw(ui.pages, state.pages.length ? make('ul', { class: 'list' }, state.pages.map(p => make('li', {},
    press('p' + p.target, me.kind === 'house' ? p.question : p.target, () => edit(p), { class: 'plain' + (me.kind === 'house' ? ' question' : '') }),
    make('div', { class: 'small' }, p.times ? `served ${p.times} ${p.times === 1 ? 'time' : 'times'}` : 'not asked for since', ' · ',
      press('x' + p.target, 'take away', () => confirm(`Take away the answer at ${p.target}?`) && act('unkeep', { target: p.target }), { class: 'plain' }))))) : small(empty))
}
function edit(p) {
  Object.assign(sheet, { letter: null, target: p.target, question: p.question, edit: true })
  if (p.plain) { ui.title.value = p.plain.title; ui.words.value = p.plain.text; setMode('plain') } else put(p.reply)
  show('desk')
}
async function takeHome() {
  const said = await act('takehome')
  if (!said) return
  const link = make('a', { href: URL.createObjectURL(new Blob([said.file], { type: 'text/x-python' })), download: 'server.py' })
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10000)
}
const homePanel = () => make('div', { class: 'panel' }, make('h2', {}, 'Take it home'),
  small('All kept answers in one small file, server.py. It runs on any computer with Python 3, without this site.'), press('home', 'Save server.py', takeHome))

function show(name) {
  room.querySelectorAll(':scope > section').forEach(s => s.classList.toggle('shown', s.dataset.tab === name))
  document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-pressed', b.dataset.tab === name))
}
function tabs(names) {
  document.querySelector('.tabs')?.remove()
  document.body.append(make('div', { class: 'tabs', role: 'group', 'aria-label': 'Parts of the desk' },
    names.map(([tab, name]) => press('tab' + tab, name, () => { show(tab); scrollTo(0, 0) }, { 'data-tab': tab }))))
  show(names[0][0])
}

// The practice desk

const practice = { deed: null, begun: false }

function go(path) {
  if (!path.startsWith('/')) path = '/' + path
  expect()
  ui.path.value = path
  ui.frame.src = me.visitor + path
}

async function openPractice() {
  const known = saved.get('practice')
  if (known) { try { me = { key: known.key, ...await ask('/api/enter', { key: known.key }) } } catch (error) { if (error.status !== 404) throw error } }
  if (!me) { me = await ask('/api/practice', {}); saved.set('practice', me) }
  room.className = 'desk'
  ui.path = make('input', { type: 'text', value: '/', 'aria-label': 'Address for the visitor', spellcheck: 'false', autocapitalize: 'off' })
  ui.frame = make('iframe', { title: "The visitor's window", sandbox: 'allow-scripts allow-forms allow-same-origin allow-popups allow-downloads allow-modals' })
  for (const part of ['book', 'tape', 'guest', 'pages']) ui[part] = make('div', { class: part === 'book' ? 'book' : null })
  ui.intro = make('div', { class: 'panel lead' })
  ui.deed = make('div', { class: 'panel deed', hidden: true })
  ui.guests = make('ul', { class: 'guests' })
  room.replaceChildren(
    make('section', { 'data-tab': 'book' }, make('div', { class: 'panel' }, ui.book), make('div', { class: 'panel' }, make('h2', {}, 'Kept answers'), ui.pages), homePanel()),
    make('section', { 'data-tab': 'desk' }, ui.intro, ui.deed, buildSheet(),
      make('div', { class: 'panel' }, make('div', { class: 'row between' }, make('h2', {}, 'The tape'),
        press('fresh', 'Clear everything', () => confirm('Hang up on everybody and clear the tape and the kept answers? Your ticks in the book stay.') && act('fresh'), { class: 'plain small' })), ui.tape)),
    make('section', { 'data-tab': 'visitor' },
      make('div', { class: 'glass' }, make('form', { class: 'bar', onsubmit: event => { event.preventDefault(); go(ui.path.value) } }, ui.path, make('button', {}, 'Go')), ui.frame,
        make('p', { class: 'small foot' }, "The visitor's window is a real browser: yours. ", press('own', 'Open it on its own', () => { expect(); open(me.visitor + ui.path.value, 'visitor', 'width=520,height=640') }, { class: 'plain' }))),
      make('div', { class: 'gap' }), make('div', { class: 'panel' }, make('h2', {}, 'Ring for a guest'), small('Played by this computer. Most are the real program curl with an errand.'), ui.guests)))
  tabs([['desk', 'Desk'], ['visitor', 'Visitor'], ['book', 'Book']])
  put(book.deeds[0].sheets[0][1])
  await watch(drawPractice)
  localStorage.removeItem('byhand-practice')
  location.reload()
}

function drawPractice() {
  if (!practice.begun) { practice.begun = true; if (!live().length) go('/') }
  const done = new Set(state.ticks), guest = state.guest
  ui.intro.hidden = done.has('hello') || Boolean(practice.deed)
  draw(ui.intro, make('h1', {}, 'You are the web server.'),
    make('p', {}, 'A real browser has asked for a page and is waiting. No program will answer it. Send the reply below, or change it first, and look at the visitor\'s window.'))
  draw(ui.book, make('h2', {}, 'The book ', make('span', { class: 'count' }, `${done.size} of ${book.deeds.length} done`)), small('Things you can make a browser or another program do.'),
    book.rooms.map(([id, name, about]) => {
      const deeds = book.deeds.filter(d => d.room === id)
      return make('details', { 'data-k': 'r' + id, open: id === 'first' },
        make('summary', {}, name, make('span', { class: 'count' }, `${deeds.filter(d => done.has(d.id)).length}/${deeds.length}`)), small(about),
        make('ul', {}, deeds.map(d => make('li', {}, press('d' + d.id, [make('span', { class: 'tick' }, done.has(d.id) ? '✓' : '·'), make('span', {}, d.name)],
          () => choose(practice.deed === d.id ? null : d.id), { 'aria-pressed': String(practice.deed === d.id) })))))
    }))
  drawDeed(done)
  drawSheet()
  drawTape()
  document.querySelector('.tabs [data-tab=desk]').replaceChildren('Desk', live().length ? make('span', { class: 'dot' }, ' ●') : '')
  drawPages('None yet. A kept answer is sent at once to everybody who asks for its address.')
  draw(ui.guests, Object.entries(book.guests).map(([id, g]) => make('li', {}, make('span', {}, make('strong', {}, g.name), ' ', make('span', { class: 'small' }, g.wish)),
    press('g' + id, 'Ring', () => { choose(book.deeds.find(d => d.guest === id).id); ring(id) }, { disabled: Boolean(guest?.busy), 'aria-label': `Ring for ${lower(g.name)}` }))))
}

function choose(id) {
  practice.deed = id
  drawPractice()
  if (id) { show('desk'); ui.deed.scrollIntoView({ block: 'start' }) }
}
async function ring(guest) { expect(); if (await act('invite', { guest })) show('desk') }

const saysBox = guest => make('div', { class: 'says', 'aria-live': 'polite' }, make('strong', {}, guest.name), make('span', { class: 'small' }, ` (computer: ${guest.program})`), guest.says.map(s => make('p', {}, s)),
  guest.busy ? small('At your door now. ', press('dismiss', 'Send it away', () => act('dismiss'), { class: 'plain' }))
    : make('p', { class: guest.good ? 'good' : 'bad' }, guest.good ? 'It went away content.' : 'It went away without what it came for.'))

function drawDeed(done) {
  const deed = book.deeds.find(d => d.id === practice.deed)
  ui.deed.hidden = !deed
  if (!deed) return
  const guest = deed.guest && state.guest?.id === deed.guest && state.guest
  draw(ui.deed, done.has(deed.id) && make('span', { class: 'stamp' }, 'Done'), make('h2', {}, deed.name), make('p', {}, deed.why),
    make('dl', {}, make('dt', {}, 'Do this'), make('dd', {}, deed.do), make('dt', {}, 'Then look'), make('dd', {}, deed.look)),
    make('div', { class: 'row' }, deed.go && press('dgo', `Send the browser to ${deed.go}`, () => go(deed.go)),
      deed.guest && press('dring', `Ring for ${lower(book.guests[deed.guest].name)}`, () => ring(deed.guest), { disabled: Boolean(state.guest?.busy) }),
      deed.sheets.map(([name, text], i) => press('ds' + i, `On the sheet: ${lower(name)}`, () => put(text)))),
    guest && saysBox(guest),
    deed.eyes && !done.has(deed.id) && make('p', {}, press('saw', 'I saw it happen', () => act('saw', { deed: deed.id }), { disabled: !state.ready.includes(deed.id) }), ' ',
      make('span', { class: 'small' }, state.ready.includes(deed.id) ? 'Only you can see what the browser made of it.' : 'Ready once such a reply has gone to your browser.')),
    small('Sources: ', deed.sources.flatMap(([name, link], i) => [i ? ', ' : '', make('a', { href: link, target: '_blank', rel: 'noopener noreferrer' }, name)])))
}

// A house

function remember(house) {
  saved.set('houses', [{ id: house.id, key: house.key, name: house.name }, ...(saved.get('houses') || []).filter(h => h.id !== house.id)])
  saved.set('house', house.id)
}

function houseFront(message) {
  document.querySelector('.tabs')?.remove()
  room.className = 'front'
  const name = make('input', { type: 'text', id: 'name', placeholder: 'cottage', autocapitalize: 'off', spellcheck: 'false', maxlength: '30' })
  const key = make('input', { type: 'text', id: 'key', placeholder: 'abcde-fghjk-…', autocapitalize: 'off', spellcheck: 'false' })
  const enter = async (path, wish, isNew) => {
    try {
      const house = { key: wish.key, ...await ask(path, wish) }
      if (house.kind !== 'house') return complain('That key belongs to a practice desk.')
      complain()
      remember(house)
      openHouse(house, isNew)
    } catch (error) { complain(error.message) }
  }
  room.replaceChildren(
    make('div', {}, make('h1', {}, 'A website that starts with no pages'),
      make('p', {}, 'Whatever address somebody types is a question. It lands on your desk while their browser is still waiting. You answer in a few words, the page appears in front of them, and it stays there for the next one who asks.'),
      make('p', {}, 'After a season you have a site in which every page was wanted by somebody.'),
      make('div', { class: 'panel sample' }, make('h2', {}, 'An example'), make('p', {}, 'On the kitchen table of a holiday cottage stands a card: "Ask the house."'),
        make('p', { class: 'address' }, `cottage${book.ending}/how-do-I-light-the-stove`),
        small('The owner answers once, from wherever they are. The second guest with cold feet reads it at once.')),
      make('p', {}, 'Also for a shop, a club, a wedding, a workshop, or a grandmother who knows things.')),
    make('div', {}, message && make('p', { class: 'panel' }, message),
      make('div', { class: 'panel' }, make('h2', {}, 'Open a house'),
        make('p', {}, `A day costs ${book.price} XMR, an example price. Send any amount: it buys the days it is worth. If you leave early, the rest goes back to you.`),
        small('XMR is Monero, money on the internet that needs no bank and no name. There is no account and no e-mail address. On this copy the coins are worthless, and a button pays for you.'),
        make('form', { onsubmit: event => { event.preventDefault(); enter('/api/house', { name: name.value }, true) } }, make('label', { for: 'name' }, 'Name of the house'), make('div', { class: 'row tight' }, name, make('button', { class: 'main' }, 'Open')), small('Its address becomes name' + book.ending))),
      make('div', { class: 'panel' }, make('h2', {}, 'Enter a house you have'),
        make('div', { class: 'row' }, (saved.get('houses') || []).map(h => press('h' + h.id, h.name, () => enter('/api/enter', { key: h.key })))),
        make('form', { onsubmit: event => { event.preventDefault(); enter('/api/enter', { key: key.value.trim() }) } }, make('label', { for: 'key' }, 'Your key'), make('div', { class: 'row tight' }, key, make('button', {}, 'Enter')))),
      make('p', { class: 'small onenamel' }, 'Not sure what a web server is? The ', make('a', { href: '/' }, 'practice desk'), ' is free and shows you.')))
}

async function openHouse(house, isNew) {
  me = house
  room.className = 'desk'
  for (const part of ['questions', 'pages', 'sign', 'till', 'guest', 'tape']) ui[part] = make('div')
  const wish = make('input', { type: 'text', 'aria-label': 'Address of a new page', placeholder: '/opening-hours' })
  const back = make('input', { type: 'text', 'aria-label': 'Monero address for the rest', placeholder: 'Your Monero address' })
  const write = event => {
    event.preventDefault()
    const target = '/' + wish.value.trim().replace(/^\/+/, '').replace(/[\s?#]+/g, '-')
    const kept = state.pages.find(p => p.target.toLowerCase() === encodeURI(target).toLowerCase())
    edit(kept || { target: encodeURI(target), question: target, plain: { title: '', text: '' } })
    sheet.edit = Boolean(kept)
    wish.value = ''
    drawSheet()
  }
  const keyBox = make('div', { class: 'panel' }, make('h2', {}, 'Your key'), small('It is the only way in, and nobody can look it up for you. Write it down.'),
    isNew ? make('p', { class: 'address' }, me.key) : make('details', {}, make('summary', {}, 'Show it'), make('p', { class: 'address' }, me.key)))
  const leaveBox = make('details', { class: 'panel' }, make('summary', {}, 'Close the house and get the rest back'),
    small('Visitors then see that it is closed. Your pages stay with this key, and paying again opens it.'), back,
    make('div', { class: 'row replyhead' }, press('leave', 'Close and pay back', () => confirm('Close the house now?') && act('leave', { address: back.value })),
      press('leavetoy', 'Pay back to the practice purse', () => confirm('Close the house now and pay back to the practice purse?') && act('leave', { toy: true }))))
  room.replaceChildren(
    make('section', { 'data-tab': 'questions' }, make('div', { class: 'panel' }, ui.questions),
      make('div', { class: 'panel' }, make('h2', {}, 'Your pages'), ui.pages, make('form', { class: 'replyhead', onsubmit: write }, make('div', { class: 'row tight' }, wish, make('button', {}, 'Write')))), homePanel()),
    make('section', { 'data-tab': 'desk' }, make('div', { class: 'panel' }, ui.sign), buildSheet(),
      make('div', { class: 'panel' }, make('h2', {}, 'The tape'), small('Kept only while this program runs, and never written down.'), ui.tape)),
    make('section', { 'data-tab': 'house' }, isNew && keyBox, make('div', { class: 'panel' }, ui.till), make('div', { class: 'panel' }, make('h2', {}, 'Try it as a guest'), ui.guest), !isNew && keyBox, leaveBox,
      make('p', { class: 'small onenamel' }, press('other', 'Go to another house', () => { saved.set('house', null); location.reload() }, { class: 'plain' }))))
  tabs([['desk', 'Desk'], ['questions', 'Questions'], ['house', 'House']])
  if (isNew) show('house')
  ui.keep.checked = true
  setMode('plain')
  await watch(drawHouse)
  saved.set('house', null)
  location.reload()
}

let picture = null
function drawHouse() {
  const till = state.till, guest = state.guest, waiting = live()
  draw(ui.sign, make('div', { class: 'big' }, state.open ? 'Your house is open' : till?.back.length ? 'Your house is closed' : 'Your house is not open yet'),
    make('a', { class: 'address', href: me.visitor, target: '_blank', 'data-k': 'visit' }, me.visitor.replace('http://', '')),
    small(state.open ? 'Open this in another window and ask it something.' : 'Pay for some days, under "Days", and visitors can come in. You can write pages already.'))
  draw(ui.questions, make('h2', {}, 'Questions ', make('span', { class: 'count' }, String(state.questions.length))), state.questions.length ? make('ul', { class: 'list' }, state.questions.map(q => {
    const line = waiting.find(l => l.question.toLowerCase() === q.question.toLowerCase())
    const answer = () => { Object.assign(sheet, { letter: line?.id ?? null, target: line ? null : q.target, question: q.question, edit: false }); drawSheet(); show('desk') }
    return make('li', {}, press('a' + q.target, q.question, answer, { class: 'plain question' }),
      make('div', { class: 'small' }, line ? make('span', { class: 'bad' }, 'waiting now') : `asked ${day(q.last)}`, q.times > 1 ? `, ${q.times} times` : '', ' · ',
        press('dq' + q.target, 'throw away', () => act('drop', { target: q.target }), { class: 'plain' })))
  })) : small('No open questions.'))
  document.querySelector('.tabs [data-tab=questions]').replaceChildren('Questions', state.questions.length ? make('span', { class: 'dot' }, ' ●') : '')
  document.querySelector('.tabs [data-tab=desk]').replaceChildren('Desk', waiting.length ? make('span', { class: 'dot' }, ' ●') : '')
  document.title = waiting.length ? `(${waiting.length}) By Hand` : 'By Hand'
  drawPages('None yet. Your first page is the answer to "/", the front page.')
  drawSheet()
  drawTape()
  drawTill(till)
  draw(ui.guest, small('Open the address yourself, or let this computer play a cottage guest with a question.'),
    press('cottage', 'Send a computer guest', () => act('invite', { guest: 'cottage' }), { disabled: !state.open || Boolean(guest?.busy) }),
    guest && make('div', { class: 'says' }, make('strong', {}, guest.name + ' (computer)'), guest.says.map(s => make('p', {}, s)), guest.busy && small('Waiting for your answer.')))
}

function drawTill(till) {
  if (!till?.address) return draw(ui.till, make('h2', {}, 'Days'), make('p', {}, ['open', 'opening'].includes(state.money) ? 'The till is just opening. At the first start this takes up to a minute.' : state.money))
  if (!picture) { picture = 'asked'; act('code').then(said => { if (said) { picture = 'data:image/svg+xml,' + encodeURIComponent(said.svg); drawHouse() } }) }
  const pay = (days, name) => press('pay' + days, name, () => act('paytoy', { days }))
  draw(ui.till, make('h2', {}, 'Days'), state.open && make('p', {}, 'Open until ', make('strong', {}, day(till.until)), `. What is left is worth ${till.worth} XMR.`),
    till.coming && make('p', { class: 'good' }, `${till.coming} XMR is on its way and counts with the next block.`),
    make('details', { 'data-k': 'howtopay', open: !state.open }, make('summary', {}, state.open ? 'Pay for more days' : 'Pay for some days'),
      make('p', {}, `${book.price} XMR is one day. Send any amount, at any time, to this address:`),
      picture.startsWith('data:') && make('img', { class: 'qr', src: picture, alt: 'The address as a code for a telephone' }), make('p', { class: 'address' }, till.address),
      small('Or pay with worthless practice coins:'), make('div', { class: 'row' }, pay(30, '30 days'), pay(0.5, 'Too little'), pay(400, 'Far too much'))),
    till.paid.length > 0 && make('ul', { class: 'list small replyhead' }, till.paid.map(p => make('li', {}, `${p.amount} XMR came ${day(p.at)}: ${p.days} days`))),
    till.back.map(b => small(b.state === 'sent' ? `${b.amount} XMR went back to you, less the network's fee. Transaction ${b.tx.slice(0, 12)}…` : `${b.amount} XMR is going back to you. ${b.note || ''}`)))
}

try {
  book = await ask('/api/book')
  if (page === '/house') {
    const known = (saved.get('houses') || []).find(h => h.id === saved.get('house'))
    let house = null
    if (known) { try { house = { key: known.key, ...await ask('/api/enter', { key: known.key }) } } catch (error) { if (error.status !== 404) throw error } }
    if (house) await openHouse(house, false)
    else houseFront(book.money === 'off' && 'This copy was started without money, so no house can be opened. The practice desk works.')
  } else await openPractice()
} catch (error) { complain(error.message); console.error(error) }
