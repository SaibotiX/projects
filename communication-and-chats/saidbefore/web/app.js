import { NAMES, WORDS } from '/words.js';

const LANGS = Object.keys(NAMES);
const FACES = ['fell', 'caslon', 'didot', 'besley'];
const main = document.getElementById('main'), sheet = document.getElementById('page');
const store = {
  get(key, otherwise) { try { return JSON.parse(localStorage.getItem(key)) ?? otherwise; } catch { return otherwise; } },
  set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* a private window may refuse; the page works without */ } },
};
const guess = LANGS.find(l => (navigator.language || '').startsWith(l)) || 'en';
let mine = store.get('mine', guess), theirs = store.get('theirs', guess === 'es' ? 'en' : 'es');
let ui = mine, w = WORDS[ui], carried = null, visit = 0;

// small helpers

function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e && k !== 'list') e[k] = v;
    else e.setAttribute(k, v);
  }
  e.append(...kids.flat().filter(x => x != null && x !== false));
  return e;
}
const fill = (text, o) => text.replace(/\{(\w+)\}/g, (_, k) => o[k]);
const button = (text, onclick, cls = '') => el('button', { type: 'button', className: cls, onclick }, text);

async function ask(call, body) {
  let r;
  try {
    r = await fetch('/api/' + call, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch { throw Object.assign(new Error('offline'), { key: 'offline' }); }
  const out = await r.json();
  if (!r.ok) throw Object.assign(new Error(out.error), { key: out.error });
  return out;
}
let fading;
function tell(text) {
  const note = document.getElementById('note');
  note.textContent = text;
  note.className = 'on';
  clearTimeout(fading);
  fading = setTimeout(() => { note.className = ''; }, 6000);
}
const trouble = e => { if (!e.key) console.error(e); tell(w.e[e.key] || w.e.unknown); };
const doing = f => async ev => {
  const b = ev?.currentTarget;
  if (b?.tagName === 'BUTTON') b.disabled = true;
  try { await f(ev); } catch (e) { trouble(e); } finally { if (b?.tagName === 'BUTTON') b.disabled = false; }
};

function speak(lang) {
  ui = lang;
  w = WORDS[lang];
  document.documentElement.lang = lang;
  document.getElementById('ui').value = lang;
}

// a strip of paper with a line on it

function strip(line, langs, extra = [], small = true) {
  const face = [...line.book].reduce((s, c) => s + c.charCodeAt(0), 0) % FACES.length;
  const paper = el('div', { className: 'paper cut' + line.id % 5 }, el('p', { lang: langs[0], className: 'line' }, line.mine));
  return el('div', { className: 'strip ' + FACES[face] }, paper,
    el('div', { className: 'under' },
      small && el('p', { lang: langs[1], className: 'other' }, el('b', {}, NAMES[langs[1]]), ' ', line.theirs),
      ...extra,
      button(line.title, doing(() => openPage(line, langs)), 'quiet source')));
}

async function openPage(line, langs) {
  const p = await ask('page', { line: line.id, mine: langs[0], theirs: langs[1] });
  const side = s => el('section', { lang: s.lang },
    el('h3', {}, NAMES[s.lang]),
    s.paras.map(q => el('p', { className: q.here ? 'here' : '' }, q.here ? marked(q.text, s.line) : q.text)),
    el('p', { className: 'credit', lang: ui }, (s.translator ? w.translated + ' ' + s.translator : isOriginal(line.book, s.lang) ? w.original : w.unknown_tr) + '. ' + w.source + ' ' + s.gutenberg.join(', ')));
  sheet.replaceChildren(el('div', { className: 'pagehead' }, el('h2', {}, p.title, el('span', {}, ' ' + w.by + ' ' + p.author)), button(w.close, () => sheet.close())),
    el('div', { className: 'sides' }, p.sides.map(side)));
  sheet.showModal();
  sheet.querySelectorAll('.here').forEach(h => h.scrollIntoView({ block: 'center' }));
}
const ORIGINAL = { candide: 'fr', quixote: 'es', eighty: 'fr', pinocchio: 'it', tulip: 'fr', musketeers: 'fr', betrothed: 'it', crime: '', werther: 'de', camellias: 'fr', ghosts: '', solness: '', heidi: 'de' };
const isOriginal = (book, lang) => (ORIGINAL[book] ?? 'en') === lang;

function marked(text, line) {
  for (const cut of [line, line.replace(/[.!?…]+$/, '')]) {
    const at = text.indexOf(cut);
    if (at >= 0) return [text.slice(0, at), el('mark', {}, cut), text.slice(at + cut.length)];
  }
  return el('mark', {}, text);
}

// say what you mean, get lines

function finder({ langs, seat, take, takeWord, tries }) {
  const box = el('textarea', { id: 'say', rows: 2, maxLength: 300, spellcheck: true });
  const out = el('div', { className: 'found', 'aria-live': 'polite' });
  let asked = '', skip = 0, turn = 0;
  const search = doing(async () => {
    const say = box.value.trim(), my = ++turn;
    if (!say) { box.focus(); throw { key: 'say_something' }; }
    const again = say === asked;
    skip = again ? skip + 6 : 0;
    const [a, b] = langs();
    const got = await ask('find', { say, mine: a, theirs: b, seat, skip });
    if (my !== turn) return;
    asked = say;
    if (!again) out.replaceChildren();
    out.querySelector('.more')?.remove();
    if (!got.lines.length) { out.append(el('p', { className: 'hint more' }, w.none)); return; }
    if (!got.near && !again) out.append(el('p', { className: 'hint' }, w.far));
    for (const line of got.lines) out.append(strip(line, [a, b], [button(takeWord, doing(() => take(line, say)), 'go')]));
    out.append(button(w.more, search, 'more plain'));
  });
  box.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); search(); } });
  box.addEventListener('input', () => { if (box.value.trim() !== asked) skip = 0; });
  const clear = () => { box.value = ''; asked = ''; turn++; out.replaceChildren(); };
  return { clear, out, node: el('div', { className: 'finder' },
    el('label', { htmlFor: 'say' }, w.mean), el('p', { className: 'hint' }, w.mean_help),
    el('div', { className: 'row' }, box, button(w.find, search, 'go')),
    tries && el('div', { className: 'tries' }, w.tries.map(t => button(t, () => { box.value = t; search(); }, 'plain'))), out) };
}

// the first page

function choose(value, set) {
  return el('select', { onchange: e => set(e.target.value) }, LANGS.map(l => el('option', { value: l, selected: l === value }, NAMES[l])));
}
const talks = () => store.get('talks', []);
function remember(talk) { store.set('talks', [talk, ...talks().filter(t => t.seat !== talk.seat)].slice(0, 100)); }

function home() {
  carried = null;
  const doors = el('section', { className: 'doors' });
  const setMine = v => { if (v === theirs) theirs = mine; mine = v; store.set('mine', mine); store.set('theirs', theirs); speak(mine); home(); };
  const setTheirs = v => { if (v === mine) mine = theirs; theirs = v; store.set('mine', mine); store.set('theirs', theirs); speak(mine); home(); };
  const f = finder({ langs: () => [mine, theirs], takeWord: w.take, tries: true, take: (line, meant) => {
    carried = { line, meant };
    showDoors();
    doors.scrollIntoView({ behavior: 'smooth', block: 'start' });
    doors.querySelector('button').focus({ preventScroll: true });
  } });
  function showDoors() {
    const name = el('input', { id: 'name', maxLength: 40, autocomplete: 'off' });
    doors.replaceChildren(el('h2', {}, carried ? w.taken : w.who),
      ...(carried ? [strip(carried.line, [mine, theirs])] : []),
      el('div', { className: 'three' },
        el('div', {}, el('h3', {}, w.friend), el('p', {}, w.friend_help), el('label', { htmlFor: 'name' }, w.name_ask), name,
          button(w.make, doing(async () => sit('friend', await ask('friend', { mine, theirs }), name.value.trim())), 'go')),
        el('div', {}, el('h3', {}, w.stranger), el('p', {}, w.stranger_help), button(w.sit, () => { location.hash = 'wait'; }, 'go')),
        el('div', {}, el('h3', {}, w.shelf), el('p', {}, w.shelf_help), button(w.sit, doing(async () => sit('shelf', await ask('shelf', { mine, theirs }))), 'go'))));
  }
  showDoors();
  const list = talks();
  main.className = 'home';
  const way = el('div', { className: 'way' });
  main.replaceChildren(el('div', { className: 'hero' }, el('div', {}, el('h1', {}, w.title), el('p', { className: 'lead' }, w.lead)), way),
    list.length ? el('section', { className: 'mine' }, el('h2', {}, w.yours), el('ul', {}, list.map(t => el('li', {},
      el('a', { href: '#t=' + t.seat }, t.name || w[t.kind]), el('span', {}, ' ' + NAMES[t.theirs] + ' '),
      button('×', () => { store.set('talks', talks().filter(x => x.seat !== t.seat)); home(); }, 'quiet')))) ) : '',
    el('div', { className: 'langs' }, el('label', {}, w.i_speak + ' ', choose(mine, setMine)), el('label', {}, w.they_speak + ' ', choose(theirs, setTheirs))),
    f.node, doors, el('details', { className: 'know' }, el('summary', {}, w.know), el('p', {}, w.know_text)));
  main.querySelectorAll('.mine li button').forEach(b => b.setAttribute('aria-label', w.forget));
  showWay(way).catch(trouble);
}

// one meaning on its way, with a real line of the shelf in the two languages chosen
async function showWay(way) {
  const pair = [mine, theirs], say = w.tries[0], { lines } = await ask('find', { say, mine, theirs });
  if (!lines.length || pair.join() !== [mine, theirs].join()) return;
  const paper = (text, lang) => { const s = strip({ ...lines[0], mine: text }, [lang, lang], [], false); s.querySelector('.under').remove(); return s; };
  way.replaceChildren(el('p', { className: 'label' }, w.you_mean), el('p', { className: 'thought' }, say),
    el('p', { className: 'label' }, w.you_pick + ' (' + lines[0].title + ')'), paper(lines[0].mine, mine),
    el('p', { className: 'label' }, w.they_read), paper(lines[0].theirs, theirs));
}

async function sit(kind, got, name = '') {
  remember({ seat: got.seat, kind, name, mine, theirs });
  if (got.invite) store.set('invite:' + got.seat, got.invite);
  if (carried) {
    const { line, meant } = carried;
    carried = null;
    try { await say(got.seat, line, meant); } catch (e) { trouble(e); }
  }
  location.hash = 't=' + got.seat;
}
async function say(seat, line, meant, pin) {
  await ask('say', { seat, line: line.id, pin });
  if (meant) store.set('meant:' + seat, { ...store.get('meant:' + seat, {}), [line.id]: meant });
}

// an invitation

async function invited(invite) {
  const i = await ask('invitation', { invite });
  speak(i.mine);
  main.className = 'home';
  main.replaceChildren(el('h1', {}, w.invited), el('p', { className: 'lead' }, fill(w.invited_help, { them: NAMES[i.theirs], you: NAMES[i.mine] })),
    button(w.sit, doing(async () => {
      const got = await ask('join', { invite });
      remember({ seat: got.seat, kind: 'friend', name: '', mine: i.mine, theirs: i.theirs });
      location.replace('#t=' + got.seat);
    }), 'go big'), el('details', { className: 'know' }, el('summary', {}, w.know), el('p', {}, w.know_text)));
}

// waiting for a stranger

async function waitForOne(my) {
  let who = store.get('who');
  if (!who) { who = crypto.randomUUID(); store.set('who', who); }
  const others = el('p', { className: 'hint' });
  main.className = 'home';
  main.replaceChildren(el('h1', {}, w.waiting), el('p', { className: 'lead' }, w.waiting_help), others,
    button(w.instead, doing(async () => sit('shelf', await ask('shelf', { mine, theirs }))), 'go'));
  while (my === visit) {
    const got = await ask('wait', { who, mine });
    if (my !== visit) return;
    if (got.seat) {
      const t = await ask('look', { seat: got.seat });
      theirs = t.theirs;
      if (carried) carried = null; // it was chosen for another language
      await sit('stranger', got);
      return;
    }
    others.textContent = got.waiting ? '' : w.nobody;
    await new Promise(r => setTimeout(r, 3000));
  }
}

// at the table

async function table(seat, my) {
  let t = await ask('look', { seat });
  if (my !== visit) return;
  speak(t.mine);
  const langs = [t.mine, t.theirs];
  const known = talks().find(x => x.seat === seat);
  if (!known) remember({ seat, kind: t.kind, name: '', mine: t.mine, theirs: t.theirs });
  const cloth = el('div', { className: 'cloth', 'aria-live': 'polite' }), state = el('p', { className: 'state' });
  const replies = el('div', { className: 'replies' }), pins = el('div', { className: 'pins' });
  let after = 0, pin;

  const lay = async (line, meant) => {
    await say(seat, line, meant, pin);
    pin = undefined;
    drawPins();
    f.clear();
    replies.replaceChildren();
  };
  const f = finder({ langs: () => langs, seat, takeWord: w.send, take: lay });

  function pinText(p) {
    const [day, time] = p.split('T'), o = { timeZone: 'UTC' };
    if (day) Object.assign(o, { weekday: 'long', day: 'numeric', month: 'long' });
    if (time) Object.assign(o, { hour: 'numeric', minute: '2-digit' });
    return new Intl.DateTimeFormat(ui === 'en' ? 'en-GB' : ui, o).format(new Date((day || '2000-01-01') + 'T' + (time || '00:00') + 'Z'));
  }
  function drawPins() {
    if (t.kind !== 'friend') return;
    if (pin) { pins.replaceChildren(el('span', { className: 'tag' }, pinText(pin)), ' ' + w.pinned + ' ', button(w.unpin, () => { pin = undefined; drawPins(); }, 'quiet')); return; }
    const day = el('input', { type: 'date' }), time = el('input', { type: 'time' });
    const set = () => { pin = (day.value || '') + (time.value ? 'T' + time.value.slice(0, 5) : '') || undefined; if (pin) drawPins(); };
    pins.replaceChildren(el('details', {}, el('summary', {}, w.pin), el('label', {}, w.day + ' ', day), el('label', {}, w.time + ' ', time), button('OK', set, 'plain')));
  }

  function draw(said) {
    const meant = store.get('meant:' + seat, {});
    for (const m of said) {
      after = Math.max(after, m.n);
      const s = strip(m, langs, [m.me && meant[m.id] && el('p', { className: 'meant' }, w.meant + ': ' + meant[m.id])]);
      s.classList.add(m.me ? 'me' : 'them');
      if (m.pin) s.prepend(el('span', { className: 'tag' }, pinText(m.pin)));
      cloth.append(s);
    }
    if (said.length) {
      cloth.querySelector('.empty')?.remove();
      cloth.lastElementChild.scrollIntoView({ behavior: after === said.at(-1).n && cloth.children.length > said.length ? 'smooth' : 'auto', block: 'center' });
    }
  }
  async function suggest(said) {
    if (t.ended || !said.length || said.at(-1).me) { if (said.length) replies.replaceChildren(); return; }
    const { lines } = await ask('answers', { seat });
    replies.replaceChildren(...(lines.length ? [el('h2', {}, w.answers), el('div', { className: 'found' }, lines.map(l => strip(l, langs, [button(w.send, doing(() => lay(l)), 'go')])))] : []));
  }
  let shown = '';
  function drawState() {
    const now = [t.ended, t.seated, t.here].join();
    if (now === shown) return;
    shown = now;
    const invite = store.get('invite:' + seat);
    state.replaceChildren(t.ended ? w.ended : t.kind === 'shelf' ? w.shelf_here : !t.seated ? w.not_come : (t.kind === 'stranger' ? fill(w.stranger_here, { them: NAMES[t.theirs] }) + '. ' : '') + (t.here ? w.here : w.away));
    asking.replaceChildren(...(!t.seated && invite ? inviteBox(invite) : []));
    lower.hidden = t.ended;
  }
  function inviteBox(invite) {
    const link = el('input', { readOnly: true, value: location.origin + '/#i=' + invite, onclick: e => e.target.select() });
    link.setAttribute('aria-label', w.invite);
    return [el('p', {}, w.invite), el('div', { className: 'row' }, link, button(w.copy, async () => {
      try { await navigator.clipboard.writeText(link.value); tell(w.copied); } catch { link.select(); document.execCommand('copy'); tell(w.copied); }
    }, 'go')), el('p', { className: 'hint' }, w.keep)];
  }
  const sure = (question, act) => () => {
    sheet.replaceChildren(el('div', { className: 'ask' }, el('p', {}, question), el('div', { className: 'row' }, button(w.yes, doing(async () => { sheet.close(); await act(); }), 'go'), button(w.no, () => sheet.close()))));
    sheet.showModal();
  };
  const gone = () => { store.set('talks', talks().filter(x => x.seat !== seat)); for (const k of ['meant:', 'invite:']) localStorage.removeItem(k + seat); location.hash = ''; };
  const menu = el('details', { className: 'menu' }, el('summary', {}, w.menu), el('div', {},
    button(w.book, () => booklet(langs, t.kind === 'friend' ? known?.name : '', cloth), 'plain'),
    t.kind === 'stranger' && button(w.part, sure(w.part_ask, async () => { await ask('leave', { seat }); gone(); }), 'plain'),
    t.kind === 'stranger' && button(w.report, sure(w.report_ask, async () => { await ask('leave', { seat, report: true }); gone(); }), 'plain'),
    button(w.tear, sure(w.tear_ask, async () => { await ask('tear', { seat }); gone(); }), 'plain')));
  const asking = el('div', { className: 'invite' });
  const lower = el('div', { className: 'lower' }, replies, pins, f.node);
  main.className = 'talk';
  main.replaceChildren(el('div', { className: 'top' }, el('h1', {}, known?.name || w[t.kind]), menu), state, asking, cloth, lower);
  if (!t.said.length) cloth.append(el('p', { className: 'hint empty' }, w.empty));
  drawPins();
  drawState();
  draw(t.said);
  suggest(t.said).catch(trouble);
  while (my === visit && !t.ended) {
    try {
      const next = await ask('look', { seat, after, patient: true });
      if (my !== visit) return;
      t = next;
      draw(t.said);
      drawState();
      suggest(t.said).catch(trouble);
    } catch (e) {
      if (my !== visit) return;
      trouble(e);
      if (e.key !== 'offline') { if (e.key === 'no_table') lower.hidden = true; return; }
      await new Promise(r => setTimeout(r, 4000));
    }
  }
}

function booklet(langs, name, cloth) {
  const rows = [...cloth.querySelectorAll('.strip')].map(s => el('tr', { className: s.classList.contains('me') ? 'me' : '' },
    el('td', { lang: langs[0] }, s.querySelector('.line').textContent, s.querySelector('.tag') ? el('em', {}, ' ' + s.querySelector('.tag').textContent) : ''),
    el('td', { lang: langs[1] }, s.querySelector('.other').lastChild.textContent), el('td', {}, s.querySelector('.source').textContent)));
  document.getElementById('booklet')?.remove();
  document.body.append(el('article', { id: 'booklet' }, el('h1', {}, name || 'Said Before'), el('p', {}, w.booklet),
    el('table', {}, el('thead', {}, el('tr', {}, el('th', {}, NAMES[langs[0]]), el('th', {}, NAMES[langs[1]]), el('th', {}))), el('tbody', {}, rows))));
  print();
}

// where to go

async function route() {
  const my = ++visit, [what, key] = location.hash.slice(1).split('=');
  sheet.close();
  try {
    if (what === 't') await table(key, my);
    else if (what === 'i') await invited(key);
    else if (what === 'wait') { speak(mine); await waitForOne(my); }
    else { speak(mine); home(); }
  } catch (e) {
    if (my !== visit) return;
    main.className = 'home';
    main.replaceChildren(el('h1', {}, w.e[e.key] || w.e.unknown), el('a', { href: '#' }, w.back));
    if (!e.key) console.error(e);
  }
  scrollTo(0, what === 't' ? scrollY : 0);
}

const uiSelect = document.getElementById('ui');
uiSelect.append(...LANGS.map(l => el('option', { value: l }, NAMES[l])));
uiSelect.addEventListener('change', () => {
  if (!location.hash.slice(1)) { if (uiSelect.value === theirs) theirs = mine; mine = uiSelect.value; store.set('mine', mine); store.set('theirs', theirs); speak(mine); home(); }
  else { mine = uiSelect.value; if (theirs === mine) theirs = mine === 'en' ? 'es' : 'en'; store.set('mine', mine); store.set('theirs', theirs); location.hash = ''; }
});
addEventListener('hashchange', route);
speak(mine);
route();
