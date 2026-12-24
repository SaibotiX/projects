'use strict';
const $ = q => document.querySelector(q), NS = 'http://www.w3.org/2000/svg';
const ICONS = {
  door: 'M-7 11V-11H7V11M3 1v1', television: 'M-12-8H12V6H-12ZM-5 11H5', speaker: 'M-7-11H7V11H-7ZM-3 4a3 3 0 1 0 6 0a3 3 0 1 0-6 0M0-6v.1',
  robot: 'M-11 0a11 11 0 1 0 22 0a11 11 0 1 0-22 0M-6-4H6', fridge: 'M-8-12H8V12H-8ZM-8-3H8M-4-8v2M-4 1v4', camera: 'M-11-7H5V7H-11ZM5-2L12-7V7L5 2',
  stranger: 'M-4-5a5 5 0 1 1 6 5q-2 1-2 4M0 10v.1', lamp: 'M-9 0L-5-11H5L9 0ZM0 0V9M-6 11H6', phone: 'M-6-11H6V11H-6ZM-1 8H1', thing: 'M-9-9H9V9H-9ZM-3 0H3'};
const KINDS = {television: 'Television', speaker: 'Speaker', robot: 'Vacuum robot', fridge: 'Fridge', camera: 'Camera', lamp: 'Lamp', thing: 'Something else', stranger: 'I do not know'};
const SPOTS = {'Living room': [[155, 118], [240, 155], [258, 98], [130, 172]], 'Bedroom': [[440, 118], [360, 155], [345, 98], [470, 178]],
  'Hall': [[178, 260], [425, 262]], 'Kitchen': [[150, 357], [232, 357], [270, 352]], 'Child’s room': [[425, 357], [345, 357], [472, 357]]};
const EDGE = [[70, 34], [38, 130], [40, 290], [215, 20], [560, 50], [548, 420], [552, 262], [48, 400], [40, 210], [390, 20], [556, 155], [300, 437]];
const TRY = {camera: ['look', 'Look through it from outside'], robot: ['clean', 'Send it round now'], speaker: ['play', 'Ask it for a song'], television: ['film', 'Start a film']};
const DULL = ['rented', 'helper'];
let away = null;  // while time passes: the last line that had been read
let S = null, drawn = '', places = {}, seats = {}, first = true, shown = null;

const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter(k => k != null)); return e; };
const svg = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.append(e); return e; };
const button = (text, act, cls = '') => make('button', {textContent: text, onclick: act, className: cls});
const icon = (kind, parent) => svg('path', {d: ICONS[kind] || ICONS.thing, fill: 'none', stroke: '#1d2b4f', 'stroke-width': 2.4, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, parent);
const size = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : n >= 1e6 ? Math.round(n / 1e6) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' kB';
const short = s => s.length > 14 ? s.slice(0, 13) + '…' : s;

async function post(path, body = {}) {
  try {
    const r = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Housemates': '1'}, body: JSON.stringify(body)});
    const said = await r.json();
    if (!r.ok) throw new Error(said.error);
    return said;
  } catch (e) {
    sorry(e instanceof TypeError ? 'The door does not answer. Is the program still running?' : e.message);
    return null;
  }
}
let sorryTimer;
function sorry(text) { const s = $('#sorry'); s.textContent = text; s.hidden = false; clearTimeout(sorryTimer); sorryTimer = setTimeout(() => { s.hidden = true; }, 9000); }

// The plan

function seat(thing, taken) {
  const free = (SPOTS[thing.room] || []).concat(thing.room ? [] : SPOTS.Hall).find(p => !taken.has(p + ''));
  if (free) taken.add(free + '');
  return free;
}
function edge(party, from) {
  if (places[party]) return places[party];
  const used = new Set(Object.values(places).map(String));
  const free = EDGE.filter(p => !used.has(p + '')).sort((a, b) => Math.hypot(a[0] - from[0], a[1] - from[1]) - Math.hypot(b[0] - from[0], b[1] - from[1]))[0];
  if (free) places[party] = free;
  return free;
}
function draw() {
  const taken = new Set(), letters = [], hunting = S.hunt && S.practice;
  const night = S.hour >= 23 || S.hour < 6, passing = S.practice && S.practice.passing;
  const things = S.things.slice().sort((a, b) => (a.kind === 'stranger') - (b.kind === 'stranger') || !a.room - !b.room);
  seats = {};
  for (const t of things) { const p = seat(t, taken); if (p) seats[t.id] = p; }
  for (const t of things) if (seats[t.id]) for (const c of t.contacts.filter(c => !DULL.includes(c.kind)).slice(0, t.kind === 'stranger' ? 3 : 8)) letters.push([t, c]);
  const sign = JSON.stringify([things.map(t => [t.id, t.name, t.kind, t.room, t.socket]), letters.map(([t, c]) => [t.id, c.party, c.rule, c.busy, c.alarm]), S.rules, S.hunt && !!S.hunt.plug, night, passing && S.clock, S.practice && S.practice.off]);
  if (sign === drawn) return;
  drawn = sign;
  const s = $('#svg'), had = document.activeElement?.dataset?.d;
  s.replaceChildren();
  svg('path', {d: 'M100 70H500V410H100Z', fill: night ? '#e3cf86' : '#fbe9a8', stroke: '#f2c230', 'stroke-width': 16}, s);
  svg('path', {d: 'M100 70H500V410H100ZM300 70V215M100 215H255M345 215H500M100 320H255M345 320H500M300 320V410', fill: 'none', stroke: '#1d2b4f', 'stroke-width': 4}, s);
  for (const [t, x, y] of [['Living room', 112, 205], ['Bedroom', 428, 205], ['Hall', 112, 235], ['Kitchen', 240, 401], ['Child’s room', 310, 401]]) svg('text', {x, y, class: 'room'}, s).textContent = t;
  const pills = {};
  for (const [t, c] of letters.sort((a, b) => b[1].busy - a[1].busy)) {
    const a = seats[t.id], b = edge(c.party, a);
    if (!b || S.practice?.off === t.id) continue;
    pills[c.party] = [c.name, b];
    svg('path', {d: 'M' + a + 'Q' + (a[0] + 300) / 2 + ' ' + (a[1] > 262 ? 300 : 235) + ' 300 262' + (c.rule ? '' : 'Q' + (b[0] < 300 ? 200 : 420) + ' 262 ' + b), class: 'th' + (c.rule ? ' cut' : '') + (c.busy ? ' busy' : '') + (c.alarm && !c.rule ? ' red' : '')}, s);
  }
  for (const [name, b] of Object.values(pills)) {
    const text = short(name), w = text.length * 9 + 18, x = Math.min(Math.max(b[0], w / 2 + 2), 598 - w / 2);
    svg('rect', {x: x - w / 2, y: b[1] - 14, width: w, height: 27, rx: 13, fill: '#fff', stroke: '#1d2b4f', 'stroke-width': 1.5}, s);
    svg('text', {x, y: b[1] + 5, 'text-anchor': 'middle'}, s).textContent = text;
  }
  const loose = [];
  for (const t of [{id: 'door', name: 'The door', kind: 'door', contacts: []}, ...things]) {
    const p = t.id === 'door' ? [300, 262] : seats[t.id], plug = hunting && t.kind !== 'phone' && t.kind !== 'door' && t.kind !== 'stranger';
    if (!p) { loose.push(button(t.name, () => press(t), 'small')); continue; }
    const g = svg('g', {class: 'dev' + (S.practice?.off === t.id ? ' off' : '') + (t.kind === 'stranger' ? ' sus' : '') + (plug ? ' hot' : ''), transform: 'translate(' + p + ')', tabindex: 0, role: 'button', 'aria-label': plug ? 'Unplug ' + t.name : t.name, 'data-d': t.id}, s);
    svg('circle', {r: 22}, g); icon(t.kind, g); svg('text', {y: 39, 'text-anchor': 'middle'}, g).textContent = short(t.name);
    g.onclick = () => press(t);
    g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); press(t); } };
  }
  if (passing) { svg('rect', {x: 195, y: 412, width: 210, height: 36, rx: 8, fill: '#1d2b4f'}, s); svg('text', {x: 300, y: 437, 'text-anchor': 'middle', style: 'fill:#f2c230;font-size:20px'}, s).textContent = S.day + ' ' + S.clock; }
  $('#loose').hidden = !loose.length; $('#loose').replaceChildren(...(loose.length ? [make('span', {textContent: 'Without a room yet:'}), ...loose] : []));
  if (had) document.querySelector('[data-d="' + CSS.escape(had) + '"]')?.focus();
  const r = $('#rules');
  r.hidden = !S.rules.length;
  r.querySelector('ul').replaceChildren(...S.rules.map(x => { const b = button('Undo', () => post('/api/undo', {rule: x.id}), 'small'); b.setAttribute('aria-label', 'Undo: ' + x.text); return make('li', {}, x.text, b); }));
}

// The chat

const partOf = h => h < 7 ? ', while you slept' : h < 12 ? ' morning' : h < 17 ? ' afternoon' : ' evening';
const kindOf = n => n.who === 'door' ? 'door' : n.stranger ? 'stranger' : S.things.find(t => t.id === n.who)?.kind || 'thing';
function bubble(n) {
  const m = make('div', {className: 'm' + (n.alarm ? ' alarm' : '')});
  m.dataset.asks = n.asks.length;
  if (n.who === 'me' || n.who === 'flat') { m.classList.add(n.who); m.append(...n.text.map(t => make('p', {textContent: t}))); return m; }
  const kind = kindOf(n);
  const s = svg('svg', {viewBox: '-24 -24 48 48', 'aria-hidden': 'true'});
  svg('circle', {r: 22, fill: kind === 'door' ? '#f2c230' : '#dfeaf0'}, s); icon(kind, s);
  const body = make('div', {className: 'body'}, make('span', {className: 'who', textContent: n.who === 'door' ? 'The door' : n.name || 'A thing that has left'}, make('small', {textContent: n.time})), ...n.text.map(t => make('p', {textContent: t})));
  if (n.asks.length) body.append(make('div', {className: 'ask'}, ...n.asks.map((a, i) => button(a.say, () => a.open ? openBook() : post('/api/answer', {line: n.id, choice: i})))));
  m.dataset.kind = kind; m.append(s, body);
  return m;
}
function chat() {
  const box = $('#lines'), wide = innerWidth > 760, c = $('#chat');
  const low = wide ? c.scrollHeight - c.scrollTop - c.clientHeight < 160 : document.documentElement.scrollHeight - scrollY - innerHeight < 260;
  const fresh = [];
  let label = '';
  for (const n of S.lines) {
    const here = n.weekday + partOf(+n.time.slice(0, 2)), old = box.querySelector('[data-id="' + n.id + '"]');
    if (old) {
      if (+old.dataset.asks !== n.asks.length || old.dataset.kind && old.dataset.kind !== kindOf(n)) { const m = bubble(n); m.dataset.id = n.id; old.replaceWith(m); }
    } else {
      if (here !== label && n.who !== 'me') { const d = make('p', {className: 'day', textContent: here}); box.append(d); fresh.push(d); }
      const m = bubble(n); m.dataset.id = n.id; box.append(m); fresh.push(m);
    }
    label = here;
  }
  if (away !== null) {  // read on from where time began to pass
    if (S.practice?.passing || !S.lines.some(n => n.id > away)) return;
    const next = box.querySelector('[data-id="' + S.lines.find(n => n.id > away).id + '"]'), head = next.previousElementSibling;
    away = null;
    (head?.className === 'day' ? head : next).scrollIntoView({block: 'start'});
    return;
  }
  if (!fresh.length) return;
  const end = () => wide ? c.scrollTop = c.scrollHeight : scrollTo({top: document.documentElement.scrollHeight});
  if (first) { first = false; if (S.lines.length > 9) end(); return; }
  if (!low && S.lines.at(-1).who !== 'me' && !S.lines.slice(-4).some(n => n.who === 'me')) return;
  const tall = fresh.at(-1).getBoundingClientRect().bottom - fresh[0].getBoundingClientRect().top > (wide ? c.clientHeight : innerHeight - 330) * .85;
  if (tall) fresh[0].scrollIntoView({block: 'start'}); else end();
}

function foot() {
  const f = $('#foot'), h = $('#hunt'), p = S.practice, state = JSON.stringify([p, S.hour >= 17, S.hunt, S.lines.length > 0, S.listening]);
  if (f.dataset.state === state) return;
  f.dataset.state = state;
  f.hidden = !p && S.lines.length > 0;
  if (p) {
    const go = (what, text, cls) => { const b = button(text, () => { away = S.lines.at(-1)?.id || 0; post('/api/practice', {do: what}); }, cls); b.disabled = !!p.passing; b.dataset.k = what; return b; };
    const had = document.activeElement?.dataset?.k;
    const pick = (yes, text) => { const i = make('input', {type: 'radio', name: 'sees', checked: p.through_door === yes, disabled: !!p.passing, onchange: () => post('/api/sees', {letters: yes})}); i.dataset.k = 'sees' + yes; return make('label', {}, i, ' ' + text); };
    f.replaceChildren(
      make('p', {textContent: p.passing ? 'Time passes. Every letter you miss is really sent …' : 'Everything is said for now. In this practice flat you can make time pass:'}),
      go('night', S.hour >= 17 || S.hour < 4 ? 'Go to bed, and see what they said at night' : 'On to the next morning', 'go'), go('week', 'On to next Sunday evening'),
      make('fieldset', {}, make('legend', {textContent: 'What the door sees here'}), pick(true, 'The letters too, so also how much is sent'), pick(false, 'Only whose way is asked, as in most homes')));
    if (had) f.querySelector('[data-k="' + had + '"]')?.focus();
  } else if (!S.lines.length) {
    f.replaceChildren(make('p', {textContent: S.things.length ? 'I hear ' + S.things.length + ' of you and listen for ten minutes before anybody speaks. You can press the things in the plan meanwhile.' : 'Nobody has asked the door for the way yet. The things in your home still ask the router. The page Help says, step by step, how to point them here.'}), make('a', {href: '/help#home', textContent: 'Open the steps'}));
  }
  h.hidden = !S.hunt;
  if (S.hunt) {
    const plug = S.hunt.plug;
    if (plug) h.replaceChildren(make('p', {textContent: plug.what + ' is unplugged. ' + (plug.silent < 2 ? 'I am listening …' : 'The stranger has been silent for ' + plug.silent + ' seconds …')}), make('progress', {max: plug.need, value: plug.silent}));
    else if (p) h.replaceChildren(make('p', {textContent: 'Hot and cold: press a thing in the plan to pull its plug. I listen whether the stranger goes quiet.'}), button('Stop looking', () => post('/api/giveup'), 'small'));
    else if (!h.querySelector('input')) {
      const what = make('input', {id: 'what', placeholder: 'bedside lamp', maxLength: 40});
      h.replaceChildren(make('p', {textContent: 'Hot and cold: pull one plug, then tell me which. I listen whether the stranger goes quiet.'}),
        make('form', {className: 'row', onsubmit: e => { e.preventDefault(); post('/api/pull', {what: what.value}); }}, make('label', {}, 'I have unplugged', what), make('button', {textContent: 'It is out'})), button('Stop looking', () => post('/api/giveup'), 'small'));
    }
  }
}

// Sheets

function sheet(title, wide, ...inside) {
  const d = $('#dlg'), box = d.firstElementChild;
  d.className = wide ? 'wide' : '';
  box.replaceChildren(make('h2', {id: 'dlg-title', textContent: title}), ...inside.filter(e => e));
  if (!d.open) d.showModal();
}
$('#shut').onclick = () => $('#dlg').close();
$('#dlg').onclose = () => { shown = null; clearInterval(watch); };
const para = text => make('p', {textContent: text});

function press(t) {
  if (S.hunt && S.practice && !['door', 'phone', 'stranger'].includes(t.kind)) { if (!S.hunt.plug) post('/api/pull', {thing: t.id}); return; }
  if (t.kind === 'door') {
    return sheet('The door', false, para(S.practice ? 'This program. The things of the practice flat ask it for the way to everybody they write to, and their letters go through it.' : 'This program. The things in your home ask it for the way to everybody they write to.'),
      para('It knows who asked, for whom, and when. ' + (S.practice?.through_door ? 'Here letters go through it too, so it also knows how large they are. ' : 'It does not know how much is sent. ') + 'It cannot open a letter, and does not try.'),
      para('It cannot see a thing that knows an address by heart, or that asks somebody else for the way.'), make('p', {}, make('a', {href: '/help#blind', textContent: 'What it cannot see, in full'})));
  }
  shown = t.id; thingSheet();
}
function thingSheet() {
  const t = S.things.find(x => x.id === shown);
  if (!t) return;
  if (t.kind === 'phone') return sheet(t.name, false, para('A guest here, not a housemate. The door does not note whom it writes to and tells nobody. It only notices whether the phone is awake, to compare it with the things, and forgets that after two days.'),
    S.practice ? null : button('It is a thing after all', async () => { await post('/api/thing', {id: t.id, person: false}); $('#dlg').close(); }));
  const act = async (path, body) => { await post(path, body); $('#dlg').close(); };
  const list = t.contacts.filter(c => c.n || c.refused).map(c => {
    const facts = [c.n ? c.n.toLocaleString('en') + ' ' + (t.passes ? 'letters' : 'questions for the way') + ', the last ' + c.last : '', c.up > 1000 && t.passes ? size(c.up) + ' sent' : '', c.refused ? 'refused ' + c.refused.toLocaleString('en') + ' times' : ''].filter(Boolean).join('; ');
    const b = c.rule ? button('Allow again', () => act('/api/undo', {rule: c.rule}), 'small') : button('Not to them any more', () => act('/api/forbid', {thing: t.id, party: c.party}), 'small');
    b.setAttribute('aria-label', b.textContent + ': ' + c.name);
    return make('li', {}, make('span', {}, make('b', {textContent: c.name}), make('small', {textContent: facts}), make('small', {textContent: c.names.slice(0, 3).join(', ') + (c.names.length > 3 ? ' …' : '')})), b);
  });
  const name = make('input', {value: t.name, maxLength: 40}), kind = make('select', {}, ...Object.entries(KINDS).map(([v, l]) => make('option', {value: v, textContent: l, selected: v === t.kind}))),
    room = make('select', {}, make('option', {value: '', textContent: 'none'}), ...Object.keys(SPOTS).map(r => make('option', {value: r, textContent: r, selected: r === t.room}))), person = make('input', {type: 'checkbox'});
  const everything = S.rules.find(r => r.thing === t.id && r.party === '*');
  sheet(t.name, false, para(list.length ? 'Whom it writes to:' : 'It has not written to anybody since the door is here.'), make('ul', {className: 'contacts'}, ...list.slice(0, 12)),
    list.length > 12 ? make('details', {}, make('summary', {textContent: (list.length - 12) + ' more'}), make('ul', {className: 'contacts'}, ...list.slice(12))) : null,
    make('div', {className: 'row'}, list.length && !everything ? button('It shall write to nobody', () => act('/api/forbid', {thing: t.id, party: '*'})) : null,
      t.kind === 'stranger' ? button('Who are you?', () => act('/api/who', {thing: t.id})) : null,
      S.practice && TRY[t.kind] ? button(TRY[t.kind][1], () => act('/api/practice', {do: TRY[t.kind][0]})) : null),
    make('details', {}, make('summary', {textContent: 'Name, room and kind'}), make('form', {onsubmit: e => { e.preventDefault(); act('/api/thing', {id: t.id, name: name.value, kind: kind.value, room: room.value, person: person.checked || undefined}); }},
      make('div', {className: 'row'}, make('label', {}, 'Name', name), make('label', {}, 'Kind', kind), make('label', {}, 'Room', room)),
      make('div', {className: 'row'}, make('label', {className: 'tick'}, person, 'It is a person’s phone or computer: leave it alone')), make('button', {textContent: 'Save'}))));
}

// The address book

let watch, words = '';
async function openBook() {
  shown = null; clearInterval(watch);
  const offer = await post('/api/book/offer') || {whole: S.book.whole, size: S.book.size, made: S.book.made, closed: true};
  const ask = make('input', {id: 'words', value: words, placeholder: 'samsung, or a name such as roku.com', size: 30, type: 'search'}), found = make('ul', {id: 'found'});
  const look = async () => {
    words = ask.value;
    if (words.trim().length < 2) return found.replaceChildren();
    const r = await post('/api/book/search', {words});
    if (r) found.replaceChildren(...(r.found.length ? r.found.map(f => make('li', {}, make('b', {textContent: f.name}), para(f.who + (f.source ? ' (' + f.source + ')' : '')), ...f.breaks.map(b => make('small', {textContent: b + ' '}))))
      : [make('li', {textContent: r.whole ? 'The book does not know that.' : 'Not in the free pages. The whole book has many more.'})]));
  };
  let timer; ask.oninput = () => { clearTimeout(timer); timer = setTimeout(look, 250); };
  const pay = make('div');
  sheet('The address book', true, para('It says who is behind a name, and what is known to stop working if you forbid it.'),
    para(offer.whole ? 'You have the whole book: ' + offer.size.toLocaleString('en') + ' names, made on ' + offer.made + '.' : 'You have the free pages: ' + offer.size + ' names that many homes meet, and the made-up companies of the practice flat.'),
    make('div', {className: 'row'}, make('label', {}, 'Look somebody up', ask)), found, pay,
    offer.sources ? make('details', {}, make('summary', {textContent: 'Where it is from, and whose it is'}), make('ul', {}, ...offer.sources.map(s => make('li', {}, s.name + ': ', make('a', {href: s.url, textContent: s.source, rel: 'noreferrer', target: '_blank'}), '. Licence: ' + s.licence + '. ' + s.entries.toLocaleString('en') + ' names in your copy.'))),
      para('These licences let you copy the book and give it away. What you pay for is that somebody keeps it up to date and brings it to you.')) : null);
  look();
  if (!offer.closed) payment(pay, offer);
}
async function payment(box, offer) {
  box.replaceChildren(make('h3', {textContent: offer.whole ? 'Your ticket' : 'The whole book: ' + offer.price + ' XMR for a year'}));
  if (offer.money === 'opening') { box.append(para('The till opens within a minute.')); watch = setInterval(async () => { const o = await post('/api/book/offer'); if (o && o.money !== 'opening') { clearInterval(watch); payment(box, o); } }, 2500); return; }
  if (!offer.open) { box.append(para('The till is closed at the moment.')); return; }
  if (!offer.ticket) {
    box.append(para('Over fourteen thousand names instead of ' + offer.size + ', renewed every week for a year. You pay with Monero, a kind of digital cash, because a list of the things in your home should not have your name on it. No account, no e-mail.'),
      para('If you pay less you get less time, if you pay more you get more. What you do not use you can have back.'));
    const code = make('input', {size: 26, maxLength: 40});
    box.append(make('div', {className: 'row'}, button('Get a ticket', async () => { words = ''; if (await post('/api/book/ticket')) openBook(); }, 'go')),
      make('details', {}, make('summary', {textContent: 'I have a ticket already'}), make('form', {className: 'row', onsubmit: async e => { e.preventDefault(); if (await post('/api/book/use', {code: code.value})) openBook(); }}, make('label', {}, 'Its code', code), make('button', {textContent: 'Use it'}))));
    return;
  }
  const t = await post('/api/book/look');
  if (!t) return;
  const state = make('p'), get = make('div', {className: 'row'}), back = make('input', {size: 30});
  const tell = x => {
    state.textContent = (x.coming !== '0' ? x.coming + ' XMR are on their way; that takes some minutes, here a few seconds. ' : '') + (x.until ? 'Paid until ' + new Date(x.until * 1000).toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'}) + '.' : x.coming !== '0' ? '' : x.paid === '0' ? 'Nothing paid yet.' : 'The time of this ticket is over. Pay again and it goes on; the book you have stays yours.');
    const want = x.until && !offer.whole;
    if (want && !get.childElementCount) get.append(button('Fetch the whole book', async () => { if (await post('/api/book/fetch')) openBook(); }, 'go'));
  };
  const how = make('details', {open: !t.until}, make('summary', {textContent: t.until ? 'Pay for more time' : 'How to pay'}),
    make('div', {className: 'pay'}, make('img', {src: '/qr.svg?text=' + encodeURIComponent('monero:' + t.address + '?tx_amount=' + offer.price), alt: 'The address as a square code for a phone wallet'}),
      make('div', {}, para('Send ' + offer.price + ' XMR to this address:'), make('p', {className: 'code', textContent: t.address}),
        offer.practice ? make('div', {className: 'row'}, button('Pay ' + offer.price + ' with practice coins', () => post('/api/book/pay', {piconero: 3e10}), 'go'), button('Pay only 0.01', () => post('/api/book/pay', {piconero: 1e10}))) : null,
        offer.practice ? make('small', {textContent: 'Practice coins are worth nothing. They are sent on a private Monero chain on this computer.'}) : null)));
  box.append(para('Write down the code of your ticket: whoever has it has the ticket.'), make('p', {className: 'code', textContent: t.code}), state, get, how,
    make('details', {}, make('summary', {textContent: 'What the seller learns'}), para('That somebody with this ticket fetched the book, and from which internet address. Everybody gets the same whole book, and the looking up happens here. This is all that is sent:'), make('p', {className: 'code', textContent: offer.sent || 'Nothing has been fetched yet.'})),
    make('details', {}, make('summary', {textContent: 'Have the rest back'}), para('The unused time is paid back. The book you have stays yours.'), make('form', {className: 'row', onsubmit: async e => { e.preventDefault(); const r = await post('/api/book/return', {address: back.value}); if (r) { sorryless('Sent back: ' + r.returned + ' XMR, less the fee.'); openBook(); } }}, make('label', {}, 'Your Monero address', back), make('button', {textContent: 'Send it back'}))));
  tell(t);
  watch = setInterval(async () => { const x = await post('/api/book/look'); if (x) tell(x); }, 2500);
}
function sorryless(text) { sorry(text); $('#sorry').style.background = '#1d2b4f'; setTimeout(() => { $('#sorry').style.background = ''; }, 9000); }
$('#open-book').onclick = openBook;

(async () => {
  for (let version = -1; ;) {
    try {
      const r = await fetch('/api/state?after=' + version);
      if (r.status === 401) return location.reload();
      S = await r.json(); version = S.version;
      $('#badge').hidden = !S.practice;
      chat(); draw(); foot();
    } catch (e) {
      if (!(e instanceof TypeError)) console.error(e);
      sorry('The door does not answer. Is the program still running? This page tries again by itself.');
      await new Promise(done => setTimeout(done, 3000));
    }
  }
})();
