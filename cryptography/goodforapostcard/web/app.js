import { PLAIN, seal, clean, letters, mixedTable, swapTable, crowdTable, junkSigns, columnOrder, keepsGaps, EXTRA, NAMES, GAP } from './engine/lock.js';
import { howMuch } from './engine/reader.js';
import { face, pad as drawPad, BUILT_IN } from './signs.js';
import { h, showPage, bench } from './bench.js';
import { OTHERS, OPENINGS } from './others.js';

const $main = document.getElementById('main'), $print = document.getElementById('print');
const dice = () => crypto.getRandomValues(new Uint32Array(1))[0] / 4294967296;
const roll = n => { const max = 4294967296 - 4294967296 % n, a = new Uint32Array(1); do crypto.getRandomValues(a); while (a[0] >= max); return a[0] % n; };
const shuffled = n => { const a = [...Array(n).keys()]; for (let i = n - 1; i > 0; i--) { const j = roll(i + 1); [a[i], a[j]] = [a[j], a[i]]; } return a; };
const randomWord = n => Array.from({ length: n }, () => String.fromCharCode(97 + roll(26))).join('');

// ---- what is kept: signs and rules, never the text
const FIRST = { alphabet: 'own', n: 3, word: 'butterfly', table: null, run: false, crowd: 0, junk: 'none', keyword: '', order: 'none', orderWord: 'garden', orderN: 3, names: '' };
let ui, signs, text = 'I like Jonas from the swimming pool, but nobody is allowed to know. On Friday he gave me half of his sandwich and asked if I would come to the lake. I said maybe. I have been thinking about that sandwich for three days.';
const store = { get: k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private window: signs last until it is closed */ } } };
function load() { ui = { ...FIRST, ...store.get('rules') }; ui.table ||= mixedTable(dice); signs = store.get('signs') || { perm: shuffled(BUILT_IN), drawn: {} }; save(); }
function save() { store.set('rules', ui); store.set('signs', signs); }
load();
document.getElementById('forget').onclick = () => { try { localStorage.clear(); } catch { /* nothing was kept */ } load(); route(); };

const rulesOf = u => ({ ...PLAIN,
  signs: u.alphabet === 'own' ? 'own' : 'latin',
  swap: { shift: { kind: 'shift', n: u.n }, mirror: { kind: 'mirror' }, word: { kind: 'word', word: u.word }, mixed: { kind: 'mixed', table: u.table } }[u.alphabet] || { kind: 'none' },
  gaps: u.run ? 'drop' : 'keep', crowd: u.crowd, junk: u.junk === 'signs' ? { kind: 'signs' } : u.junk === 'every' ? { kind: 'every', n: 3 } : { kind: 'none' },
  keyword: u.keyword, order: { none: { kind: 'none' }, back: { kind: 'back' }, wordsback: { kind: 'wordsback' }, fence: { kind: 'fence', n: u.orderN }, columns: { kind: 'columns', word: u.orderWord } }[u.order],
  names: u.names.split(/[,;\n]+/).map(letters).filter(Boolean).slice(0, 6) });
const myFace = x => ui.alphabet !== 'own' && x < 26 ? { ch: String.fromCharCode(65 + x) } : signs.drawn[x] ? { d: signs.drawn[x] } : { n: signs.perm[x] };
// The number of one of my own signs would betray its letter, so a page that leaves my hands is numbered anew.
function outward(page, latin) {
  const m = new Map(); let k = 0; const p = page.map(x => { if (x < 0 || (latin && x < 26)) return x; if (!m.has(x)) m.set(x, (latin ? 26 : 0) + k++); return m.get(x); });
  return { page: p, latin, faces: Object.fromEntries([...m].map(([x, y]) => [y, myFace(x)])), back: new Map([...m].map(([x, y]) => [y, x])) };
}

// ---- Aunt Odile
const jobs = new Map(); let nextId = 1;
const hire = () => { const w = new Worker('worker.js', { type: 'module' }); w.onmessage = ({ data: m }) => { const j = jobs.get(m.id); if (!j) return; if (m.event) j.tell?.(m.event); if (m.step) j.tell?.(m.step); if ('done' in m) { jobs.delete(m.id); j.ok(m.done); } if (m.error) { jobs.delete(m.id); j.no(new Error(m.error)); } }; w.onerror = () => { for (const [i, j] of jobs) { if (j.w === w) { jobs.delete(i); j.no(new Error('Aunt Odile could not start. Reload the page.')); } } }; return w; };
let staff = [];
const ask = (who, msg, tell) => new Promise((ok, no) => { const w = staff[who] ||= hire(), id = nextId++; jobs.set(id, { ok, no, tell, w }); w.postMessage({ id, ...msg }); });
const sendHome = () => { staff.forEach(w => w.terminate()); staff = []; jobs.clear(); }; // stops all work at once

const INTURN = ['plain', 'shift', 'dictswap', 'dictkey', 'repeat', 'swap'];
async function letHerRead(box, given, faceOf, then) {
  sendHome(); const shown = showPage(given.page, faceOf), notes = h('div', { class: 'odile', 'aria-live': 'polite' });
  box.replaceChildren(shown.el, notes); const says = (t, c = 'says') => { notes.append(h('p', { class: c }, t)); while (notes.children.length > 6) notes.firstChild.remove(); };
  says('Aunt Odile puts on her glasses ...');
  let r; try { r = await ask(0, { kind: 'read', page: given.page, latin: given.latin }, e => { if (e.kind === 'note') { says(e.text); if (e.mark != null) shown.light(e.mark); } else { shown.light(null); shown.byMap(e.map); } }); }
  catch (e) { says(e.message, 'err'); return; }
  shown.light(null); shown.byMap({});
  if (r.read) {
    if (r.map) shown.byMap(r.map); else { const t = r.text.replace(/[^a-z]/g, ''); if (INTURN.includes(r.how) && t.length === given.page.filter(x => x >= 0).length && !['back', 'wordsback'].includes(r.extra)) shown.inTurn(t); }
    notes.append(h('p', { class: 'reading' }, r.text));
  }
  then(r, notes);
}
const secs = ms => ms < 950 ? 'less than a second' : ms < 1950 ? 'a second' : Math.round(ms / 1000) + ' seconds';

// ---- 1. Your writing
const LENGTHS = [25, 50, 100, 200, 400, 800], THINGS = ['a luggage tag', 'a slip of paper', 'a note on the fridge', 'a postcard', 'a page of a letter', 'an evening in a diary'];
let sealed = null, flash = null;
function write() {
  const left = h('div'), right = h('div');
  $main.replaceChildren(h('div', { class: 'two' }, left, right));
  const area = h('textarea', { id: 'text', spellcheck: 'false', maxlength: '4000', oninput: () => { text = area.value; page(); } }); area.value = text;
  const moves = h('ul', { class: 'moves' });
  left.append(h('section', { class: 'sheet' }, h('h1', {}, 'Write something Aunt Odile must not read.'),
    h('p', {}, 'Aunt Odile reads everything that is left on the kitchen table. Invent a secret writing. She sees only the page, never your rules. Then you see how she got in, and how much you may write before she does.'),
    h('label', { class: 'small', for: 'text' }, 'Your text, in English'), area),
    h('section', { class: 'sheet' }, h('h2', {}, 'How will you hide it?'), moves));
  const change = (k, v) => { ui[k] = v; if (k === 'order' && v === 'wordsback') ui.run = false; if (k === 'run' && v && ui.order === 'wordsback') ui.order = 'back'; save(); draw(); page(); };
  const pickOne = (k, v, label, ...more) => h('li', { class: flash === k + v ? 'new' : null }, h('label', { class: 'pick' }, h('input', { type: 'radio', name: k, checked: ui[k] === v, onchange: () => change(k, v) }), h('span', {}, label)), ui[k] === v && more.length ? h('div', { class: 'more' }, more) : null);
  const tick = (k, on, off, label, ...more) => { const is = ui[k] !== off; return h('li', { class: flash === k ? 'new' : null }, h('label', { class: 'pick' }, h('input', { type: 'checkbox', checked: is, onchange: e => change(k, e.target.checked ? on : off) }), h('span', {}, label)), is && more.length ? h('div', { class: 'more' }, more) : null); };
  const word = (k, label, max = 24) => { const i = h('input', { type: 'text', 'aria-label': label, maxlength: max, size: 16, autocomplete: 'off', onchange: () => page(), oninput: () => { ui[k] = i.value; save(); page(); } }); i.value = ui[k]; return i; };
  const num = (k, a, b, label) => { const i = h('input', { type: 'number', min: a, max: b, 'aria-label': label, oninput: () => { const v = Math.round(+i.value); if (v >= a && v <= b) { ui[k] = v; save(); page(); } } }); i.value = ui[k]; return i; };
  function draw() {
    const crowd = h('input', { type: 'range', min: 4, max: 24, 'aria-label': 'extra signs', oninput: () => { ui.crowd = +crowd.value; crowd.nextSibling.textContent = ui.crowd + ' extra signs'; save(); page(); } }); crowd.value = ui.crowd || 8;
    const focus = document.activeElement?.name;
    moves.replaceChildren(
      pickOne('alphabet', 'own', 'My own signs, one for each letter', h('button', { onclick: signsSheet }, 'See and draw my signs')),
      pickOne('alphabet', 'shift', 'Ordinary letters, each moved along', num('n', 1, 25, 'places to move'), 'places in the alphabet'),
      pickOne('alphabet', 'word', 'Ordinary letters, the alphabet begins with a word', word('word', 'word in front of the alphabet')),
      pickOne('alphabet', 'mixed', 'Ordinary letters, mixed up at random', h('button', { onclick: () => change('table', mixedTable(dice)) }, 'Mix again')),
      pickOne('alphabet', 'plain', 'Ordinary letters as they are'),
      h('li', { style: 'border:0;padding:12px 0 2px' }, h('b', {}, 'And make it harder')),
      tick('run', true, false, 'Run the words together, no gaps'),
      tick('crowd', 8, 0, 'Several signs for the common letters', crowd, h('span', {}, ui.crowd + ' extra signs')),
      tick('junk', 'signs', 'none', 'Put rubbish in between', h('select', { 'aria-label': 'kind of rubbish', onchange: e => change('junk', e.target.value) }, h('option', { value: 'signs', selected: ui.junk === 'signs' }, 'four signs that mean nothing, now and then'), h('option', { value: 'every', selected: ui.junk === 'every' }, 'every third sign is rubbish'))),
      tick('keyword', 'pepper', '', 'A keyword that runs along under the text', word('keyword', 'keyword'), h('button', { onclick: () => change('keyword', randomWord(9)) }, 'Nine random letters')),
      tick('order', 'back', 'none', 'Write in another order', h('select', { 'aria-label': 'order', onchange: e => change('order', e.target.value) }, [['back', 'everything backwards'], ['wordsback', 'each word backwards (needs the gaps)'], ['fence', 'in a zigzag of rows'], ['columns', 'in columns under a word']].map(([v, t]) => h('option', { value: v, selected: ui.order === v }, t))), ui.order === 'fence' ? num('orderN', 2, 12, 'rows') : ui.order === 'columns' ? word('orderWord', 'word above the columns', 16) : null),
      tick('names', 'Jonas', '', 'One single sign for a whole name or place', word('names', 'up to six names, with commas between', 80), h('span', { class: 'small' }, 'up to six, with commas')));
    flash = null; if (focus) moves.querySelector(`[name=${focus}]:checked`)?.focus();
  }
  function page() {
    sendHome(); const rules = rulesOf(ui), n = letters(text).length; sealed = null;
    if (!n) { right.replaceChildren(h('section', { class: 'sheet' }, h('h2', {}, 'The page'), h('p', {}, 'Write a sentence on the left, and it appears here in your secret writing.'))); return; }
    const p = seal(text, rules, dice); sealed = { page: p, rules, ui: { ...ui } };
    const box = h('div', {}, showPage(p, myFace).el), after = h('div');
    const go = h('button', { class: 'main', onclick: async () => {
      go.disabled = true; go.textContent = 'She is reading ...'; after.replaceChildren(); const mine = sealed, out = outward(p, rules.signs === 'latin');
      await letHerRead(box, out, x => out.faces[x] || myFace(x), (r, notes) => { if (sealed === mine) verdict(r, notes, after, mine); }); go.disabled = false; go.textContent = 'Leave it on the table again';
    } }, 'Leave it on the kitchen table');
    right.replaceChildren(h('section', { class: 'sheet' }, h('h2', {}, 'The page, as anybody sees it'), box, h('div', { class: 'row' }, go), after), more());
  }
  function more() {
    const link = h('div'), sheet = h('details', { class: 'sheet' }, h('summary', {}, 'Use it: the sheet for you and a friend'));
    sheet.ontoggle = () => { if (sheet.open && sealed) sheet.replaceChildren(sheet.firstChild, keySheet(), h('div', { class: 'row' }, h('button', { onclick: () => { $print.replaceChildren(keySheet(), h('hr'), keySheet()); window.print(); $print.replaceChildren(); } }, 'Print it twice'), h('button', { onclick: () => {
      const out = outward(sealed.page, sealed.rules.signs === 'latin'), a = location.origin + location.pathname + '#page=' + pack(out);
      const i = h('input', { type: 'text', readonly: true, 'aria-label': 'link', style: 'width:100%', onfocus: () => i.select() }); i.value = a;
      link.replaceChildren(h('p', {}, 'This link holds the page itself and not your rules. Send it to a friend who thinks they can read it.'), i, h('div', { class: 'row' }, h('button', { onclick: async e => { try { await navigator.clipboard.writeText(a); e.target.textContent = 'Copied'; } catch { i.focus(); } } }, 'Copy'), h('a', { href: a, target: '_blank', rel: 'noopener' }, 'Look at it')));
    } }, 'Dare a friend to read this page')), link); };
    return sheet;
  }
  const mend = (label, ch) => h('button', { onclick: () => { Object.assign(ui, ch); if (ch.run && ui.order === 'wordsback') ui.order = 'back'; flash = ch.alphabet ? 'alphabet' + ch.alphabet : Object.keys(ch)[0]; save(); draw(); page(); right.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } }, label);
  function verdict(r, notes, after, s) {
    const share = r.read ? Math.round(100 * howMuch(s.rules.names.reduce((t, n) => t.replaceAll(new RegExp('\\b' + n + '\\b', 'g'), ''), clean(text)), r.text)) : 0;
    const v = h('div', { class: 'verdict' }), [why, ...mends] = explain(r, s, mend);
    if (!r.read) v.append(h('h2', {}, 'She could not read it.'), h('p', {}, `She tried for ${secs(r.ms)} and gave up. That does not make it safe: she knows only the tricks described here, and a page she cannot read may be easy for somebody else. Find out how much you may write.`));
    else if (share < 50) v.append(h('h2', {}, 'She read something, but not what you wrote.'), h('p', {}, 'She has no way to know that. On a short page many different sentences fit the same signs. That is what protects a short message: not the signs, but having written so little.'));
    else v.append(h('h2', {}, `She read it in ${secs(r.ms)}: ${share} in 100 letters are right.`), h('p', {}, why), mends.length ? h('p', { style: 'margin-bottom:4px' }, h('b', {}, 'Mend it:')) : null, h('div', { class: 'row' }, mends));
    if (s.rules.names.length && r.read && share >= 50) v.append(h('p', { class: 'small' }, 'Your secret names are not counted. She took each of those signs for a letter; somebody who knows you would guess them.'));
    after.replaceChildren(v, howLong(s));
  }
  function howLong(s) {
    const box = h('div', { class: 'verdict' }, h('h2', {}, 'How much may you write like this?'), h('p', {}, 'The more signs she has, the easier it gets. Let her try your rules on three ordinary notes that she has not seen, shorter and longer.'));
    const go = h('button', { onclick: async () => {
      go.remove(); const rows = LENGTHS.map((n, i) => h('li', {}, h('span', {}, THINGS[i]), h('i', { style: `width:${12 + 88 * i / 5}%` }), h('span', { class: 'small' }, n + ' letters'))), list = h('ul', { class: 'ladder' }, rows), out = h('p', { class: 'small', 'aria-live': 'polite' }, 'Three notes are on the table. This can take a minute or two.');
      box.append(list, out);
      try {
        const falls = await Promise.all([0, 1, 2].map(i => ask(i, { kind: 'try', rules: s.rules, sample: i, lengths: LENGTHS, renumber: s.rules.signs === 'own' }, e => { out.textContent = `Note ${i + 1} with ${e.length} letters: ${e.fell ? 'she can read it' : 'she cannot read it'}.`; })));
        const f = falls.sort((a, b) => a - b)[1]; // two of the three notes decide
        rows.forEach((x, i) => { x.className = i >= f ? 'fell' : 'held'; x.lastChild.textContent = i >= f ? 'she reads it' : 'it holds'; });
        out.className = ''; out.replaceChildren(h('span', { class: 'big' }, f === 0 ? 'Not even good for a luggage tag.' : f === LENGTHS.length ? 'Good for an evening in a diary, as far as she can tell.' : `Good for ${THINGS[f - 1]}. Not for ${THINGS[f]}.`));
        box.append(h('p', { class: 'small' }, `Found by trying: at each length she had to read 80 in 100 letters of two notes out of three. Longer texts, or several pages written with the same rules, give her more. Someone more patient than she is needs less.` + (s.rules.keyword ? ' With a keyword over your own signs she needs luck, and with more than six letters a lot of it. A practised codebreaker does not: do not trust a long green bar there.' : ''))); s.good = f;
      } catch (e) { out.textContent = e.message; out.className = 'err'; }
    } }, 'Let her try'); box.append(h('div', { class: 'row' }, go)); return box;
  }
  function keySheet() {
    const u = sealed.ui, r = sealed.rules, sw = swapTable(r.swap), cr = crowdTable(r.crowd), line = (...x) => h('li', {}, x), sg = x => h('span', { class: 'sign' }, face(myFace(x)));
    const order = r.order.kind, steps = [];
    if (r.names.length) steps.push(line('Write a single sign for these: ', r.names.map((n, i) => h('span', { class: 'sign' }, n + ' ', face(myFace(NAMES + i)), ' '))));
    if (r.keyword && letters(r.keyword)) steps.push(line(`Write the keyword ${letters(r.keyword)} under the text, over and over. Look up each letter in the table below, but first move the ${u.alphabet === 'own' || u.alphabet === 'plain' ? 'letter' : 'letter you find there'} along by the keyword letter under it: a means 0 places, b means 1, c means 2; after z comes a.`));
    if (order !== 'none') steps.push(line({ back: 'Write the whole text backwards.', wordsback: 'Write each word backwards.', fence: `Write the letters down and up again in a zigzag of ${r.order.n} rows, then copy row after row.`, columns: `Write the text in rows of ${columnOrder(r.order.word || '').length} letters under the word ${letters(r.order.word || '')}. Copy the columns from top to bottom, in the order its letters have in the alphabet; of two equal letters the left one comes first.` }[order]));
    if (r.crowd) steps.push(line('Where the table has several signs for one letter, choose a different one each time.'));
    if (r.junk.kind === 'signs') steps.push(line('Now and then put in one of these, which mean nothing: ', junkSigns(r).map(sg)));
    if (r.junk.kind === 'every') steps.push(line('After every two signs write a third one that means nothing. Take signs that are already on the page.'));
    steps.push(line(keepsGaps(r) ? 'Leave gaps between the words.' : 'Leave no gaps between the words.'));
    // With a keyword the table shows where the moved letter goes; ordinary swaps are moved after the swap.
    const lone = letters(r.keyword) && r.signs === 'latin' && u.alphabet !== 'plain';
    return h('div', {}, h('h2', {}, 'How we write'), h('ol', {}, steps), h('div', { class: 'table' }, sw.map((c, i) => h('span', { class: 'sign' }, h('b', {}, String.fromCharCode(97 + i)), lone ? h('span', { class: 'ch' }, String.fromCharCode(65 + c)) : cr[c].map(x => face(myFace(x)))))),
      lone && r.crowd ? h('p', {}, 'After moving, these letters have more signs: ', cr.map((x, i) => x.length > 1 ? h('span', { class: 'sign' }, String.fromCharCode(65 + i), x.slice(1).map(y => face(myFace(y))), ' ') : null)) : null,
      h('p', {}, 'To read, do the same steps the other way round, from the last to the first.'),
      h('p', { class: 'small' }, 'Keep this sheet away from the pages: whoever finds it reads everything. This keeps out brothers, aunts and class mates. For anything that could really hurt you, use a messenger with end-to-end encryption, such as Signal.'));
  }
  function signsSheet() {
    const need = [...Array(26).keys()].map(i => [i, String.fromCharCode(97 + i)]); const grid = h('div', { class: 'signs' });
    for (const [i, l] of need) {
      const c = h('canvas', { width: 144, height: 144, 'aria-label': 'drawing field for ' + l }), under = h('div', { class: 'small', style: 'height:26px' });
      const strokes = structuredClone(signs.drawn[i] || []); const rub = h('button', { class: 'link', onclick: () => { strokes.length = 0; delete signs.drawn[i]; save(); show(); draw2(); page(); } }, 'rub out');
      const draw2 = () => under.replaceChildren(signs.drawn[i] ? rub : h('span', { class: 'sign' }, 'now ', face(myFace(i))));
      const show = drawPad(c, strokes, () => { signs.drawn[i] = strokes; save(); draw2(); page(); }); draw2();
      grid.append(h('div', {}, h('b', {}, l), c, under));
    }
    left.replaceChildren(h('section', { class: 'sheet' }, h('h1', {}, 'My signs'), h('p', {}, 'Draw with finger or mouse. Letters you leave empty keep the sign that is there. Aunt Odile sees that two signs are the same or different, not what they look like: a prettier alphabet is not a safer one.'),
      h('div', { class: 'row' }, h('button', { class: 'main', onclick: write }, 'Done'), h('button', { onclick: () => { signs = { perm: shuffled(BUILT_IN), drawn: {} }; save(); signsSheet(); page(); } }, 'Throw all away, give me new ones')), grid, h('div', { class: 'row' }, h('button', { class: 'main', onclick: write }, 'Done'))));
    left.scrollIntoView({ block: 'start' });
  }
  draw(); page();
}
// What gave the page away, and what to do about it.
function explain(r, s, mend) {
  const own = mend('Draw or use my own signs', { alphabet: 'own' }), mix = mend('Mix the letters at random', { alphabet: 'mixed' }), run = mend('Run the words together', { run: true }), many = mend('Give common letters several signs', { crowd: 12 }), junk = mend('Add rubbish', { junk: 'signs' }), rnd = mend('Take nine random letters', { keyword: randomWord(9) });
  const top = `One sign in ${Math.max(2, Math.round(1 / r.facts.topShare))} was the same one,`;
  const c = s.rules.crowd, hard = [h('a', { href: '#pad' }, 'See the one that holds')];
  switch (r.how) {
    case 'plain': return ['Nothing is disguised. She only had to look.', own, mix];
    case 'shift': return [(r.key === 'mirror' ? 'The alphabet was turned round. ' : `Every letter was moved by ${r.key} places. `) + 'There are only 25 distances to try, and she tries them all. A rule is not a secret when there are so few of them.', mix, own];
    case 'dictswap': return [`Your alphabet begins with "${r.key}". A word is easy to remember, and for the same reason it is on her list of 17,000.`, mix, own];
    case 'order': return [`The letters were in another order, but they were still your letters: e was still the most common${r.key ? ' (' + r.key + ')' : ''}. So she knew at once that only the order was wrong.`, own, mix];
    case 'swap': return ['Every letter always had the same sign, so your signs kept the habits of English. ' + top + ' and in English only a few letters are that common. ' + (r.facts.gaps ? 'And the gaps showed her every short word: a, I, the, and.' : 'After that she could guess the rest and check it by reading.') + (r.extra ? ' Writing backwards cost her one more try.' : ''), r.facts.gaps ? run : null, many, junk].filter(Boolean);
    case 'dictkey': return [`The keyword was "${r.key}", and she tried every word in the dictionary.`, rnd];
    case 'repeat': return [`The keyword starts again after ${r.extra} letters. All letters that stand over the same keyword letter are moved by the same distance, so she had ${r.extra} easy pages in place of one hard page. The longer the keyword and the shorter the page, the less she has.`, mend('Take sixteen random letters', { keyword: randomWord(16) }), many];
    case 'every': return ['The rubbish stood at regular places. She struck out every second, every third sign, until English habits came back. Rubbish helps only when nobody can count it.', mend('Scatter the rubbish instead', { junk: 'signs' })];
    case 'swaporder': return ['Two moves on top of each other, and she undid them one at a time: in the right order the same pairs of signs come again, whatever the signs are.', many, ...hard];
    default: return [`${r.facts.k} different signs hide which letter is common. But letters have neighbours: q is followed by u, t by h, and hardly anything by j. On a page this long the neighbours are enough.` + (r.extra ? ' She also saw that some signs only stand in the way.' : ''), c < 24 ? mend('Even more signs', { crowd: 24 }) : null, s.rules.junk.kind === 'none' ? junk : null, ...hard].filter(Boolean);
  }
}

// ---- links to a page
function pack(o) { const s = JSON.stringify({ p: String.fromCharCode(...o.page.map(x => x + 40)), l: o.latin ? 1 : 0, f: o.faces }); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
function unpack(s) {
  const o = JSON.parse(atob(s.replace(/-/g, '+').replace(/_/g, '/'))), page = [...String(o.p)].map(c => c.charCodeAt(0) - 40), faces = {};
  if (page.length > 6000 || !page.some(x => x >= 0) || page.some(x => x < -1 || x > 80)) throw new Error('bad page');
  for (const x of new Set(page)) if (x >= 0 && !(o.l && x < 26)) {
    const f = o.f?.[x]; if (Number.isInteger(f?.n) && f.n >= 0 && f.n < BUILT_IN) faces[x] = { n: f.n };
    else if (Array.isArray(f?.d) && f.d.length < 40 && f.d.every(k => Array.isArray(k) && k.length < 80 && k.every(p => /^[\d.]{1,4} [\d.]{1,4}$/.test(p)))) faces[x] = { d: f.d }; else throw new Error('bad sign');
  }
  return { page, latin: !!o.l, faceOf: x => faces[x] || { ch: String.fromCharCode(65 + x) } };
}
function given(s) {
  let o; try { o = unpack(s); } catch { $main.replaceChildren(h('section', { class: 'sheet' }, h('h1', {}, 'This page is torn.'), h('p', {}, 'The link is not complete. Ask your friend to copy it again, from the first letter to the last.'))); return; }
  table(o, 'Somebody left this for you.', 'It is written in a secret writing that somebody invented. Can you read it? Common signs are often e, t or a. If you give up, Aunt Odile will have a look.');
}
function table(o, title, intro, extra) {
  const box = h('div'), after = h('div'), b = bench(o.page, o.faceOf); box.append(b.el);
  const go = h('button', { onclick: async () => { go.disabled = true; await letHerRead(box, o, o.faceOf, r => after.replaceChildren(h('p', {}, r.read ? `That took her ${secs(r.ms)}.` : `She tried for ${secs(r.ms)} and gave up.`))); go.disabled = false; } }, 'Let Aunt Odile read it');
  $main.replaceChildren(h('section', { class: 'sheet' }, h('h1', {}, title), h('p', {}, intro), box, h('div', { class: 'row' }, go, h('a', { href: '#write' }, 'Invent a writing of your own')), after, extra || null));
}

// ---- 2. Sit in her chair
let level = 0, lastOpening = -1;
function chair() {
  let i; do i = roll(OPENINGS.length); while (i === lastOpening && OPENINGS.length > 1); lastOpening = i;
  const o = OPENINGS[i], rules = { ...PLAIN, swap: { kind: 'mixed', table: mixedTable(dice) }, gaps: level ? 'drop' : 'keep', crowd: level === 2 ? 6 : 0 }, p = seal(o.text, rules, dice), perm = shuffled(BUILT_IN), faceOf = x => ({ n: perm[x] });
  const truth = new Map(); swapTable(rules.swap).forEach((c, l) => crowdTable(rules.crowd)[c].forEach(x => truth.set(x, String.fromCharCode(97 + l))));
  const used = new Set(p.filter(x => x >= 0)); let hints = 0, start = Date.now(), won = false; const out = h('div', { 'aria-live': 'polite' });
  const b = bench(p, faceOf, { hint: s => { if (!won) hints++; return truth.get(s); }, solved: g => { if (won || ![...used].every(x => g[x] === truth.get(x))) return; won = true; const m = Math.round((Date.now() - start) / 60000);
    out.replaceChildren(h('p', { class: 'reading' }, o.text), h('p', {}, `You read it${m ? ' in ' + m + (m === 1 ? ' minute' : ' minutes') : ' in under a minute'}${hints ? ', with ' + hints + (hints === 1 ? ' sign' : ' signs') + ' told' : ', with no help'}. It is the beginning of ${o.from}.`), h('div', { class: 'row' }, h('button', { class: 'main', onclick: chair }, 'Another page'))); out.scrollIntoView({ block: 'nearest' }); } });
  const check = h('button', { onclick: () => { const w = [...used].filter(x => b.guess[x] && b.guess[x] !== truth.get(x)).length, r = [...used].filter(x => b.guess[x] === truth.get(x)).length; note.textContent = `${r} right, ${w} wrong, ${used.size - r - w} still open.`; } }, 'How am I doing?'), note = h('span');
  $main.replaceChildren(h('section', { class: 'sheet' }, h('h1', {}, 'Sit in Aunt Odile’s chair.'), h('p', {}, 'Somebody left this on the table. Every sign is one letter. ' + ['Start with the gaps: a sign that stands alone is a or i. Three signs that come often are perhaps "the".', 'There are no gaps this time. Look for the most common sign, and for pairs that come again: th, he, in, er.', 'No gaps, and the commonest letters have two or three signs. Look for the same short pieces that differ in only one sign.'][level]),
    h('div', { class: 'row', role: 'group', 'aria-label': 'how hard' }, ['With gaps', 'Run together', 'Several signs for e'].map((t, k) => h('button', { 'aria-pressed': k === level, class: k === level ? 'on' : null, style: k === level ? 'background:#ffe6a8' : null, onclick: () => { level = k; chair(); } }, t))), b.el, h('div', { class: 'row' }, check, note), out));
}

// ---- 3. The pad
const num = s => [...letters(s)].map(c => c.charCodeAt(0) - 97), chr = a => a.map(x => String.fromCharCode(97 + x)).join('');
let padText = 'we are leaving tomorrow night with the last train to the coast and nobody must follow us', padTwo = 'please tell your mother that the medicine arrived and that she should not worry any more', thePad = Array.from({ length: 200 }, () => roll(26));
function rows(list) { const n = list[0][1].length; return h('div', { class: 'pad' }, Array.from({ length: n }, (_, i) => h('div', {}, list.map(([c, a]) => h('span', { class: c }, a[i]))))); }
function onePad() {
  const box = h('div'), a = h('input', { type: 'text', id: 'padtext', maxlength: 160, style: 'width:100%', oninput: () => { padText = a.value; draw(); } }); a.value = padText;
  const section = h('section', { class: 'sheet' }, h('h1', {}, 'The one that holds'), h('p', {}, 'Take the keyword idea to its end: a keyword as long as the text, made only of random letters, used once and then burnt. This is called a one-time pad. It is the only secret writing here that is proven to hold, against Aunt Odile and against everybody else, for ever.'), h('label', { for: 'padtext' }, 'Your message'), a, box);
  const what = h('section', { class: 'sheet' }), twice = h('section', { class: 'sheet' });
  $main.replaceChildren(section, h('div', { class: 'two' }, what, twice), h('section', { class: 'sheet' }, h('h2', {}, 'Make a real pad'), h('p', {}, 'Four pages of 100 random letters, printed twice: one copy for you, one for your friend. Letter by letter, add the pad to your text as above (a is 0, b is 1; after z comes a). Cross out what you used, and never use it again. The letters come from the random generator of your browser and are kept nowhere.'), h('button', { onclick: () => { const p = Array.from({ length: 4 }, (_, i) => `Page ${i + 1}\n` + Array.from({ length: 5 }, () => Array.from({ length: 4 }, () => randomWord(5).toUpperCase()).join('  ')).join('\n')); $print.replaceChildren(...['your copy', 'your friend’s copy'].map(w => h('div', { class: 'pads' }, 'One-time pad, ' + w + '\n\n' + p.join('\n\n')))); window.print(); $print.replaceChildren(); } }, 'Print a pad')));
  function draw() {
    const m = num(padText), c = m.map((x, i) => (x + thePad[i]) % 26);
    box.replaceChildren(m.length ? rows([['', chr(m)], ['k', chr(thePad)], ['w', chr(c).toUpperCase()]]) : h('p', {}, 'Write a few words.'), h('p', { class: 'small' }, 'Top: your letters. Middle: the pad. Bottom: what lies on the table. Each letter is moved along by the pad letter under it.'), h('button', { onclick: () => { thePad = thePad.map(() => roll(26)); draw(); } }, 'Tear off, take a new page'));
    const alt = h('input', { type: 'text', 'aria-label': 'any other sentence', maxlength: 160, style: 'width:100%', oninput: other }), res = h('div');
    alt.value = 'the cake was wonderful and we ate all of it please send my regards to dear kind aunt odile';
    function other() { const q = num(alt.value), n = m.length; if (!n) return res.replaceChildren(); if (q.length !== n) return res.replaceChildren(h('p', {}, `Your message has ${n} letters, this has ${q.length}. ${q.length < n ? 'Add ' + (n - q.length) : 'Take away ' + (q.length - n)}, and it fits.`)); res.replaceChildren(rows([['w', chr(c).toUpperCase()], ['k', chr(q.map((x, i) => (c[i] - x + 26) % 26))], ['r', chr(q)]]), h('p', {}, 'With this pad page, the very same page on the table says that. Every pad page is equally likely, so Aunt Odile can read every sentence of this length into it, and none is more likely than another. She learns how long it is, and nothing else.')); }
    what.replaceChildren(h('h2', {}, 'Why she cannot read it'), h('p', {}, `Think of anything else you might have written, ${m.length} letters long.`), alt, res); other();
    const second = h('input', { type: 'text', 'aria-label': 'a second message', maxlength: 160, style: 'width:100%', oninput: () => { padTwo = second.value; out.replaceChildren(); } }), out = h('div', { 'aria-live': 'polite' }); second.value = padTwo;
    twice.replaceChildren(h('h2', {}, 'Unless you use it twice'), h('p', {}, 'Paper was short, so you wrote a second message with the same pad page. She now has two pages, and no pad.'), second, h('div', { class: 'row' }, h('button', { onclick: async e => {
      const q = num(padTwo), n = Math.min(m.length, q.length); if (n < 20) return out.replaceChildren(h('p', {}, 'Write at least 20 letters in both messages.')); const btn = e.target; btn.disabled = true; out.replaceChildren(h('p', { class: 'reading' }, 'Aunt Odile lays the two pages over each other ...')); sendHome();
      try { const said = await ask(0, { kind: 'twice', a: c.slice(0, n), b: q.map((v, i) => (v + thePad[i]) % 26).slice(0, n) }), [x, y] = said.map(letters); const right = Math.round(100 * [...x].reduce((s, l, i) => s + (l === chr(m)[i]) + (y[i] === chr(q)[i]), 0) / 2 / n);
        out.replaceChildren(h('p', { class: 'reading' }, said[0]), h('p', { class: 'reading' }, said[1]), h('p', {}, `${right} in 100 letters are right. She took one page away from the other. The pad cancels out, and what is left is the difference between your two sentences. Few pairs of English sentences have that difference. The longer both are, the more she finds; what she got wrong, a person would now mend by hand.`)); }
      catch (err) { out.replaceChildren(h('p', { class: 'err' }, err.message)); } btn.disabled = false; } }, 'Leave both on the table')), out,
      h('p', { class: 'small', style: 'margin-top:14px' }, 'It has happened to professionals. In 1942 a Soviet factory made about 35,000 pad pages twice, and American codebreakers used them to read parts of some 3,000 secret telegrams in a project later named Venona. '), h('p', { class: 'source' }, 'Numbers as given by Wikipedia, "Venona project", which cites the NSA and Haynes and Klehr.'));
  }
  draw();
}

// ---- 4. Others
function others() {
  $main.replaceChildren(h('section', { class: 'sheet' }, h('h1', {}, 'They thought so too'), h('blockquote', {}, '“Few persons can be made to believe that it is not quite an easy thing to invent a method of secret writing which shall baffle investigation.”'), h('p', { class: 'source' }, 'Edgar Allan Poe, A Few Words on Secret Writing, Graham’s Magazine, July 1841. Text: Edgar Allan Poe Society of Baltimore.'), h('p', {}, 'Each of these can be put on the kitchen table.')),
    h('div', {}, OTHERS.map(o => h('section', { class: 'sheet' }, h('h2', {}, o.title), o.story.map(t => h('p', {}, t)), h('p', { class: 'source' }, o.source), h('div', { class: 'row' }, h('button', { onclick: () => {
      if (o.page) { const ch = [...new Set(o.page)], p = [...o.page].map(c => ch.indexOf(c)); table({ page: p, latin: false, faceOf: x => ({ ch: ch[x] }) }, o.title, o.intro); scrollTo(0, 0); }
      else { Object.assign(ui, { ...FIRST, table: ui.table }, o.rules); text = o.text; save(); location.hash = '#write'; }
    } }, o.button))))));
}

function route() {
  sendHome(); const at = location.hash.slice(1) || 'write';
  document.querySelectorAll('nav a').forEach(a => a.hash === '#' + at ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  scrollTo(0, 0);
  if (at.startsWith('page=')) given(at.slice(5)); else ({ chair, pad: onePad, others }[at] || write)();
}
onhashchange = route; route();
