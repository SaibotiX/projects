import * as E from './engine.js';
import * as W from './words.js';
import { SCENES } from './scenes.js';
import { TRICKS } from './tricks.js';

const { DAY } = E;
const $ = (s) => document.querySelector(s);
function h(tag, props, ...kids) {
  const [head, ...cls] = tag.split('.'), [name, id] = head.split('#');
  const el = document.createElement(name);
  if (id) el.id = id;
  if (cls.length) el.className = cls.join(' ');
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style') el.style.cssText = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(9).filter((k) => k != null && k !== false));
  return el;
}
const svg = (html, cls) => { const s = h('span.' + cls, { 'aria-hidden': 'true' }); s.innerHTML = html; return s; };
const FOX = '<svg viewBox="0 0 64 60"><path d="M6 4l17 12h18L58 4l-4 29-22 24L10 33z" fill="#d4541b"/><path d="M10 33l14 1 8 23zM54 33l-14 1-8 23z" fill="#fff6e6"/><path d="M19 27l8 3M45 27l-8 3" stroke="#22302e" stroke-width="3.4" stroke-linecap="round"/><circle cx="32" cy="53" r="3.6" fill="#22302e"/></svg>';
const LAMB = '<svg viewBox="0 0 64 60"><g fill="#fffdf6" stroke="#2f5d8a" stroke-width="2.4"><circle cx="20" cy="14" r="9"/><circle cx="32" cy="10" r="10"/><circle cx="44" cy="14" r="9"/></g><ellipse cx="9" cy="28" rx="9" ry="5" transform="rotate(20 9 28)" fill="#2f5d8a"/><ellipse cx="55" cy="28" rx="9" ry="5" transform="rotate(-20 55 28)" fill="#2f5d8a"/><path d="M17 20h30v16c0 13-7 21-15 21s-15-8-15-21z" fill="#2f5d8a"/><circle cx="25" cy="32" r="2.8" fill="#fff"/><circle cx="39" cy="32" r="2.8" fill="#fff"/><path d="M28 47q4 4 8 0" stroke="#fff" stroke-width="2.4" fill="none" stroke-linecap="round"/></svg>';

const PARTS = [['rules', 'The rules'], ['referee', 'Was that allowed?'], ['paper', 'The finished sheet'], ['tricks', 'Where else it happens']];
const store = { get: (k) => { try { return JSON.parse(localStorage.getItem('letter.' + k)); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem('letter.' + k, JSON.stringify(v)); } catch { /* private window: works without memory */ } } };

let sheet, part = 'rules', who = 'fox', view = 'week', note = '', typed = '';
let fox, lamb, holes, gone, before, trouble, happened = [], happenedDay = 4;

const encode = (s) => btoa(unescape(encodeURIComponent(JSON.stringify(s)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const decode = (s) => JSON.parse(decodeURIComponent(escape(atob(s.replace(/-/g, '+').replace(/_/g, '/')))));

// A sheet from a link comes from somebody else: take over only what a sheet can hold.
function tidy(x) {
  const model = SCENES.find((s) => s.scene === x.scene); if (!model) throw new Error('unknown');
  const str = (v, d) => (typeof v === 'string' && v.trim() ? v.trim().slice(0, 60) : d);
  const int = (v, max = 7 * DAY) => (Number.isInteger(v) && v >= 0 && v <= max ? v : null);
  const need = (v, max) => { const n = int(v, max); if (n == null) throw new Error('number'); return n; };
  const dayList = (v) => (Array.isArray(v) ? v.filter((d) => int(d, 6) != null) : 'all');
  const s = { ...E.clone(model), noun: str(x.noun, model.noun), day: x.day ? 360 : 0 };
  if (Array.isArray(x.kinds) && x.kinds.length) s.kinds = x.kinds.slice(0, 6).map((k) => str(k, 'something'));
  if (Array.isArray(x.sleep)) s.sleep = [need(x.sleep[0], 1439), need(x.sleep[1], 1439)];
  if (Array.isArray(x.duties)) s.duties = x.duties.slice(0, 6).map((d, i) => ({ id: str(d.id, 'd' + i), name: str(d.name, 'a duty'), ...(d.ask ? { ask: true } : { min: Math.max(5, need(d.min, 600)) }), days: dayList(d.days) }));
  if (Array.isArray(x.life)) s.life = x.life.slice(0, 8).map((l) => ({ name: str(l.name, 'busy'), days: dayList(l.days), from: need(l.from, 1440), to: need(l.to, 1440) }));
  const seen = new Set();
  s.rules = (Array.isArray(x.rules) ? x.rules : []).slice(0, 9).map((r) => {
    const q = { t: r.t, what: r.what == null ? null : need(r.what, s.kinds.length - 1) };
    for (const k of ['amount', 'gap', 'per', 'gives', 'cap', 'from', 'until', 'to']) if (k !== 'per' || r.t === 'earn') if (k in r) q[k] = r[k] == null ? null : need(r[k]);
    for (const k of ['each', 'free', 'eve', 'rolling', 'keep']) if (k in r) q[k] = !!r[k];
    if ('days' in r) q.days = Array.isArray(r.days) ? dayList(r.days) : ['all', 'school', 'weekend'].includes(r.days) ? r.days : 'all';
    if (r.t === 'limit') { q.per = r.per === 'week' ? 'week' : 'day'; need(q.amount); }
    if (r.t === 'after' || r.t === 'earn') { q.duty = r.duty; if (!s.duties.some((d) => d.id === r.duty)) throw new Error('duty'); }
    if (r.t === 'during') { q.event = str(r.event, 'dinner'); q.usual = [need(r.usual[0], 1440), need(r.usual[1], 1440)]; }
    if (!['limit', 'curfew', 'after', 'sitting', 'earn', 'during', 'ban'].includes(q.t)) throw new Error('rule');
    if (q.t === 'curfew') need(q.from, 1439);
    if (q.t === 'sitting') need(q.amount);
    if (q.t === 'earn') { if (seen.has('earn')) throw new Error('two'); seen.add('earn'); need(q.per); need(q.gives); }
    return q;
  });
  return s;
}

function open(scene) {
  const saved = store.get('sheet.' + scene);
  try { sheet = saved ? tidy(saved) : E.clone(SCENES.find((s) => s.scene === scene)); }
  catch { sheet = E.clone(SCENES.find((s) => s.scene === scene)); }
  store.set('last', scene); fox = lamb = before = null; view = 'week'; who = 'fox'; note = ''; typed = ''; happened = [];
  think();
}
function changed(message) {
  store.set('sheet.' + sheet.scene, sheet);
  before = fox && !fox.stale ? fox : before; note = message || ''; if (message) $('#live').textContent = message;
  think();
}

// ---- the search, in three workers beside the page
let crew = [], turn = 0;
function think() {
  crew.forEach((w) => w.terminate()); crew = [];
  const mine = ++turn; if (fox) fox = { ...fox, stale: true };
  holes = null; gone = null; trouble = null;
  const spawn = (jobs) => {
    const w = new Worker('worker.js', { type: 'module' }); crew.push(w);
    w.onmessage = ({ data }) => { if (mine === turn) arrived(data); };
    w.onerror = () => { if (mine === turn) { trouble = 'the search could not start in this browser'; refresh(); } };
    jobs.forEach((j) => w.postMessage({ sheet, ...j }));
    return w;
  };
  if (!sheet.rules.length) { fox = lamb = null; holes = []; gone = []; render(); return; }
  spawn([{ job: 'fox' }]); const second = spawn([{ job: 'lamb' }]);
  let waiting = 3; const found = [];
  function arrived({ job, result, error }) {
    if (error) { trouble = error; refresh(); return; }
    if (job === 'fox') {
      fox = result; const now = bare(result);
      crew[0].postMessage({ job: 'holes', sheet, now, part: 0, parts: 3 }); crew[0].postMessage({ job: 'missing', sheet, now });
      second.postMessage({ job: 'holes', sheet, now, part: 1, parts: 3 }); spawn([{ job: 'holes', now, part: 2, parts: 3 }]);
    }
    if (job === 'lamb') lamb = result;
    if (job === 'holes') { found.push(...result); if (!--waiting) holes = found; }
    if (job === 'missing') gone = result;
    refresh();
  }
  render();
}
const short = (m) => (u() ? span(m) : !m ? '0' : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ' ' + String(m % 60).padStart(2, '0') : ''}`);
const bare = (m) => Object.fromEntries(Object.entries(m).map(([k, v]) => [k, { minutes: v.minutes, duty: v.duty }]));

// ---- pieces
const u = () => W.unitOf(sheet);
const span = (m) => W.span(m, u());
const pick = (options, value, on, label) => h('select', { 'aria-label': label, onchange: (e) => on(options[e.target.selectedIndex].value) },
  options.map((o) => h('option', { selected: o.value === value }, o.text)));

const LABEL = { what: 'what it is about', amount: 'how much', per: 'per', days: 'on which days', from: 'from', until: 'until', to: 'to', duty: 'which duty', gap: 'how long between', gives: 'how much it earns', cap: 'how much can be saved' };
function noteOf(r, i) {
  const sized = (el, text) => { el.style.width = `${width(text) + 1.15}em`; return el; };
  const piece = (p, n) => typeof p === 'string' ? p + ' '
    : p.add ? [h('ins', {}, p.add.map((q) => piece(q, 1)), h('button.x', { type: 'button', title: 'Take these words out again', 'aria-label': 'Take these words out again', onclick: () => { undo(r, p.id); changed('Taken out again.'); } }, '×')), ' ']
      : [sized(pick(n === 0 ? p.options.map((o) => ({ ...o, text: W.cap(o.text) })) : p.options, p.value, (v) => { r[p.key] = p.list ? [v] : v; if (p.key === 'days') delete r.eve; changed(); }, LABEL[p.key]), (n === 0 ? W.cap : String)(p.options.find((o) => o.value === p.value).text)), ' '];
  return h('li.note', { style: `--tilt:${[-0.7, 0.5, -0.3, 0.8, -0.5][i % 5]}deg` }, svg('', 'magnet m' + (i % 4)),
    h('p', {}, W.sentence(sheet, r).map(piece)),
    h('button.away', { type: 'button', onclick: () => { sheet.rules.splice(i, 1); changed('Rule taken down.'); } }, 'Take down'));
}
const pen = document.createElement('canvas').getContext('2d');
const width = (text) => { pen.font = '100px Hand'; return pen.measureText(text).width / 100; };
function undo(r, id) {
  if (['until', 'amount', 'gap'].includes(id)) r[id] = null;
  if (id === 'from') r.from = r.to = null;
  if (['each', 'eve', 'rolling', 'free'].includes(id)) r[id] = false;
  if (id === 'keep') { r.keep = true; r.cap = null; }
}
function add(rule, message = 'Rule put up.') {
  if (sheet.rules.length >= 9) { note = 'Nine rules are as many as this door holds. Take one down first.'; render(); return; }
  if (rule.t === 'earn' && sheet.rules.some((r) => r.t === 'earn')) { note = 'There is already a rule about earning. Change that one, or take it down first.'; render(); return; }
  sheet.rules.push(rule); typed = ''; changed(message);
}

function row(plan, wide) {
  // Neighbouring steps of the same thing become one bar; one minute of something becomes a pin.
  const bars = [], pins = [];
  for (const p of plan) {
    const key = p.kind >= 0 ? 'k' + p.kind : p.full ? 'd' : p.life === 'asleep' ? 's' : p.life ? 'l' : '';
    const last = bars.at(-1);
    if (last && last.key === key && last.name === p.life) last.len += p.len; else bars.push({ key, t: p.t, len: p.len, p, name: p.life });
    if (p.duty && !p.full) pins.push([p.t, sheet.duties.find((d) => d.id === p.duty).name]);
    else if (p.pause) pins.push([p.t, sheet.scene === 'parking' ? 'once round the block' : 'stands up']);
  }
  const t0 = plan[0].t - (((plan[0].t - 360) % DAY) + DAY) % DAY;
  const at = (t) => ((t - t0) / DAY) * 100;
  const text = (b) => b.key[0] === 'k' ? sheet.kinds[b.p.kind] : b.key === 'd' ? sheet.duties.find((d) => d.id === b.p.duty).name : b.name || '';
  return h('div.bar', {}, bars.filter((b) => b.key).map((b) => h('i.' + b.key, { style: `left:${at(b.t)}%;width:${(b.len / DAY) * 100}%`, title: `${text(b)}, ${W.clock(b.t)} to ${W.clock(b.t + b.len)}` },
    b.len >= (wide ? 90 : 120) ? h('span', {}, b.len >= 180 || !b.key.startsWith('k') ? text(b).replace(/^the /, '') : '') : null)),
    pins.map(([t, name]) => h('b.pin', { style: `left:${at(t)}%`, title: `${W.clock(t)}: one minute, ${name}` })), h('em.mid'));
}
const scale = () => h('div.scale', { 'aria-hidden': 'true' }, [[0, '6:00'], [25, 'noon'], [50, '18:00'], [75, 'midnight'], [100, '6:00']].map(([x, t]) => h('span', { style: `left:${x}%` }, t)));

function week(plan) {
  if (u()) {
    return h('div.month', {}, ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((d) => h('span.dow', {}, d)),
      plan.map((p) => h('span.cell' + (p.kind >= 0 ? '.k' + p.kind : p.life ? '.l' : ''), { title: `${W.DAYS[(p.t / DAY) % 7]}: ${p.kind >= 0 ? sheet.kinds[p.kind] : p.life || 'nothing'}` },
        p.kind >= 0 ? (sheet.scene === 'home' ? 'home' : sheet.kinds[p.kind].replace(/^the /, '')) : p.life ? '' : sheet.scene === 'home' ? 'office' : '–')));
  }
  const per = DAY / plan[0].len;
  return h('div.week', {}, scale(), W.DAYS.map((d, i) => {
    const part = plan.slice(i * per, (i + 1) * per), sum = part.reduce((s, p) => s + p.min, 0);
    return h('div.line', {}, h('span.name', {}, d.slice(0, 3)), row(part), h('span.sum', {}, short(sum)));
  }));
}
function legend() {
  const kinds = sheet.kinds.map((k, i) => h('span', {}, h('i.k' + i), k.replace(/^the /, '')));
  if (u()) return null;
  return h('p.legend', {}, kinds, sheet.duties.some((d) => !d.ask) ? h('span', {}, h('i.d'), 'a duty, done properly') : null, h('span', {}, h('b.pin'), 'one minute of something'), sheet.life.length ? h('span', {}, h('i.l'), sheet.life[0].name) : null, who === 'lamb' ? h('span', {}, h('i.s'), 'asleep') : null);
}

const VIEWS = () => (u() ? ['week', 'go'] : ['week', 'day', 'go', 'night']);
const TITLES = { week: () => (u() ? 'in four weeks' : 'in the week'), day: () => 'in one day and night', go: () => 'in one go', night: () => 'between 22:00 and 6:00' };
function figures() {
  return h('div.figures', { role: 'group', 'aria-label': 'What to look at' }, VIEWS().map((v) => {
    const was = before && !before.stale0 && before[v] && fox[v].minutes !== before[v].minutes ? before[v].minutes : null;
    return h('button.figure', { type: 'button', 'aria-pressed': String(who === 'fox' && view === v), onclick: () => { who = 'fox'; view = v; render(); } },
      was != null ? h('s', {}, span(was)) : null, h('strong', {}, span(fox[v].minutes)), h('span', {}, TITLES[v]()));
  }));
}
const sumLine = (e) => Object.entries(e).filter(([k]) => k !== 'week' || Object.keys(e).length < 3).map(([k, [a, b]]) =>
  h('span.eff', {}, k === 'duty' ? 'duty in the week ' : TITLES[k]() + ' ', h('b', {}, k === 'duty' ? W.span(a) : span(a)), ' → ', h('b', {}, k === 'duty' ? W.span(b) : span(b))));

function foxPanel() {
  const m = fox[view], out = [];
  if (view === 'week') out.push(week(m.plan), legend());
  else {
    const plan = m.plan.slice(m.first, m.last).filter(Boolean);
    if (!m.minutes) out.push(h('p', {}, 'Nothing at all. This one is shut.'));
    else if (u()) out.push(h('p.tale', {}, `${span(m.minutes)} in a row, from ${W.DAYS[(plan[0].t / DAY) % 7]} to ${W.DAYS[(plan.at(-1).t / DAY) % 7]}${sheet.scene === 'home' ? ', weekends included. That long nobody in the office sees the fox.' : '.'}`), week(m.plan.concat(fox.week.plan.slice(m.plan.length))));
    else {
      const rows = []; for (const p of plan) { const d = Math.floor((p.t - 360) / DAY); (rows[d] ||= []).push(p); }
      const lines = W.tell(sheet, plan), long = lines.length > 16;
      out.push(h('div.week', {}, scale(), rows.map((r, d) => h('div.line', {}, h('span.name', {}, W.DAYS[d % 7].slice(0, 3)), row(r, true), h('span.sum'))).filter(Boolean)), legend(),
        h('ol.tale', {}, (long ? lines.slice(0, 15) : lines).map((l) => h('li', {}, h('time', {}, l.when), l.text)), long ? h('li', {}, h('time', {}, '…'), 'And so on.') : null));
    }
  }
  return out;
}
function lambPanel() {
  const out = [];
  if (!lamb) return h('p.wait', {}, 'The lamb is getting ready …');
  out.push(h('p', {}, u() ? 'The lamb reads every unclear word against itself.' : `The lamb sleeps from ${W.clock(sheet.sleep[0])} to ${W.clock(sheet.sleep[1])}, does each duty properly, and reads every unclear word against itself.`));
  if (lamb.punished.length) out.push(punishedCard());
  out.push(lamb.week.minutes ? week(lamb.week.plan) : h('p', {}, 'It gets nothing at all.'), legend());
  return out;
}
function punishedCard() {
  const names = lamb.punished.map((p) => W.DAYS[p.day]), first = lamb.punished[0];
  const free = lamb.punished.find((p) => p.free != null), rule = free && sheet.rules[free.free];
  const list = names.length === 7 ? 'any day' : names.slice(0, -1).join(', ') + (names.length > 1 ? ' and ' : '') + names.at(-1);
  return h('div.sad', {}, h('p', {}, h('strong', {}, `The lamb gets nothing on ${list}. `),
    free ? `There is no ${sheet.duties.find((d) => d.id === rule.duty).name} then, so “only after” never comes true, however good one is.`
      : first.rules.length ? ['It would without this rule: ', h('q', {}, W.plain(sheet, sheet.rules[first.rules[0]]))] : 'No single rule does it; they do it together.'),
    free ? h('button.mend', { type: 'button', onclick: () => { rule.free = true; changed('The lamb is let in.'); } }, 'Add: on days without any, it counts as done') : null);
}

function holesPanel() {
  if (trouble) return h('p.sad', {}, /too many/.test(trouble) ? 'These rules together are more than the fox can work through. Use full quarter hours, or take one down.' : `The fox stumbled: ${trouble}. Take the last change back.`);
  if (!holes) return h('p.wait', {}, h('span.dots'), 'The fox is trying what each missing word is worth. With rewards on the sheet this takes some seconds.');
  const weight = (x) => Object.entries(x.effect).reduce((s, [k, [a, b]]) => s + (k === 'duty' ? 1 : a - b), 0);
  const live = holes.filter((x) => Object.keys(x.effect).length).sort((a, b) => a.behind - b.behind || weight(b) - weight(a));
  const card = (x) => {
    const g = W.gap(sheet, x), p = E.points(sheet).find((q) => q.id === x.id && q.rule === x.rule);
    return h('li.hole' + (x.behind ? '.behind' : ''), {}, h('p.say', {}, svg(FOX, 'mini'), h('span', {}, h('q.words', {}, g.quote), ' ', g.fox)),
      h('div.fix', {}, h('button.mend', { type: 'button', onclick: () => { p.close(sheet); changed('Words added: ' + g.mend.replace('… ', '')); } }, (g.mend.startsWith('Say') ? '' : 'Add: ') + g.mend.replace('… ', '')),
        h('span.effs', {}, x.behind ? h('span.eff', {}, 'worth nothing to him yet; it opens once the others are closed') : sumLine(x.effect))));
  };
  const more = (gone || []).map((x) => h('li.hole.new', {}, h('p.say', {}, h('span', {}, 'You have no rule like this: ', h('q', {}, W.plain(sheet, x.rule)))),
    h('div.fix', {}, h('button.mend', { type: 'button', onclick: () => add(x.rule) }, 'Put it up'), h('span.effs', {}, sumLine(x.effect)))));
  return [h('h2', {}, live.length ? 'How he does it' : 'He found no gap in the words'),
    live.length ? h('p.lead', {}, 'Each line is a word that says less than you meant. The numbers are what closing it alone would change.')
      : h('p.lead', {}, 'What he gets now is what your words plainly say. If it is still too much, change a number.'),
    h('ul.holes', {}, live.map(card), more)];
}

function life() {
  const change = () => { store.set('sheet.' + sheet.scene, sheet); };
  const time = (v, on, label) => h('input', { type: 'time', 'aria-label': label, value: String(Math.floor((v % DAY) / 60)).padStart(2, '0') + ':' + String(v % 60).padStart(2, '0'), onchange: (e) => { if (!e.target.value) return; const [a, b] = e.target.value.split(':'); on(Math.round((+a * 60 + +b) / 5) * 5 % DAY); changed(); } });
  const text = (v, on, label) => h('input', { type: 'text', maxlength: 40, 'aria-label': label, value: v, onchange: (e) => { if (e.target.value.trim()) { on(e.target.value.trim()); changed(); } else e.target.value = v; } });
  const dayset = (o) => h('span.days', {}, W.DAYS.map((d, i) => h('label', { title: d }, h('input', { type: 'checkbox', checked: E.hasDay(o.days, i), 'aria-label': d, onchange: (e) => { const now = [0, 1, 2, 3, 4, 5, 6].filter((x) => E.hasDay(o.days, x)); o.days = e.target.checked ? [...now, i].sort() : now.filter((x) => x !== i); changed(); } }), h('span', {}, d[0]))));
  const usedDuty = (id) => sheet.rules.some((r) => r.duty === id), nights = !!u();
  return h('details.life', { open: life.open, ontoggle: (e) => { life.open = e.target.open; } }, h('summary', {}, 'The ordinary week behind these rules'),
    h('p', {}, 'The fox and the lamb live in this week. Nobody can be in two places, so the fox goes to school or work too.'),
    h('div.fields', {}, h('label', {}, 'The rules are about ', text(sheet.noun, (v) => { if (sheet.blank && sheet.kinds.length === 1) sheet.kinds = [v]; sheet.noun = v; }, 'What the rules are about')),
      h('div', {}, 'which means ', sheet.kinds.map((k, i) => text(k, (v) => { sheet.kinds[i] = v; }, 'Kind ' + (i + 1))), sheet.kinds.length < 4 ? h('button', { type: 'button', onclick: () => { sheet.kinds.push('something else'); changed(); } }, 'one more') : null),
      nights ? null : h('div', {}, 'The lamb sleeps from ', time(sheet.sleep[0], (v) => { sheet.sleep[0] = v; }, 'Asleep from'), ' to ', time(sheet.sleep[1], (v) => { sheet.sleep[1] = v; }, 'Asleep until')),
      nights ? null : sheet.life.map((l, i) => h('div', {}, text(l.name, (v) => { l.name = v; }, 'Name'), ' from ', time(l.from, (v) => { l.from = Math.min(v, l.to - 5); }, 'From'), ' to ', time(l.to, (v) => { l.to = Math.max(v, l.from + 5); }, 'To'), dayset(l), h('button', { type: 'button', onclick: () => { sheet.life.splice(i, 1); changed(); } }, 'remove'))),
      nights ? null : sheet.duties.filter((d) => !d.ask).map((d) => h('div', {}, 'Duty: ', text(d.name, (v) => { d.name = v; }, 'Name of the duty'), ' takes ', pick([15, 30, 45, 60, 90, 120].concat([15, 30, 45, 60, 90, 120].includes(d.min) ? [] : [d.min]).map((m) => ({ value: m, text: W.span(m) })), d.min, (v) => { d.min = v; changed(); }, 'How long'), dayset(d), usedDuty(d.id) ? null : h('button', { type: 'button', onclick: () => { sheet.duties = sheet.duties.filter((x) => x !== d); changed(); } }, 'remove'))),
      nights ? null : h('div', {}, sheet.life.length < 6 ? h('button', { type: 'button', onclick: () => { sheet.life.push({ name: 'football', days: [2], from: 16 * 60, to: 18 * 60 }); changed(); } }, 'Add a fixed time') : null, ' ',
        sheet.duties.length < 5 ? h('button', { type: 'button', onclick: () => { let n = 1; while (sheet.duties.some((d) => d.id === 'n' + n)) n++; sheet.duties.push({ id: 'n' + n, name: 'tidying up', min: 30, days: 'all' }); changed(); } }, 'Add a duty') : null)),
    h('button', { type: 'button', onclick: () => { const s = sheet.scene; store.set('sheet.' + s, null); open(s); } }, 'Start this sheet again as it was'));
}

function rulesPart() {
  const submit = (e) => { e.preventDefault(); typed = e.target.elements.rule.value; const r = W.read(typed, sheet); if (r.rule) add(r.rule); else { note = r.why; render(); $('#rule').focus(); } };
  const example = u() ? (sheet.scene === 'home' ? 'at most 3 days in a row from home' : 'Kim at most 2 nights in a row') : { screens: 'no phone after 9 pm on school days', noise: 'no drums after 8 pm until 9 am', me: 'no phone after 22:30', parking: 'no parking after 18:00' }[sheet.scene] || `${sheet.noun} at most half an hour a day`;
  const door = h('section.door', { 'aria-label': 'The rules' },
    h('div.scenes', { role: 'group', 'aria-label': 'Choose a sheet' }, SCENES.map((s) => h('button', { type: 'button', 'aria-pressed': String(s.scene === sheet.scene), onclick: () => open(s.scene) }, s.title))),
    h('p.about', {}, sheet.about),
    sheet.blank && !sheet.rules.length ? h('p.about', {}, 'It is about ', h('input#thing', { type: 'text', maxlength: 40, value: sheet.noun, 'aria-label': 'What the rules are about', onchange: (e) => { const v = e.target.value.trim(); if (v) { sheet.noun = v; sheet.kinds = [v]; changed(); } } }), ' (type any word)') : null,
    h('ul.notes', {}, sheet.rules.map(noteOf), sheet.day ? h('li.note.small', {}, h('p', {}, h('ins', {}, W.dayNote(sheet), h('button.x', { type: 'button', 'aria-label': 'Take these words out again', onclick: () => { sheet.day = 0; changed('Taken out again.'); } }, '×')))) : null),
    h('form.write', { onsubmit: submit }, h('label', { for: 'rule' }, 'Write a rule the way you would say it'),
      h('div', {}, h('input#rule', { name: 'rule', type: 'text', autocomplete: 'off', maxlength: 160, value: typed, placeholder: example }), h('button', { type: 'submit' }, 'Put it up'))),
    h('p.why', { role: 'status' }, note),
    h('div.shapes', { role: 'group', 'aria-label': 'Kinds of rule' }, h('span', {}, 'or pick a kind:'), W.shapes(sheet).map(([t, r]) => h('button', { type: 'button', onclick: () => add(E.clone(r)) }, t))),
    life(), peek());
  return h('div.two', {}, door, side());
}
const peek = () => h('button.peek', { type: 'button', hidden: !(fox && sheet.rules.length), onclick: () => $('.week-side').scrollIntoView() }, ...(fox ? [svg(FOX, 'mini'), h('b', {}, short(fox.week.minutes)), svg(LAMB, 'mini'), h('b.l', {}, lamb ? short(lamb.week.minutes) : '…'), h('span', {}, 'see how ↓')] : []));
function side() {
  const right = h('section.week-side', { 'aria-label': 'What the rules allow' });
  if (!sheet.rules.length) right.append(h('div.empty', {}, svg(FOX, 'big'), h('p', {}, 'The door is empty, so everything is allowed. Put up a rule and see what is left of it.')));
  else if (!fox && !trouble) right.append(h('p.wait', {}, h('span.dots'), 'The fox is reading …'));
  else {
    const f = fox && h('div.versus' + (fox.stale ? '.stale' : ''), {},
      h('button.beast', { type: 'button', 'aria-pressed': String(who === 'fox'), onclick: () => { who = 'fox'; render(); } }, svg(FOX, 'face'), h('span', {}, 'The fox gets ', h('strong', {}, span(fox.week.minutes)))),
      h('button.beast.lamb', { type: 'button', 'aria-pressed': String(who === 'lamb'), onclick: () => { who = 'lamb'; render(); } }, svg(LAMB, 'face'), h('span', {}, 'The lamb gets ', h('strong', {}, lamb ? span(lamb.week.minutes) : '…'), lamb?.punished.length && !u() ? h('em', {}, `nothing on ${lamb.punished.length} ${lamb.punished.length === 1 ? 'day' : 'days'}`) : null)));
    right.append(h('p.claim', {}, `The same words, kept to the letter, ${u() ? 'over four weeks' : 'over one week'}. The fox uses every gap in them; the lamb takes every doubt against itself.`));
    if (f) right.append(f, ...(who === 'fox' ? [figures()] : []), h('div.panel' + (fox.stale ? '.stale' : ''), {}, who === 'fox' ? foxPanel() : lambPanel()));
    right.append(h('div.found', {}, holesPanel()));
  }
  return right;
}

// ---- the referee
function refereePart() {
  const nights = !!u(), g = 5, box = h('section.referee', {});
  const marks = [...sheet.kinds.map((k, i) => ({ text: k, kind: i })), ...sheet.duties.filter((d) => !d.ask).map((d) => ({ text: d.name, duty: d.id })), ...sheet.duties.filter((d) => d.ask).map((d) => ({ text: d.name, duty: d.id }))];
  box.append(h('h2', {}, 'Was that allowed?'), h('p.lead', {}, nights ? 'Tick what happened in the last four weeks. The sheet answers, not you.' : 'Write down what happened between one morning and the next. The sheet answers, not you.'));
  if (!sheet.rules.length) { box.append(h('p', {}, 'There is no rule on this sheet yet. Put one up first.')); return box; }
  let line, t0;
  if (nights) {
    if (happened.length !== 28) happened = Array(28).fill(-1);
    t0 = 0; line = happened.map((k) => ({ kind: k }));
    box.append(h('div.month', {}, ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((d) => h('span.dow', {}, d)), happened.map((k, i) => {
      const off = sheet.life.some((l) => l.days.includes(i % 7));
      return h('button.cell' + (k >= 0 ? '.k' + k : off ? '.l' : ''), { type: 'button', disabled: off, 'data-i': i, 'aria-label': `Week ${Math.floor(i / 7) + 1}, ${W.DAYS[i % 7]}: ${k >= 0 ? sheet.kinds[k] : 'nothing'}`, onclick: () => { happened[i] = k + 1 >= sheet.kinds.length ? -1 : k + 1; render(); $(`[data-i="${i}"]`).focus(); } }, k >= 0 ? (sheet.scene === 'home' ? 'home' : sheet.kinds[k]) : off ? '' : '–');
    })), h('p.hint', {}, 'Press a day again to change it.'));
  } else {
    t0 = happenedDay * DAY + 360; line = Array.from({ length: DAY / g }, () => ({ kind: -1 }));
    for (const e of happened) {
      let a = e.from < 360 ? e.from + DAY : e.from, b = e.to <= 360 ? e.to + DAY : e.to; if (b <= a) b = a + g;
      for (let t = a; t < b; t += g) if (line[(t - 360) / g]) line[(t - 360) / g] = marks[e.mark].kind != null ? { kind: marks[e.mark].kind } : { kind: -1, duty: marks[e.mark].duty };
    }
    const plan = line.map((l, i) => ({ t: t0 + i * g, len: g, min: 0, kind: l.kind, duty: l.duty, full: !!l.duty, life: null }));
    const submit = (e) => {
      e.preventDefault(); const f = e.target.elements, m = (v) => { const [a, b] = v.split(':'); return (Math.round((+a * 60 + +b) / g) * g) % DAY; };
      if (!f.a.value || !f.b.value) { note = 'Give a time from and a time to.'; render(); return; }
      const from = m(f.a.value), to = m(f.b.value);
      if ((from < 360 ? from + DAY : from) >= (to <= 360 ? to + DAY : to)) { note = 'The end lies before the beginning. This day runs from 6:00 to 6:00 the next morning.'; render(); return; }
      note = ''; happened.push({ mark: f.m.selectedIndex, from, to }); happened.sort((x, y) => (x.from < 360) - (y.from < 360) || x.from - y.from); render(); $('#a').focus();
    };
    box.append(h('div.dayline', {}, 'It was a ', pick(W.DAYS.map((text, value) => ({ text, value })), happenedDay, (v) => { happenedDay = v; render(); }, 'Day of the week'), '.'),
      h('div.week', {}, scale(), h('div.line', {}, h('span.name', {}, W.DAYS[happenedDay].slice(0, 3)), row(plan, true), h('span.sum'))),
      h('ul.entries', {}, happened.map((e, i) => h('li', {}, h('time', {}, `${W.clock(e.from)} to ${W.clock(e.to)}`), marks[e.mark].text, h('button', { type: 'button', 'aria-label': 'Remove this line', onclick: () => { happened.splice(i, 1); render(); } }, 'remove')))),
      h('form.entry', { onsubmit: submit }, h('label', {}, 'from ', h('input#a', { name: 'a', type: 'time', value: '20:00' })), h('label', {}, ' to ', h('input', { name: 'b', type: 'time', value: '21:00' })), h('label', {}, ' ', h('select', { name: 'm', 'aria-label': 'What' }, marks.map((m) => h('option', {}, m.text)))), h('button', { type: 'submit' }, 'Write it down')),
      h('p.why', { role: 'status' }, note));
    if (!happened.length) { box.append(h('p.hint', {}, 'Nothing written down yet. ', h('button', { type: 'button', onclick: () => { happened = [...sheet.duties.filter((d) => !d.ask).slice(0, 1).map((d) => ({ mark: sheet.kinds.length, from: 1290, to: 1295 })), { mark: 0, from: 1320, to: 120 }]; render(); } }, 'Try an example: 22:00 to 2:00'))); return box; }
  }
  if (nights && happened.every((k) => k < 0)) return box;
  const result = E.judge(sheet, line, t0, g === 5 && !nights ? 5 : DAY);
  const worst = result.some((r) => r.verdict === 'broken') ? 'broken' : result.some((r) => r.verdict === 'depends') ? 'depends' : 'allowed';
  box.append(h('div.verdict.' + worst, { role: 'status' }, svg(worst === 'depends' ? FOX : worst === 'allowed' ? LAMB : '', 'face'),
    h('p', {}, { broken: 'No. However one reads the words, this breaks them.', depends: 'The sheet does not say. The fox is not lying, and neither are you.', allowed: 'Yes. However one reads the words, this keeps them.' }[worst])),
    h('ul.rulings', {}, result.map((r, i) => {
      const when = r.at == null ? '' : nights ? `from ${W.DAYS[(r.at / DAY) % 7]} of week ${Math.floor(r.at / DAY / 7) + 1}` : `from ${W.clock(r.at)}`;
      return h('li.' + r.verdict, {}, h('p', {}, h('q', {}, W.plain(sheet, sheet.rules[i])), ' ', h('strong', {}, { broken: `Broken ${when}.`, depends: `Kept or broken ${when}, depending on the words.`, allowed: 'Kept.' }[r.verdict])),
        r.on ? r.on.map((id) => { const x = { id, rule: id === 'day' ? -1 : i }, w = W.gap(sheet, x), p = E.points(sheet).find((q) => q.id === id && q.rule === x.rule);
          return h('p.on', {}, h('q.words', {}, w.quote), ' ', w.fox, ' ', h('button.mend', { type: 'button', onclick: () => { p.close(sheet); changed('Settled from now on.'); } }, 'From now on: ' + W.uncap(w.mend.replace('… ', '')))); }) : null);
    })), nights ? '' : h('p.hint', {}, 'A single day cannot show what was used up earlier in the week or earned before it. A duty that may have been done on an earlier day counts as unclear.'));
  return box;
}

// ---- the paper
function paperPart() {
  const open = E.points(sheet), link = location.href.split('#')[0] + '#' + encode(sheet);
  const lines = sheet.rules.map((r) => W.plain(sheet, r)); if (sheet.day) lines.push(W.dayNote(sheet));
  const left = holes ? holes.filter((x) => Object.keys(x.effect).length && !x.behind).map((x) => W.gap(sheet, x)) : [];
  const said = h('span', { role: 'status' });
  const copy = (text, done) => navigator.clipboard.writeText(text).then(() => { said.textContent = done; }, () => { said.textContent = 'The browser did not allow copying. Mark the text and copy it by hand.'; });
  return h('div.paperside', {}, h('article.paper', {}, h('h2', {}, W.cap(sheet.noun)), lines.length ? h('ol', {}, lines.map((l) => h('li', {}, l))) : h('p', {}, 'No rules yet.'),
    fox && lines.length && !fox.stale && lamb ? h('p.foot', {}, `Kept to the letter, these words allow at most ${span(fox.week.minutes)} ${u() ? 'in four weeks' : 'in a week'}, and leave at least ${span(lamb.week.minutes)} to somebody who does everything properly.`) : null,
    left.length ? h('p.foot', {}, 'Still open: ', left.map((g) => `“${g.quote}”`).join(', ') + '.') : null, h('p.sign', {}, 'Agreed by'), h('div.lines', {}, h('span'), h('span'))),
    h('div.actions', {}, h('button', { type: 'button', onclick: () => window.print() }, 'Print it for the fridge'), h('button', { type: 'button', onclick: () => copy(lines.map((l, i) => `${i + 1}. ${l}`).join('\n'), 'Copied. Paste it into the family chat.') }, 'Copy the rules'), h('button', { type: 'button', onclick: () => copy(link, 'Link copied. The whole sheet is inside the link itself.') }, 'Copy a link to this sheet'), said,
      h('p.hint', {}, 'Give the link to the person the rules are for. They can look for gaps too, and send back a better sheet. The part after the # is the sheet; a browser does not send it to the server. Whoever has the link can read the rules.')));
}

function tricksPart() {
  return h('section.tricks', {}, h('h2', {}, 'Where else it happens'), h('p.lead', {}, 'The fox does not do anything new. Lawyers, programmers and machines meet the same gaps, and close them with a few words.'),
    TRICKS.map((t) => h('article', {}, h('h3', {}, t.title), h('p', {}, t.text), h('p.src', {}, 'Source: ', h('a', { href: t.url, rel: 'noreferrer noopener', target: '_blank' }, t.source)))),
    h('article', {}, h('h3', {}, 'What you have been doing here'), h('p', {}, 'Programmers call it writing a specification and checking it. The fox does not guess: he goes through every week your words allow, in steps of half an hour or less, and keeps the best. So when he finds nothing better, there is nothing better in those steps. The lamb is the other half of the craft: a rule must stop the wrong thing, and must also let the right thing happen.'),
      h('p', {}, 'His limits: he plans in steps of up to 30 minutes, so the true worst can be some minutes worse. He saves up at most five hours of earned time. And he knows only gaps about time, days, duties and names; he cannot see that a rule is unkind.')));
}

// Results arrive while somebody may be typing or choosing: touch only what shows results.
function refresh() {
  if (part === 'rules' && $('.week-side')) { $('.week-side').replaceWith(side()); $('.peek').replaceWith(peek()); }
  else if (part === 'paper') render();
}

function render() {
  const focus = document.activeElement?.id, at = document.activeElement?.selectionStart;
  if ($('#rule') && part === 'rules') typed = document.activeElement?.id === 'rule' && typed !== '' ? $('#rule').value : typed;
  $('#tabs').replaceChildren(...PARTS.map(([id, t]) => h('button', { type: 'button', 'aria-current': part === id ? 'page' : null, onclick: () => { part = id; note = ''; render(); window.scrollTo(0, 0); } }, t)));
  $('#main').replaceChildren({ rules: rulesPart, referee: refereePart, paper: paperPart, tricks: tricksPart }[part]());
  document.body.dataset.part = part;
  if (focus && $('#' + focus)) { $('#' + focus).focus({ preventScroll: true }); if (focus === 'rule' && at != null) $('#rule').setSelectionRange(at, at); }
}

function start() {
  const hash = location.hash.slice(1);
  if (hash) {
    history.replaceState(null, '', location.pathname);
    try { sheet = tidy(decode(hash)); store.set('last', sheet.scene); fox = lamb = null; before = null; note = 'This sheet came with the link. It is kept once you change something.'; part = 'rules'; think(); return; }
    catch { open(store.get('last') || 'screens'); note = 'The link is damaged, so here is your own sheet. Ask for the link again.'; render(); return; }
  }
  open(SCENES.some((s) => s.scene === store.get('last')) ? store.get('last') : 'screens');
}
addEventListener('hashchange', start);
document.fonts.load('25px Hand').finally(start);
