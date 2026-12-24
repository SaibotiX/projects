// The roll: made here, read here. Without a # it is the counter where a new one is started.
import { $, READERS, ask, choice, cleanName, copy, hear, keep, lettering, make, myReader, tell } from './common.js';
import { desk, hashText, newRoll, openHead, openName, openOrder, rollFrom, sealHead, sealName, sealOrder, secretForName } from './crypto.js';
import { square } from './square.js';

const page = $('#page');
const PRACTICE = [
  { n: 'Agnieszka', s: 'pl' }, { n: 'Thảo', s: 'vi' }, { n: 'Joaquín', s: 'es' }, { n: 'Çağla', s: 'tr' }, { n: 'Geneviève', s: 'fr' },
];
const bytes = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
const day = (seconds) => new Date(seconds * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
let reader = myReader();
let roll;
let terms;
let state;
let people = new Map();
let order = [];

window.addEventListener('hashchange', () => location.reload());
begin().catch(failed);

async function begin() {
  terms = await desk('GET', 'terms');
  if (!location.hash) return counter();
  roll = await rollFrom(location.hash.slice(1));
  if (!roll) return page.replaceChildren(make('h1', {}, 'This link is not whole'), make('p', {}, 'Copy it again, to its last letter.'));
  if (!roll.secret) { location.replace('/join.html' + location.hash); return undefined; }
  return look();
}

function failed(error) {
  page.replaceChildren(make('h1', {}, 'The roll did not open'), make('p', {}, error.message),
    make('p', {}, make('button', { type: 'button', onclick: () => location.reload() }, 'Try again'), ' ', make('a', { class: 'button', href: '/roll.html' }, 'Start a new roll')));
}

function counter() {
  const mine = keep.get('rolls') ?? [];
  const title = make('input', { id: 'title', maxlength: 80, required: true, placeholder: 'e.g. Class of 2027' });
  const start = make('button', { class: 'main' }, 'Start the roll');
  page.replaceChildren(
    make('section', { class: 'hall' }, make('h1', {}, 'Forty names, one microphone'),
      make('p', { class: 'lead' }, 'A graduation, a wedding, a new class, a waiting room: somebody must read out names they have never seen. Send one link round. Everybody enters their own name and checks how it sounds. You get the whole list in your letters, in your language, and can hear each one.'),
      make('form', { class: 'row', onsubmit: async (event) => {
        event.preventDefault();
        start.disabled = true;
        try {
          const made = await newRoll();
          const head = await sealHead(made, { title: title.value.trim() });
          await desk('POST', 'rolls', { body: JSON.stringify({ id: made.id, reader: await hashText(made.secret), head: btoa(String.fromCharCode(...head)) }) });
          keep.set('rolls', [{ title: title.value.trim(), link: made.reader }, ...mine].slice(0, 30));
          location.hash = made.reader;
        } catch (error) { tell(error); start.disabled = false; }
      } }, make('p', { class: 'field' }, make('label', { for: 'title' }, 'What is the roll for?'), title), start)),
    make('section', { class: 'panel' }, make('h2', {}, 'What it costs'),
      terms.price === null ? make('p', {}, 'Nothing: this copy of the program runs without money.')
        : make('p', {}, 'Five names for seven days are free. Larger rolls, up to 400 names, cost ', make('b', {}, terms.price + ' XMR for 30 days'), '; that is an example price. More money buys more days and less buys fewer, in proportion, so no payment is wrong or lost. XMR is Monero, a digital coin that is paid without giving a name.'),
      make('p', {}, 'No account, no e-mail address. The names are locked in the browser of whoever enters them, and only your reading link opens them. The desk that keeps them sees how many there are and when they came.')),
    mine.length ? make('section', {}, make('h2', {}, 'Rolls started in this browser'),
      make('ul', {}, mine.map((r) => make('li', {}, make('a', { href: '/roll.html#' + r.link }, r.title))))) : '');
}

async function look() {
  const seen = await desk('GET', 'rolls/' + roll.id, { secret: roll.secret });
  state = { ...seen, ...(await openHead(roll, bytes(seen.head))) };
  document.title = state.title;
  const saved = seen.place ? await openOrder(roll, bytes(seen.place)).catch(() => []) : [];
  const here = seen.names.map((n) => n.id);
  order = [...saved.filter((id) => here.includes(id)), ...here.filter((id) => !saved.includes(id))];
  for (const id of [...people.keys()]) if (!here.includes(id)) people.delete(id);
  draw();
  for (const id of here) {
    if (people.has(id)) continue;
    try {
      const { entry, recording } = await openName(roll, await desk('GET', 'rolls/' + roll.id + '/names/' + id, { secret: roll.secret, raw: true }));
      const name = cleanName(entry);
      if (!name) throw new Error('empty');
      people.set(id, { name, recording, kind: entry.kind });
    } catch (error) {
      if (error.status === 404) continue;
      people.set(id, { broken: true });
    }
  }
  drawNames();
}

function draw() {
  const now = Date.now() / 1000;
  const over = state.until <= now;
  const invite = new URL('/join.html#' + roll.guest, location.href).href;
  const readers = choice(READERS, reader, { id: 'reader', onchange: (event) => { reader = event.target.value; keep.set('mine', reader); drawNames(); } });
  page.replaceChildren(
    make('h1', {}, state.title),
    make('section', { class: 'panel noprint' }, make('h2', {}, 'Ask for the names'),
      line('This link is for the people on the roll. It lets them put their own name in, and see nobody else.', invite),
      line('This link opens the roll. Keep it: it is the only key, and whoever has it can also take names out.', location.href)),
    make('div', { class: 'bar' }, make('h2', { id: 'names' }, 'The names'), make('p', { class: 'noprint' }, make('label', { for: 'reader' }, 'I read '), readers)),
    make('p', { class: 'chips noprint' },
      make('button', { type: 'button', class: 'main', onclick: () => stage(0) }, 'Read them out'),
      make('button', { type: 'button', onclick: () => print() }, 'Print'),
      make('button', { type: 'button', onclick: () => look().catch(tell) }, 'Look for new names'),
      make('button', { type: 'button', onclick: alphabet }, 'Sort by alphabet'),
      !state.names.length && make('button', { type: 'button', onclick: fillPractice }, 'Fill in five made-up guests')),
    make('ol', { class: 'caller', id: 'caller' }),
    terms.price === null ? '' : till(over),
    make('section', { class: 'noprint' }, make('h2', {}, 'Finished?'),
      make('button', { type: 'button', onclick: remove }, 'Delete the roll and all names'),
      make('p', { class: 'note' }, 'Otherwise it can be read for 30 days after its time ends, and is then deleted.')));
  drawNames();
}

function line(text, link) {
  const button = make('button', { type: 'button', onclick: () => copy(link, button) }, 'Copy');
  return make('div', {}, make('p', {}, text), make('p', { class: 'link' }, make('input', { readonly: true, value: link, 'aria-label': text, onfocus: (e) => e.target.select() }), button));
}

let drawing = 0;
async function drawNames() {
  const turn = ++drawing;
  const list = $('#caller');
  $('#names').textContent = order.length ? order.length + (order.length === 1 ? ' name' : ' names') : 'No names yet';
  const rows = order.map((id, i) => {
    const one = people.get(id);
    const word = make('div', {}, one?.name ? make('span', { class: 'proper' }, one.name.n) : make('span', { class: 'proper' }, one?.broken ? 'This entry cannot be read. Take it out and ask again.' : 'opening …'));
    return { one, word, node: make('li', {}, make('span', { class: 'number' }, String(i + 1)), word, make('div', { class: 'tools' },
      one?.name && hearing(one),
      make('button', { type: 'button', 'aria-label': 'Move up', disabled: i === 0, onclick: () => move(i, -1) }, '↑'),
      make('button', { type: 'button', 'aria-label': 'Move down', disabled: i === order.length - 1, onclick: () => move(i, 1) }, '↓'),
      make('button', { type: 'button', onclick: () => takeOut(id, one?.name?.n) }, 'Take out'))) };
  });
  list.replaceChildren(...rows.map((r) => r.node));
  for (const { one, word } of rows) {
    if (!one?.name) continue;
    const sign = await ask('sign', { name: one.name, reader });
    if (turn !== drawing) return;
    one.sign = sign;
    word.replaceChildren(sign ? lettering(sign, reader) : '', make('span', { class: 'proper' }, one.name.n + (one.kind === 'practice' ? ' (made up)' : '')));
  }
}

const hearing = (one) => (one.recording
  ? make('button', { type: 'button', class: 'hear', onclick: () => {
    const url = URL.createObjectURL(new Blob([one.recording]));
    const sound = new Audio(url);
    sound.onended = () => URL.revokeObjectURL(url);
    sound.play().catch(() => tell('This browser cannot play the recording.'));
  } }, '▸ their own voice')
  : hear('hear', { name: one.name }));

async function saveOrder() {
  drawNames();
  try { await desk('PUT', 'rolls/' + roll.id + '/order', { secret: roll.secret, body: await sealOrder(roll, order) }); } catch (error) { tell(error); }
}
function move(i, by) { [order[i], order[i + by]] = [order[i + by], order[i]]; saveOrder(); }
function alphabet() {
  const last = (id) => people.get(id)?.name?.n ?? '';
  order.sort((a, b) => last(a).localeCompare(last(b)));
  saveOrder();
}
async function takeOut(id, name) {
  if (!confirm('Take ' + (name ?? 'this name') + ' off the roll?')) return;
  try { await desk('DELETE', 'rolls/' + roll.id + '/names/' + id, { secret: roll.secret }); await look(); } catch (error) { tell(error); }
}
async function remove() {
  if (!confirm('Delete the roll and every name on it? This cannot be undone.')) return;
  try {
    await desk('DELETE', 'rolls/' + roll.id, { secret: roll.secret });
    keep.set('rolls', (keep.get('rolls') ?? []).filter((r) => r.link !== roll.reader));
    location.href = '/roll.html';
  } catch (error) { tell(error); }
}
async function fillPractice(event) {
  event.target.disabled = true;
  try {
    for (const name of PRACTICE) {
      const { id, secret } = secretForName();
      await desk('PUT', 'rolls/' + roll.id + '/names/' + id, { secret, body: await sealName(roll, { ...name, kind: 'practice' }) });
    }
  } catch (error) { tell(error); }
  look().catch(tell);
}

/** One name at a time, as large as the screen; arrow keys turn the page. */
function stage(at) {
  const ready = order.map((id) => people.get(id)).filter((one) => one?.sign);
  if (!ready.length) return tell('There is nothing to read out yet.');
  const box = make('div', { id: 'stage', role: 'dialog', 'aria-label': 'Reading out' });
  const close = () => { box.remove(); document.removeEventListener('keydown', keys); };
  const turn = (by) => { at = Math.min(ready.length - 1, Math.max(0, at + by)); show(); };
  const keys = (event) => {
    if (event.key === 'Escape') close();
    if (event.key === 'ArrowRight' || event.key === 'PageDown') turn(1);
    if (event.key === 'ArrowLeft' || event.key === 'PageUp') turn(-1);
  };
  const show = () => {
    const one = ready[at];
    const next = make('button', { type: 'button', class: 'main', disabled: at === ready.length - 1, onclick: () => turn(1) }, 'Next');
    box.replaceChildren(
      make('div', { class: 'row' }, make('span', {}, (at + 1) + ' of ' + ready.length), hearing(one), make('button', { type: 'button', onclick: close }, 'Close')),
      make('div', { class: 'middle' }, lettering(one.sign, reader), make('p', { class: 'proper' }, one.name.n)),
      make('div', { class: 'row' }, make('button', { type: 'button', disabled: at === 0, onclick: () => turn(-1) }, 'Back'), next));
    next.focus();
  };
  document.addEventListener('keydown', keys);
  document.body.append(box);
  show();
  return undefined;
}

function till(over) {
  const amount = make('input', { id: 'amount', inputmode: 'decimal', value: terms.price, size: 8 });
  const pay = make('button', { type: 'button', onclick: async () => {
    pay.disabled = true;
    try {
      await desk('POST', 'rolls/' + roll.id + '/practice-pay', { secret: roll.secret, body: JSON.stringify({ amount: amount.value }) });
      tell('Paid. It counts as soon as it is written into the chain, here after a few seconds.');
      watch(state.paid);
    } catch (error) { tell(error); }
    pay.disabled = false;
  } }, 'Pay with practice coins');
  const paid = Number(state.paid) > 0;
  return make('section', { class: 'panel noprint', id: 'till' }, make('h2', {}, 'Room and time'),
    make('p', {}, over ? 'The time of this roll ended on ' + day(state.until) + '. It can still be read; new names wait until time is added.'
      : 'Open for new names until ' + day(state.until) + ', with room for ' + state.most + '.' + (paid ? ' Paid so far: ' + state.paid + ' XMR.' : ' This is the free part.')),
    Number(state.arriving) > 0 && make('p', {}, state.arriving + ' XMR are on their way.'),
    Number(state.held) > 0 && make('p', {}, state.held + ' XMR were sent locked and count once they can be used.'),
    make('div', { class: 'pay' }, make('div', {},
      make('p', {}, terms.price + ' XMR add 30 days and make room for 400 names. Any other amount adds days in proportion, whenever it comes. Send to:'),
      make('p', {}, make('code', {}, state.address)),
      terms.practice && make('p', { class: 'row' }, make('span', { class: 'field' }, make('label', { for: 'amount' }, 'Worthless coins, for trying it out'), amount), pay)),
    make('div', { class: 'square' }, square('monero:' + state.address, 'A square code with the payment address'))));
}

async function watch(before) {
  for (let i = 0; i < 40; i++) {
    await new Promise((done) => setTimeout(done, 1500));
    const seen = await desk('GET', 'rolls/' + roll.id, { secret: roll.secret });
    if (seen.paid !== before) { await look(); tell('The payment has arrived.'); return; }
  }
  tell('The payment is not there yet. Look again in a minute.');
}
