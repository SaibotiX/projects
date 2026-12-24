// The page: front door, waiting room, table and the morning after. What is allowed is decided by the house.
import { keysFrom, publicOf, hex, unhex, random, utf8 } from './lib/monero.js';
import { sha256 } from './vendor/hashes/sha2.js';
import { GOODS, Player, worth } from './lib/player.js';
import { Computer, NAMES, drawCharacter } from './lib/computer.js';
import { ask, follow } from './lib/link.js';
import { engraving, faceOf } from './lib/face.js';
import { COINS_HELP, RULES, cheques, esc, goods, happening, list, many, sides } from './words.js';

const page = document.getElementById('page');
const store = {
  get(key, otherwise = null) { try { return JSON.parse(localStorage.getItem('kite:' + key)) ?? otherwise; } catch { return otherwise; } },
  set(key, value) { localStorage.setItem('kite:' + key, JSON.stringify(value)); },
};
const own = store.get('me') ?? { name: '', seed: hex(random(32)) };
store.set('me', own);
const keys = keysFrom(unhex(own.seed));
const day = () => new Date().toLocaleDateString('sv');
const icon = (name, extra = '') => `<svg class="icon ${extra}" aria-hidden="true"><use href="/img/icons.svg#${name}"/></svg>`;

// --- a limit that is easy to tighten and slow to loosen -------------------------------------------

const limit = {
  now() { const l = store.get('limit', { tables: 5 }); return l.next && l.from <= day() ? l.next : l.tables; },
  set(tables) { const now = this.now(); store.set('limit', tables <= now ? { tables } : { tables: now, next: tables, from: tomorrow() }); },
  later() { const l = store.get('limit', {}); return l.next && l.from > day() ? l.next : null; },
  played() { const p = store.get('played', {}); return p.day === day() ? p.tables : 0; },
  count() { store.set('played', { day: day(), tables: this.played() + 1 }); },
};
const tomorrow = () => new Date(Date.now() + 864e5).toLocaleDateString('sv');

// --- drawing ---------------------------------------------------------------------------------------

/** Replaces the inside of an element only when it differs, and keeps the keyboard where it was. */
function draw(element, html) {
  if (!element || element.drawn === html) return;
  const focused = element.contains(document.activeElement) ? document.activeElement.dataset : null;
  const again = focused && (focused.key ?? focused.do) && `[data-${focused.key ? 'key' : 'do'}="${CSS.escape(focused.key ?? focused.do)}"]`;
  element.innerHTML = html; element.drawn = html;
  if (again) element.querySelector(again)?.focus();
}
const button = (what, text, { kind = '', off = false, key = what } = {}) => `<button type="button" class="${kind}" data-do="${esc(what)}" data-key="${esc(key)}"${off ? ' disabled' : ''}>${text}</button>`;
const card = (good) => `<span class="card ${good}">${icon(good)}<span>${good}</span></span>`;

function cheque({ mark, from, to, state, note }) {
  const face = faceOf(mark);
  const stamp = { paid: 'paid', bounced: 'bounced', gone: 'coin gone' }[state];
  return `<div class="cheque ${state ?? ''}">${engraving(mark)}<div class="lines"><span class="pay">Pay <b>${esc(to)}</b> one coin</span>
    <span class="facename">${face.name}</span><span class="signed">${esc(from)}</span>${note ? `<span class="note">${note}</span>` : ''}</div>${stamp ? `<span class="stamp">${stamp}</span>` : ''}</div>`;
}

const rules = document.getElementById('rules');
function showHelp() {
  rules.innerHTML = `<form method="dialog"><button class="plain close">Close</button></form>${RULES}${COINS_HELP}<form method="dialog"><button>Back to the game</button></form>`;
  rules.showModal(); rules.scrollTop = 0;
}

function trouble(message) {
  let bar = document.getElementById('trouble');
  if (!message) { bar?.remove(); return; }
  if (!bar) { bar = document.createElement('p'); bar.id = 'trouble'; bar.setAttribute('role', 'alert'); document.body.append(bar); }
  bar.textContent = message;
}
let hush;
function tell(error) { trouble(error.message); clearTimeout(hush); hush = setTimeout(() => trouble(null), 7000); }

// --- sitting down ----------------------------------------------------------------------------------

async function sit(id, name, { computer = false } = {}) {
  const seat = { seed: computer ? hex(random(32)) : own.seed, token: hex(random(20)) };
  await ask(`/api/t/${id}/sit`, { ...publicOf(keysFrom(unhex(seat.seed))), name, token: seat.token, computer, salt: hex(random(16)) });
  return seat;
}
async function seatComputers(id, count, taken) {
  const names = NAMES.filter((n) => !taken.some((t) => t.toLowerCase() === n.toLowerCase())).sort(() => Math.random() - 0.5);
  for (const name of names.slice(0, count)) {
    const seat = { ...await sit(id, name, { computer: true }), character: drawCharacter(), name };
    const saved = store.get('t:' + id); saved.computers.push(seat); store.set('t:' + id, saved);
  }
}
function remember(name) { own.name = name; store.set('me', own); }

function checkLimit() { if (limit.played() >= limit.now()) throw new Error(`You set yourself a limit of ${many(limit.now(), 'table')} a day, and that is reached. Until tomorrow!`); }
async function newTable(name, alone) {
  checkLimit();
  const { id, host, promise } = await ask('/api/tables');
  store.set('t:' + id, { host, promise, computers: [] });
  const me = await sit(id, name);
  store.set('t:' + id, { ...store.get('t:' + id), token: me.token });
  remember(name);
  if (alone) { await seatComputers(id, 3, [name]); await ask(`/api/t/${id}/begin`, { host }); }
  location.href = '/t/' + id;
}

// --- the front page --------------------------------------------------------------------------------

async function frontPage() {
  const twin = hex(random(32)); const other = hex(random(32));
  const pair = [cheque({ mark: twin, from: 'Bruno', to: 'You' }), cheque({ mark: twin, from: 'Bruno', to: 'Anna' })];
  page.className = 'front';
  page.innerHTML = `
  <header class="mast"><h1>Kiteflyers</h1><button type="button" class="plain" data-do="help">Rules</button></header>
  <section class="hero">
    <div class="pitch"><h2>Pay with a cheque. Is it good?</h2>
      <p class="lead">Four players collect cards and pay each other with cheques. Nothing stops you from promising the same coin to two people.
      Only the first of them gets it.</p>
      <form id="play"><label for="name">Your name at the table</label>
        <input id="name" maxlength="16" required autocomplete="off" value="${esc(own.name)}">
        <div class="row"><button>Play against three computers</button><button value="friends" class="second">Set a table for people</button></div>
        <p class="small">About ten minutes. Play money only; the house takes nothing.</p></form></div>
    <div class="demo" aria-live="polite"><p>You sold Bruno some tea for this cheque.</p>
      <div class="pair"><div>${pair[0]}</div><div id="other" class="covered"><div class="back">Anna has a cheque from Bruno too</div></div></div>
      <p id="verdict"><button type="button" class="second" data-do="demo">Lay them side by side</button></p></div>
  </section>
  <section class="steps"><h2>How an evening goes</h2>
    <ol><li><b>Trade by day.</b> Sets of a kind win the prizes. You have four coins to write cheques on, and there is always one more card you need.</li>
    <li><b>Queue in the evening.</b> The teller takes one cheque from each of you. Whom do you trust to wait until tomorrow?</li>
    <li><b>Compare in secret.</b> Whisper: “Mine from Bruno shows a green owl.” It may be a lie. Two cheques side by side cannot lie.</li>
    <li><b>Get caught, or get away.</b> Proof costs the cheat two coins. After the third evening nobody listens any more.</li></ol></section>
  <section class="regular"><div id="book"></div>
    <form id="limit"><h3>Enough is enough</h3><p><label for="tables">Stop me after this many tables a day</label>
    <input id="tables" type="number" min="1" max="50" value="${limit.now()}"> <button class="second">Keep to it</button></p>
    <p class="small" id="limitnote"></p></form></section>
  <footer><p>Pictures by Lorc, Delapouite, Caro Asercion and Skoll from game-icons.net (CC BY 3.0).
  Kites fly best in the wind; writing cheques without money behind them is called kiting, and outside this game it is a crime.</p></footer>`;
  const note = () => { document.getElementById('limitnote').textContent = `Today: ${limit.played()} of ${limit.now()}. ${limit.later() ? `From tomorrow: ${limit.later()}.` : 'A lower number counts at once, a higher one from tomorrow.'}`; };
  note();
  page.onclick = ({ target }) => {
    const what = target.closest('[data-do]')?.dataset.do;
    if (what === 'help') showHelp();
    if (what === 'demo') {
      const place = document.getElementById('other'); place.className = ''; place.innerHTML = pair[1];
      document.querySelector('.demo').classList.add('caught');
      document.getElementById('verdict').innerHTML = `<strong class="red">The same ${faceOf(twin).creature}.</strong> Bruno promised one coin twice. A cheque on another coin would look like this: <span class="mini">${engraving(other)}</span>`;
    }
  };
  document.getElementById('limit').onsubmit = (event) => { event.preventDefault(); limit.set(Math.min(50, Math.max(1, Math.round(Number(event.target.tables.value)) || 1))); event.target.tables.value = limit.now(); note(); };
  document.getElementById('play').onsubmit = async (event) => {
    event.preventDefault(); const buttons = event.target.querySelectorAll('button'); buttons.forEach((b) => { b.disabled = true; });
    try { await newTable(event.target.name.value.trim(), event.submitter?.value !== 'friends'); } catch (error) { tell(error); buttons.forEach((b) => { b.disabled = false; }); }
  };
  const { book } = await ask('/api/book', { spend: publicOf(keys).spend });
  document.getElementById('book').innerHTML = `<h3>Your page in the book of the exchange</h3>${book ? `<p>${record(book)} ${book.net ? `${book.net > 0 ? 'Won' : 'Lost'} so far: <b>${many(Math.abs(book.net), 'coin')}</b>.` : 'You are even so far.'}</p>
    <p class="small">Others at the table see how many of your cheques bounced.</p>` : '<p>Still empty. From your first evening on, everybody you sit down with can see how many of your cheques bounced.</p>'}
    <details><summary>Where are my coins?</summary><p>In a Monero wallet that this browser made for you, on the practice network. They are worth nothing. Any Monero wallet can open it with:</p>
    <p class="code">Address: ${keys.address}</p><p class="code">Secret view key: ${hex(littleEndian(keys.view))}</p><p class="code">Secret spend key: ${hex(littleEndian(keys.spend))}</p></details>`;
}
const littleEndian = (n) => Uint8Array.from({ length: 32 }, (_, i) => Number((n >> BigInt(8 * i)) & 255n));
const record = (b) => `${many(b.tables, 'evening')}, ${many(b.written, 'cheque')} written, ${b.bounced} bounced, ${b.caught ? `caught ${b.caught === 1 ? 'once' : `${b.caught} times`}` : 'never caught'}.`;

// --- the table -------------------------------------------------------------------------------------

let me = null; let view = null; let id = null; let deadline = null; let firstHands = null;
let mine = {};          // what I have chosen so far for the move at hand; emptied when the move is another one
let stage = '';
let talkTo = null; let heard = 0; let busy = false;
const name = (i) => (i === view.me ? 'You' : view.seats[i].name);
const isMe = (i) => i === view.me;

async function tablePage(tableId) {
  id = tableId; page.className = 'room'; const saved = store.get('t:' + id);
  page.innerHTML = '<p class="wait">Looking for the table…</p>';
  const seats = [];
  if (saved?.token) { me = new Player(keys, (what) => ask(`/api/t/${id}/do`, { token: saved.token, what })); seats.push({ token: saved.token, player: me }); }
  const joined = new Set();
  const addComputers = () => {
    for (const c of store.get('t:' + id)?.computers ?? []) {
      if (joined.has(c.token)) continue; joined.add(c.token);
      const player = new Player(keysFrom(unhex(c.seed)), (what) => ask(`/api/t/${id}/do`, { token: c.token, what }));
      seats.push({ token: c.token, player, computer: new Computer(player, c.character) });
    }
  };
  addComputers();
  let failed = false;
  await follow(id, seats, async (player, now, mail) => {
    const seat = seats.find((s) => s.player === player);
    if (player) await player.update(now, mail);
    if (seat?.computer) { seat.computer.think(); return; }
    view = now; deadline = now.left === null ? null : Date.now() + now.left * 1000;
    if (now.phase === 'market' && now.log.length === 1) firstHands = now.log[0].arrived;
    if (now.phase === 'gathering') addComputers();
    drawTable();
  }, { stopped: () => false, trouble: (error) => { trouble(error?.message); failed = Boolean(error?.refused); } });
  if (failed) { page.innerHTML = '<section class="center"><h1>This table is gone</h1><p>Tables are cleared away after some hours, and when the program is started again.</p><p><a class="button" href="/">To the front page</a></p></section>'; trouble(null); }
}

function drawTable() {
  if (view.phase === 'gathering') return waitingRoom();
  if (view.phase === 'broken') { page.innerHTML = `<section class="center"><h1>This evening ends early</h1><p>${esc(view.problem)}</p><p><a class="button" href="/">To the front page</a></p></section>`; return undefined; }
  if (view.phase === 'dealing') { draw(page, '<section class="center"><h1>The house is counting out coins</h1><p>Sixteen real coins of a practice money, four for each of you. This takes a few seconds.</p><div class="counting" aria-hidden="true"><i></i><i></i><i></i><i></i></div></section>'); return undefined; }
  if (!document.getElementById('move')) {
    page.drawn = null;
    page.innerHTML = '<header class="bar" id="bar"></header><div class="board"><div class="left"><section id="move" aria-live="polite"></section><section id="others"></section><section id="mine"></section></div><aside><section id="talk"></section><section id="log"></section><section id="wall"></section></aside></div>';
    if (me && store.get('t:' + id)?.counted !== true) { limit.count(); store.set('t:' + id, { ...store.get('t:' + id), counted: true }); }
  }
  const key = [view.phase, view.day, view.turn, view.round, view.deal?.stage, view.deal?.from, view.beside?.stage, view.refusals].join();
  if (key !== stage) { stage = key; mine = {}; }
  bar(); others(); ownPlace(); logbook(); wall(); talk();
  draw(document.getElementById('move'), view.phase === 'closed' ? closing() : move());
  document.body.classList.toggle('over', view.phase === 'closed');
  return undefined;
}

function waitingRoom() {
  const saved = store.get('t:' + id, {}); const seated = view.me !== null; const free = 4 - view.seats.length;
  const chairs = [0, 1, 2, 3].map((i) => { const s = view.seats[i]; return `<li class="${s ? '' : 'empty'}">${s ? `<b>${esc(s.name)}</b>${i === view.me ? ' (you)' : ''}${s.computer ? ' <span class="tag">computer</span>' : ''}${s.book ? `<br><span class="small">${record(s.book)}</span>` : ''}` : 'free chair'}</li>`; }).join('');
  draw(page, `<section class="center"><h1>A table for four</h1><ol class="chairs">${chairs}</ol>
    ${seated ? '' : free ? `<form id="join"><label for="name">Your name at the table</label><input id="name" maxlength="16" required autocomplete="off" value="${esc(own.name)}"><button>Sit down</button></form>` : '<p>All chairs are taken. You can stay and watch.</p>'}
    ${saved.host ? `<p>Invite others with this address. It works in every browser that can reach this program; on this computer, a second person needs another browser or a private window.</p><p class="code">${esc(location.href)}</p>
    <div class="row">${free ? button('fill', `Fill ${free === 1 ? 'the last chair with a computer' : 'free chairs with computers'}`, { kind: 'second' }) : ''}${button('begin', 'Begin the evening', { off: free > 0 })}</div>`
    : seated ? '<p>The game begins when the person who set up the table says so.</p>' : ''}
    <p>${button('help', 'Read the rules', { kind: 'plain' })}</p></section>`);
  const join = document.getElementById('join');
  if (join) join.onsubmit = async (event) => {
    event.preventDefault();
    try { checkLimit(); const wanted = join.name.value.trim(); const seat = await sit(id, wanted); store.set('t:' + id, { token: seat.token, promise: view.promise, computers: [] }); remember(wanted); location.reload(); } catch (error) { tell(error); }
  };
}

function bar() {
  const when = view.phase === 'closed' ? 'The morning after' : `Day ${view.day} of 3, ${view.phase === 'teller' ? 'evening' : `round ${view.round} of 2`}`;
  draw(document.getElementById('bar'), `<a href="/" class="logo">Kiteflyers</a><span class="when">${when}</span>
    ${view.phase === 'closed' ? '' : `<span class="queue">Teller’s queue tonight: ${view.queue.map((i) => esc(name(i))).join(', ')}</span>`}<span id="clock"></span>${button('help', 'Rules', { kind: 'plain' })}`);
  tickClock();
}
function tickClock() {
  const clock = document.getElementById('clock'); if (!clock) return;
  const left = deadline === null ? null : Math.max(0, Math.round((deadline - Date.now()) / 1000));
  clock.textContent = left === null ? '' : `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`; clock.classList.toggle('short', left !== null && left <= 15);
}
setInterval(tickClock, 500);

const pens = (s) => `<span class="pens" title="cheques written">${'<i></i>'.repeat(Math.min(4, s.written))}${'<i class="none"></i>'.repeat(Math.max(0, 4 - s.written))}${'<i class="more"></i>'.repeat(Math.max(0, s.written - 4))}</span>`;
function others() {
  const html = view.seats.map((s, i) => (isMe(i) ? '' : `<article class="seat ${view.turn === i ? 'on' : ''} ${s.exposed ? 'exposed' : ''}">
    <h3>${esc(s.name)}${s.computer ? ' <span class="tag">computer</span>' : ''}${s.exposed ? ' <span class="tag red">caught</span>' : ''}</h3>
    <p class="wrote">${pens(s)} ${many(s.written, 'cheque')} on 4 coins${s.written > 4 ? '<strong class="red">: one was promised twice</strong>' : ''}</p>
    <div class="cards">${s.cards.map(card).join('')}</div><p class="small">${many(s.points, 'point')}${s.book && s.book.tables ? `. ${record(s.book)}` : ''}</p>
    ${holders(i)}</article>`)).join('');
  draw(document.getElementById('others'), html);
}
/** Who holds cheques from this player: everybody saw them change hands. */
function holders(i) {
  const by = [0, 1, 2, 3].map((h) => [h, view.papers.filter((p) => p.payer === i && p.payee === h).length]).filter(([, n]) => n);
  return by.length ? `<p class="small">Gave cheques to ${list(by.map(([h, n]) => `${h === view.me ? 'you' : esc(name(h))}${n > 1 ? ` (${n})` : ''}`))}.</p>` : '';
}

function coinRow(choose) {
  return `<div class="coins">${me.coins.map((c, i) => {
    const promised = me.written.filter((w) => w.coin === i); const gone = me.isSpent(c.mark); const picked = mine.coins?.includes(i);
    const known = choose && promised.some((w) => w.payee === view.deal.payee);
    const status = `${promised.length ? `promised to ${list(promised.map((w) => esc(name(w.payee))))}` : 'free'}${gone ? ', paid out' : ''}${known ? ', who would see it' : ''}`;
    const inside = `${engraving(c.mark)}<span class="facename">${faceOf(c.mark).name}</span><span class="small ${promised.length > 1 ? 'red' : ''}">${status}</span>`;
    return choose ? `<button type="button" class="coin ${promised.length ? 'promised' : ''}" data-do="coin ${i}" data-key="coin ${i}" aria-pressed="${Boolean(picked)}" ${gone || known ? 'disabled' : ''}>${inside}</button>` : `<div class="coin ${gone ? 'gone' : ''}">${inside}</div>`;
  }).join('')}</div>`;
}

function ownPlace() {
  if (!me || view.me === null) { draw(document.getElementById('mine'), '<p>You are watching this table.</p>'); return; }
  const s = view.seats[view.me];
  draw(document.getElementById('mine'), `<article class="seat own ${view.turn === view.me ? 'on' : ''} ${s.exposed ? 'exposed' : ''}"><h3>Your place${s.exposed ? ' <span class="tag red">caught</span>' : ''}</h3>
    <div class="cards">${s.cards.map(card).join('')}</div><p class="small">${many(s.points, 'point')}. ${many(s.written, 'cheque')} written.</p>${holders(view.me)}
    <h4>Cheques you hold</h4>${me.held.length ? `<div class="cheques">${me.held.map((c) => cheque({ mark: c.mark, from: name(c.payer), to: s.name, state: fate(c) })).join('')}</div>` : '<p class="small">None yet. Sell a card for one.</p>'}
    ${me.seen.length ? `<h4>Shown to you</h4><div class="cheques">${me.seen.map((c) => cheque({ mark: c.mark, from: name(c.payer), to: name(c.payee), state: me.isSpent(c.mark) ? 'gone' : 'seen' })).join('')}</div>` : ''}
    <h4>Your four coins <span class="small">only you see this</span></h4>${coinRow(false)}</article>`);
}

/** A cheque that is still open, though its coin was paid to somebody else, is worth nothing. */
const fate = (c) => (c.state === 'held' && me.isSpent(c.mark) ? 'gone' : c.state);
const waiting = (text) => `<h2>${text}</h2>`;
function move() {
  const v = view; const proof = me && !(v.phase === 'teller' && v.day === 3) ? me.proofs[0] : null;
  const alarm = proof ? `<div class="alarm"><p><strong>You hold proof against ${esc(name(proof.payer))}.</strong> ${proof.numbers.length > 1 ? `Two cheques on the ${faceOf(proof.mark).name}.` : `The ${faceOf(proof.mark).name} was already paid to somebody else.`} After the third day nobody listens.</p>${button('protest', 'Protest', { kind: 'danger' })}</div>` : '';
  return alarm + theMove(v);
}

function theMove(v) {
  const i = v.me;
  if (i === null) return waiting(v.phase === 'teller' ? 'Everybody is at the teller’s window.' : `${esc(name(v.turn))}’s turn.`);
  if (v.phase === 'teller') return teller(v);
  if (v.beside) {
    const { from, to, about, stage: at } = v.beside;
    if (at === 'asked' && to === i) return `<h2>${esc(name(from))} wants to lay cheques from ${esc(name(about))} side by side.</h2><p>You will both see both. If they are on the same coin, you can protest, and each of you gets one coin.</p><div class="row">${button('beside yes', 'Agree')}${button('beside no', 'Refuse', { kind: 'second' })}</div>`;
    return waiting(`${esc(name(from))} and ${isMe(to) ? 'you' : esc(name(to))} may compare cheques from ${isMe(about) ? 'you' : esc(name(about))}…`);
  }
  if (v.deal) {
    const d = v.deal; const { given, wanted } = sides(d);
    if (d.stage === 'asked' && d.to === i) return asked(d, given, wanted);
    if (d.stage === 'paper' && d.payer === i) return `<h2>Write ${cheques(d.cheques)} to ${esc(name(d.payee))}.</h2><p>Choose ${d.cheques === 1 ? 'the coin' : 'the coins'}. You may take a coin that you have promised already. Then only one of the two cheques will be paid, and if the two holders compare them you lose your pledge.</p>${coinRow(true)}<div class="row">${button('sign', 'Sign and hand over', { off: (mine.coins?.length ?? 0) !== d.cheques })}</div>`;
    if (d.stage !== 'asked') return waiting(d.payer === i ? 'Your cheque is being looked at…' : `${esc(name(d.payer))} is writing…`);
    return waiting(isMe(d.from) ? `You offer ${esc(name(d.to))} ${given} for ${wanted}…` : `${esc(name(d.from))} offers ${esc(name(d.to))} ${given} for ${wanted}…`);
  }
  return v.turn === i ? builder(v) : waiting(`${esc(name(v.turn))} is thinking…`);
}

const change = (gone, come) => { const rest = [...view.seats[view.me].cards]; gone.forEach((g) => rest.splice(rest.indexOf(g), 1)); return `Your collection: ${worth(view.seats[view.me].cards)} → <b>${many(worth([...rest, ...come]), 'point')}</b>.`; };
function reputation(i) {
  const s = view.seats[i];
  if (s.exposed) return `${esc(s.name)} was caught.`;
  return s.written ? `${esc(s.name)} has written ${many(s.written, 'cheque')} on four coins so far${s.written > 4 ? ': <strong class="red">at least one coin was promised twice</strong>' : ''}.` : `${esc(s.name)} has written no cheque yet.`;
}
function asked(d, given, wanted) {
  const pays = d.cheques && d.payer === view.me; const broke = pays && view.seats[view.me].exposed;
  return `<h2>${esc(name(d.from))} offers ${given} for ${d.wants.length ? 'your ' : ''}${wanted}.</h2><p>${change(d.wants, d.gives)} ${d.cheques && !pays ? reputation(d.from) : ''}</p><div class="row">${button('answer yes', 'Agree', { off: broke })}${button('answer no', 'Refuse', { kind: 'second' })}</div>`;
}

function builder(v) {
  const to = mine.to; const pairs = [];
  for (const about of new Set(me.held.map((c) => c.payer))) for (const p of v.papers) if (p.payer === about && p.payee !== v.me && !pairs.some((x) => x.about === about && x.to === p.payee)) pairs.push({ about, to: p.payee });
  const choose = (side, cards) => `<div class="cards">${cards.map((g, n) => `<button type="button" class="card ${g}" data-do="${side} ${n}" data-key="${side} ${n}" aria-pressed="${(mine[side] ?? []).includes(n)}">${icon(g)}<span>${g}</span></button>`).join('')}</div>`;
  const count = mine.cheques ?? 0;
  let form = '';
  if (to !== undefined) {
    const them = v.seats[to]; const picked = chosen(); const ready = (picked.gives.length || count > 0) && (picked.wants.length || count < 0) && (picked.gives.length || picked.wants.length);
    const stops = { more: count >= 4 || v.seats[v.me].exposed, less: count <= -4 || them.exposed };
    form = `<div class="deal"><div><h4>You want from ${esc(them.name)}</h4>${choose('want', them.cards)}</div><div><h4>You give</h4>${choose('give', v.seats[v.me].cards)}</div></div>
      <div class="stepper"><span>Cheques:</span>${button('cheques -1', '−', { kind: 'second', off: stops.less })}<output>${count === 0 ? 'none' : count > 0 ? `you write ${count}` : `${esc(them.name)} writes ${-count}`}</output>${button('cheques 1', '+', { kind: 'second', off: stops.more })}</div>
      <p>${ready ? `You give ${describe(picked.gives, count > 0 ? count : 0)} and get ${describe(picked.wants, count < 0 ? -count : 0)}. ${change(picked.gives, picked.wants)}` : 'Choose what you want and what you give for it: cards, or cheques.'} ${count < 0 ? reputation(to) : ''}</p>
      <div class="row">${button('offer', 'Make this offer', { off: !ready })}</div>`;
  }
  return `<h2>Your turn${v.refusals ? ': one more try' : ''}</h2>${to === undefined ? '<p>Every pair inside a set of one kind is a point. Who below has what you collect, or wants what you can spare?</p>' : ''}<p class="label">Deal with</p><div class="row people">${v.seats.map((s, i) => (isMe(i) ? '' : `<button type="button" class="second" data-do="to ${i}" data-key="to ${i}" aria-pressed="${to === i}">${esc(s.name)}</button>`)).join('')}</div>${form}
    ${pairs.length ? `<p class="label">Or lay cheques side by side</p><div class="row">${pairs.map((p) => button(`compare ${p.to} ${p.about}`, `With ${esc(name(p.to))}: cheques from ${esc(name(p.about))}`, { kind: 'second' })).join('')}</div>` : ''}
    <div class="row">${button('pass', 'Pass', { kind: 'plain' })}</div>`;
}
const describe = (cards, count) => list([...(cards.length ? [goods(cards)] : []), ...(count ? [cheques(count)] : [])]);
const chosen = () => ({ gives: (mine.give ?? []).map((n) => view.seats[view.me].cards[n]), wants: (mine.want ?? []).map((n) => view.seats[mine.to].cards[n]) });

function teller(v) {
  if (v.seats[v.me].handed) return waiting(`The teller waits for ${list(v.seats.filter((s) => !s.handed).map((s) => esc(s.name))) || 'nobody'}…`);
  const held = me.held.filter((c) => c.state === 'held'); const last = v.day === 3; const place = v.queue.indexOf(v.me) + 1;
  if (!held.length) return `<h2>Evening ${v.day}: the teller is open.</h2><p>You hold no open cheque.</p><div class="row">${button('hand', 'Go home')}</div>`;
  const option = (c) => { const n = (mine.hand ?? []).indexOf(c.number); return `<button type="button" class="pickcheque" data-do="paper ${c.number}" data-key="paper ${c.number}" aria-pressed="${n >= 0}">${last && n >= 0 ? `<span class="order">${n + 1}</span>` : ''}${cheque({ mark: c.mark, from: name(c.payer), to: v.seats[v.me].name, state: fate(c) })}</button>`; };
  const picked = mine.hand?.length ?? 0;
  return `<h2>${last ? 'The last evening: hand in everything.' : `Evening ${v.day}: which cheque do you hand in?`}</h2>
    <p>${last ? 'The teller goes along the queue, one cheque from each at a time. Tap the cheque you trust least first. Those you leave out follow in the order shown.' : 'Only one. The others have to wait until tomorrow.'} You are number ${place} in the queue.</p>
    <div class="cheques">${held.map(option).join('')}</div><div class="row">${button('hand', last ? `Hand in ${held.length === 1 ? 'the cheque' : `all ${held.length}`}` : picked ? 'Hand it in' : 'Keep them all tonight', { kind: last || picked ? '' : 'second' })}</div>`;
}

function closing() {
  document.getElementById('others').hidden = document.getElementById('mine').hidden = true;
  const order = view.seats.map((s, i) => i).sort((a, b) => view.seats[b].result.total - view.seats[a].result.total); const best = view.seats[order[0]].result.total;
  const winners = order.filter((i) => view.seats[i].result.total === best); const computers = store.get('t:' + id)?.computers ?? [];
  const cell = (n) => `<td>${n || '–'}</td>`;
  const rows = order.map((i) => { const s = view.seats[i]; const r = s.result; return `<tr class="${isMe(i) ? 'you' : ''}"><th scope="row">${esc(name(i))}</th><td><b>${r.total}</b></td><td class="${r.total < 8 ? 'red' : ''}">${r.total > 8 ? '+' : r.total < 8 ? '−' : ''}${Math.abs(r.total - 8)}</td>${cell(r.kept)}${cell(r.cashed)}${cell(r.pledge)}${cell(r.bounty)}${cell(r.prize)}</tr>`; }).join('');
  const TOLD = ['kept every promise it could', 'was open to temptation', 'was a born kiteflyer'];
  const truth = view.seats.map((s, i) => {
    const own = view.papers.filter((p) => p.payer === i); const byMark = Object.groupBy(own.filter((p) => p.mark), (p) => p.mark);
    const coins = Object.entries(byMark).map(([mark, all]) => `<li class="${all.length > 1 ? 'twin' : ''}">${engraving(mark)}<span><b>${faceOf(mark).name}</b><br>${all.map((p) => `${esc(name(p.payee))}: ${p.state === 'paid' ? 'paid' : p.state === 'bounced' ? '<strong class="red">bounced</strong>' : 'never handed in'}`).join('<br>')}</span></li>`).join('');
    const unknown = own.filter((p) => !p.mark).length; const computer = computers.find((c) => c.name === s.name && s.computer);
    return `<article class="seat"><h3>${esc(name(i))}${s.computer ? ' <span class="tag">computer</span>' : ''}${s.exposed ? ' <span class="tag red">caught</span>' : ''}</h3>${computer ? `<p class="small">This one ${TOLD[computer.character]}.</p>` : ''}
      <div class="cards">${s.cards.map(card).join('')}</div><p class="small">${many(s.result.points, 'point')}, place ${s.result.place}</p>${coins ? `<ul class="truth">${coins}</ul>` : '<p class="small">Wrote no cheque that was handed in.</p>'}${unknown ? `<p class="small">${many(unknown, 'cheque')} never handed in.</p>` : ''}</article>`;
  }).join('');
  const flew = Object.values(Object.groupBy(view.papers.filter((p) => p.mark), (p) => p.mark)).filter((all) => all.length > 1).length;
  return `<h2>${winners.some(isMe) ? (winners.length > 1 ? 'You share the evening.' : 'You win the evening.') : `${list(winners.map((i) => esc(name(i))))} ${winners.length > 1 ? 'share' : 'wins'} the evening.`}</h2>
    <p>${flew ? `${many(flew, 'coin was', 'coins were')} promised more than once. Below you see by whom.` : 'Nobody promised a coin twice. Remarkable.'}</p>
    <div class="scroll"><table><thead><tr><th></th><th>total</th><th>won</th><th>coins kept</th><th>cheques cashed</th><th>pledge</th><th>for proof</th><th>prize</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="row"><a class="button" href="/">Another evening</a></div>
    <p class="small">${view.payout ? 'The pot has been paid out on the practice network.' : view.problem ? esc(view.problem) : 'The pot is being paid out…'} ${fairness()}</p><h2>What was behind the cheques</h2><div class="truths">${truth}</div>`;
}

/** The house promised its secret number before anybody sat down, and each seat added one of its own. */
function fairness() {
  const { seed, salts } = view.fair; const promise = store.get('t:' + id)?.promise ?? view.promise; const digest = (text) => hex(sha256(utf8(text)));
  const deck = GOODS.flatMap((g) => Array(7).fill(g)); const word = [seed, ...salts].join('|');
  const order = deck.map((g, i) => [digest(`${word}|${i}`), g]).sort(([a], [b]) => (a < b ? -1 : 1)).map(([, g]) => g);
  const right = digest(seed) === promise && (!firstHands || firstHands.every((hand, i) => hand.every((g, n) => g === order[i * 4 + n])));
  return right ? 'Your browser has checked the shuffle: the house had fixed its part before anybody sat down, and could not choose who gets which card.' : '<strong class="red">The shuffle does not match what the house promised at the beginning.</strong>';
}

function logbook() { draw(document.getElementById('log'), `<h3>What happened</h3><ol>${[...view.log].reverse().slice(0, 40).map((e) => `<li>${happening(e, name, isMe)}${e.kind === 'day' && view.me !== null ? ` A ship brought you ${goods(e.arrived[view.me])}.` : ''}</li>`).join('')}</ol>`); }
function wall() {
  const marks = view.evenings.flatMap((e) => e.marks);
  draw(document.getElementById('wall'), `<h3>The teller’s board</h3>${marks.length ? `<p class="small">These coins are paid out. Another cheque on one of them is worthless.</p><ul class="faces">${marks.map((m) => `<li>${engraving(m)}<span class="small">${faceOf(m).name}</span></li>`).join('')}</ul>` : '<p class="small">In the evening you find the pictures of all paid coins here.</p>'}`);
}

function talk() {
  const place = document.getElementById('talk'); place.hidden = !me || view.me === null || (view.phase === 'closed' && view.seats.filter((s) => !s.computer).length < 2); if (place.hidden) return;
  const people = [0, 1, 2, 3].filter((i) => !isMe(i));
  const fresh = me.talk.slice(heard).filter((t) => t.to === view.me);
  if (fresh.length && !document.getElementById('words')?.value) talkTo = fresh.at(-1).from;
  heard = me.talk.length; talkTo ??= people[0];
  if (!place.firstChild) {
    place.innerHTML = '<h3>Whisper</h3><div id="who" class="row people" role="group" aria-label="Whisper to"></div><ol id="said" aria-live="polite"></ol><div id="phrases" class="row"></div><form id="say"><label for="words" class="hidden">Your words</label><input id="words" maxlength="300" autocomplete="off" placeholder="True or not"><button class="second">Whisper</button></form>';
    document.getElementById('say').onsubmit = (event) => { event.preventDefault(); const field = document.getElementById('words'); const text = field.value.trim(); if (text) { field.value = ''; run(() => me.say(talkTo, text)); } };
  }
  draw(document.getElementById('who'), people.map((i) => `<button type="button" class="second" data-do="talk ${i}" data-key="talk ${i}" aria-pressed="${i === talkTo}">${esc(name(i))}</button>`).join(''));
  const said = me.talk.filter((t) => t.from === talkTo || t.to === talkTo);
  draw(document.getElementById('said'), said.length ? said.map((t) => `<li class="${isMe(t.from) ? 'me' : ''}"><b>${esc(name(t.from))}</b> ${esc(t.text)}</li>`).join('') : `<li class="small">Only ${esc(name(talkTo))} will read this.</li>`);
  const list_ = document.getElementById('said'); list_.scrollTop = list_.scrollHeight;
  const phrases = view.phase === 'closed' ? [] : people.filter((i) => i !== talkTo && view.papers.some((p) => p.payer === i && p.payee === talkTo)).map((i) => `What does your cheque from ${name(i)} show?`)
    .concat(me.held.filter((c) => c.state === 'held' && c.payer !== talkTo).map((c) => `Mine from ${name(c.payer)} shows the ${faceOf(c.mark).name}. Have you seen it?`));
  draw(document.getElementById('phrases'), [...new Set(phrases)].slice(0, 5).map((p) => `<button type="button" class="phrase" data-do="phrase" data-text="${esc(p)}">${esc(p)}</button>`).join(''));
}

async function run(work) {
  if (busy) return;
  busy = true; document.body.classList.add('busy');
  try { await new Promise((done) => setTimeout(done)); await work(); } catch (error) { tell(error); } finally { busy = false; document.body.classList.remove('busy'); }
}
const toggle = (what, value) => { const all = mine[what] ?? []; mine[what] = all.includes(value) ? all.filter((v) => v !== value) : [...all, value]; };

function tableClick({ target }) {
  const pressed = target.closest('[data-do]'); if (!pressed) return;
  const [what, a, b] = pressed.dataset.do.split(' '); const n = Number(a);
  const actions = {
    help: showHelp,
    fill: () => run(() => seatComputers(id, 4 - view.seats.length, view.seats.map((s) => s.name))),
    begin: () => run(() => ask(`/api/t/${id}/begin`, { host: store.get('t:' + id).host })),
    to: () => { mine = { to: n }; }, want: () => toggle('want', n), give: () => toggle('give', n),
    cheques: () => { mine.cheques = Math.max(-4, Math.min(4, (mine.cheques ?? 0) + n)); },
    offer: () => { const { gives, wants } = chosen(); run(() => me.offer(mine.to, gives, wants, mine.cheques ?? 0)); },
    pass: () => run(() => me.pass()), answer: () => run(() => me.answer(a === 'yes')),
    coin: () => { toggle('coins', n); if (view.deal?.cheques === 1) mine.coins = mine.coins.slice(-1); },
    sign: () => { const { coins } = mine; run(() => me.pay(coins)); },
    compare: () => run(() => me.askBeside(n, Number(b))), beside: () => run(() => me.answerBeside(a === 'yes')),
    protest: () => { const [proof] = me.proofs; run(() => me.protest(proof)); },
    paper: () => { if (view.day === 3) toggle('hand', a); else mine.hand = mine.hand?.[0] === a ? [] : [a]; },
    hand: () => { const first = mine.hand ?? []; const all = me.held.filter((c) => c.state === 'held').map((c) => c.number); run(() => me.hand(view.day === 3 ? [...first, ...all.filter((x) => !first.includes(x))] : first)); },
    talk: () => { talkTo = n; }, phrase: () => run(() => me.say(talkTo, pressed.dataset.text)),
  };
  actions[what]?.();
  if (view && document.getElementById('move')) drawTable();
}

const path = location.pathname.match(/^\/t\/([0-9a-f]{8})$/);
if (path) { page.onclick = tableClick; tablePage(path[1]).catch((error) => { console.error(error); trouble('This page has stumbled. Reload it to go on; nothing is lost.'); }); } else frontPage().catch(tell);
