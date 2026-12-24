import {strip, middle, answer, undo, verdict, between, long} from './model.js';
import {riddles, webPage, pictures} from './sources.js';
import {draw} from './strip.js';

const $ = q => document.querySelector(q), calm = matchMedia('(prefers-reduced-motion: reduce)');
const canvas = $('#strip'), probe = $('#probe');
let deck, s, view, busy = false, done = false, shelf = [], turnOf = 0;

// ---------- movement
let running = 0;
function move(ms, step, ease = t => t < .5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2) {
  const me = ++running;
  if (calm.matches) { step(1); draw(canvas, view, deck.times); return Promise.resolve(); }
  return new Promise(end => { const t0 = performance.now(); const frame = now => {
    if (me !== running) return end();
    const t = Math.min(1, Math.max(0, (now - t0) / ms)); step(ease(t)); draw(canvas, view, deck.times);
    t < 1 ? requestAnimationFrame(frame) : end(); }; requestAnimationFrame(frame); });
}
const slide = (el, frames, ms) => calm.matches ? Promise.resolve() : el.animate(frames, {duration: ms, easing: 'cubic-bezier(.5,0,.2,1)'}).finished;
const turnUp = () => slide($('#mid'), [{transform: 'scaleX(0)'}, {transform: 'none'}], 260);
const mix = (a, b, t) => a + (b - a) * t;
const folds = () => s.steps.filter(p => p.say !== 'skip').length;

// ---------- what stands on the strip
const box = id => $(id + ' .pic'), under = (id, ...words) => $(id + ' figcaption').replaceChildren(...words);
const when = i => long(deck.times[i]);
const bold = t => { const b = document.createElement('b'); b.textContent = t; return b; };
const leaf = (cls, ...kids) => { const d = document.createElement('div'); d.className = 'leaf ' + cls; d.append(...kids); return d; };
const link = i => { if (!deck.link) return when(i); const a = document.createElement('a'); a.href = deck.link(i); a.target = '_blank'; a.rel = 'noreferrer'; a.textContent = when(i); return a; };
async function ends() {
  await Promise.all([deck.paint(box('#left'), s.lo), deck.paint(box('#right'), s.hi)]);
  under('#left', bold('Not yet'), link(s.lo)); under('#right', bold('Already'), link(s.hi));
}

function say(title, buttons, note = '') {
  $('#ask').textContent = title; $('#note').textContent = note;
  $('#ops').replaceChildren(...buttons.map(([text, act, cls = '', side]) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = text; b.className = cls; b.onclick = act;
    if (side) { b.onpointerenter = b.onfocus = () => lift(side, .34); b.onpointerleave = b.onblur = () => lift(side, 0); } return b; }));
}
const focus = () => $('#ask').focus({preventScroll: true});
const can = () => !busy && !done && view.m !== null && view.show > 0;
function lift(side, turn) { // the half that would go rises a little
  if (!can() || calm.matches) return;
  if (view.side !== side) { view.side = side; view.turn = 0; }
  const was = view.turn; move(180, t => { view.turn = mix(was, turn, t); });
}

/** Shows the version in the middle, or that nothing is left. Versions that can never be shown are stepped over. */
async function next(go) {
  busy = true;
  for (;;) {
    const m = middle(s); Object.assign(view, {m, turn: 0, show: 0});
    if (m === null) {
      box('#mid').replaceChildren(leaf('shut', '?')); under('#mid'); $('#mid').style.visibility = '';
      const near = s.hi - s.lo === 1;
      say(near ? 'Nothing lies between these two.' : 'Nothing in between can tell.', [['Unfold it', open], ['Oops, back', back, 't']]); break;
    }
    under('#mid', when(m));
    if (deck.slow?.(m)) { box('#mid').replaceChildren(leaf('shut', '…')); $('#mid').style.visibility = ''; say(deck.ask ?? '', [], 'Fetching this version from the Archive.'); turnUp(); }
    let ok; try { ok = await deck.paint(box('#mid'), m); }
    catch (e) { busy = false; $('#mid').style.visibility = ''; say(e.message, [['Try again', () => next(true)], ['Leave this one out', () => { answer(s, 'skip'); next(true); }, 'o']]); return; }
    if (!ok) { answer(s, 'skip'); continue; }
    $('#mid').style.visibility = '';
    const buttons = [['Not yet', () => reply('no'), '', 'left'], ['Already', () => reply('yes'), '', 'right']];
    if (deck.kind !== 'riddle') buttons.push(["Can't tell", () => reply('skip'), 'o']);
    if (s.steps.length) buttons.push(['Oops, back', back, 't']);
    say(deck.ask, buttons, s.steps.length ? `It can still hide among ${(s.hi - s.lo + 1).toLocaleString('en')} ${deck.kind === 'own' ? 'pictures' : 'versions'}.` : deck.hint); break;
  }
  canvas.classList.toggle('still', view.m === null);
  if (go) focus();
  turnUp(); await move(200, t => { view.show = t; }); busy = false;
}

async function reply(what) {
  if (!can()) return;
  busy = true;
  if (what === 'skip') { answer(s, 'skip', deck.near); $('#mid').style.visibility = 'hidden'; return next(true); }
  const side = what === 'no' ? 'left' : 'right', start = view.side === side ? view.turn : 0, p = answer(s, what);
  view.side = side;
  const a = box('#mid').getBoundingClientRect(), b = box('#' + side).getBoundingClientRect();
  const fly = slide($('#mid'), [{transform: 'none', transformOrigin: '0 0'}, {transform: `translate(${b.left - a.left}px,${b.top - a.top}px) scale(${b.width / a.width})`, transformOrigin: '0 0'}], 620);
  slide(box('#' + side), [{opacity: 1}, {opacity: 0}], 300);
  await Promise.all([fly, move(620, t => { view.turn = mix(start, Math.PI, t); view.show = 1 - t; })]);
  $('#mid').style.visibility = 'hidden'; await ends();
  Object.assign(view, {lo: s.lo, hi: s.hi, m: null, turn: 0, layers: folds()});
  await move(440, t => { view.a = mix(p.lo, s.lo, t); view.b = mix(p.hi, s.hi, t); });
  await next(true);
}

/** One fold in reverse: the hidden half comes out from behind while the paper shrinks back to its old scale. */
async function unfoldStep(p, ms, ease) {
  const a = view.a, b = view.b;
  Object.assign(view, {lo: p.lo, hi: p.hi, m: p.m, side: p.say === 'no' ? 'left' : 'right', turn: Math.PI, show: 0, layers: Math.max(0, view.layers - 1)});
  await move(ms, t => { view.a = mix(a, p.lo, t); view.b = mix(b, p.hi, t); view.turn = Math.PI * (1 - t); }, ease);
}

async function back() {
  if (busy) return; busy = true;
  const p = undo(s); $('#mid').style.visibility = 'hidden';
  if (p.say !== 'skip') await unfoldStep(p, 600);
  await ends(); await next(true);
}

async function open() {
  if (busy) return; busy = true; say('', []);
  const v = verdict(s);
  for (const [k, p] of [...v.folds].reverse().entries()) await unfoldStep(p, 360 - 17 * Math.min(k, 9), t => t);
  Object.assign(view, {m: null, turn: 0, layers: 0, probe: null, open: {creases: v.folds.map(p => p.m), from: s.lo, to: s.hi}});
  draw(canvas, view, deck.times); done = true;
  Object.assign(probe, {hidden: false, min: 0, max: s.n - 1, step: 1, value: s.hi}); probe.setAttribute('aria-valuetext', when(s.hi));
  const w = between(deck.times[s.lo], deck.times[s.hi]), n = Math.max(0, s.n - 2 - v.looks).toLocaleString('en');
  box('#mid').replaceChildren(leaf('', w.small, bold(w.big))); under('#mid');
  const doubt = deck.kind === 'riddle' ? '' : v.outside === 'before' ? ' You never once said “not yet”. If it stands in the oldest one too, begin earlier.' : v.outside === 'after' ? ' You never once said “already”. If it is missing in the newest one too, go on later.' : '';
  say(`${v.looks} ${v.looks === 1 ? 'look' : 'looks'}. ${n} ${deck.kind === 'own' ? 'pictures you never had to see' : 'versions you never had to read'}.`,
    [['Now one of mine', () => { $('#own').scrollIntoView({behavior: calm.matches ? 'auto' : 'smooth'}); $('#page').focus({preventScroll: true}); }], [shelf.length > 1 ? 'Another riddle' : 'The riddle again', () => begin(shelf[++turnOf % shelf.length], true), 'o']],
    'Do not take its word for it: press anywhere on the strip.' + (deck.after ? ' ' + deck.after : '') + doubt);
  await turnUp(); focus(); busy = false;
}

let asked = 0;
probe.oninput = async () => {
  const i = +probe.value, me = ++asked, claim = i <= s.lo ? 'not yet' : i >= s.hi ? 'already' : 'cannot tell';
  view.probe = i; draw(canvas, view, deck.times); probe.setAttribute('aria-valuetext', `${when(i)}, the strip says ${claim}`);
  if (deck.slow?.(i)) { box('#mid').replaceChildren(leaf('shut', '…')); under('#mid', when(i)); await new Promise(r => setTimeout(r, 500)); if (me !== asked) return; } // while the finger still slides nothing is fetched
  const fresh = document.createElement('div'); let kids;
  try { kids = await deck.paint(fresh, i) ? null : [leaf('', 'This one cannot be shown.')]; } catch (e) { kids = [leaf('', e.message)]; }
  if (me !== asked || !done) return;
  box('#mid').replaceChildren(...(kids ?? fresh.childNodes)); under('#mid', when(i) + ': ' + claim);
};

// ---------- folding with the finger, or with the arrow keys
let grip = null;
canvas.onpointerdown = e => {
  if (!can() || e.button) return;
  const r = canvas.getBoundingClientRect(), crease = (view.m - view.a) / (view.b - view.a) * r.width, x = e.clientX - r.left;
  grip = {x, side: x < crease ? 'left' : 'right', len: Math.max(30, Math.abs(x - crease))}; running++; view.side = grip.side; view.turn = 0;
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = e => {
  if (!grip) return;
  const d = (e.clientX - canvas.getBoundingClientRect().left - grip.x) * (grip.side === 'left' ? 1 : -1);
  view.turn = Math.acos(1 - Math.min(2, Math.max(0, d / grip.len))); draw(canvas, view, deck.times);
};
canvas.onpointerup = canvas.onpointercancel = e => {
  if (!grip) return; const {side} = grip; grip = null;
  if (e.type === 'pointerup' && view.turn > 1.2) return reply(side === 'left' ? 'no' : 'yes');
  const was = view.turn || .5; move(260, t => { view.turn = was * (1 - t); });
};
addEventListener('keydown', e => {
  if (e.target.matches('input') || e.ctrlKey || e.metaKey || e.altKey) return;
  const what = {ArrowLeft: 'no', ArrowRight: 'yes'}[e.key]; if (what && can()) { e.preventDefault(); reply(what); }
});
addEventListener('resize', () => view && draw(canvas, view, deck.times));

// ---------- beginning
async function begin(d, go) {
  if (busy) return; busy = true; running++; asked++;
  try {
    const fresh = strip(d.times.length), spare = () => document.createElement('div');
    // both ends must be readable, or there is nothing to compare with
    for (const [end, step] of [['lo', 1], ['hi', -1]]) for (let k = 0; !await d.paint(spare(), fresh[end]); k++) { if (k > 4 || fresh.hi - fresh.lo < 3) throw new Error('The versions at the ends cannot be read. Set other years.'); fresh[end] += step; }
    d.settle?.(fresh.lo, fresh.hi);
    deck = d; s = fresh; done = false; probe.hidden = true;
    view = {a: s.lo, b: s.hi, lo: s.lo, hi: s.hi, m: null, side: 'left', turn: 0, show: 0, layers: 0, open: null, probe: null};
    if (go) $('#stage').scrollIntoView({behavior: calm.matches ? 'auto' : 'smooth', block: 'nearest'});
    await ends(); await next(go);
  } finally { busy = false; }
}

/** Runs what a form asks for; troubles are said beside the form. */
async function start(place, words, make) {
  if (busy) return;
  const told = t => { $(place).textContent = t; }; told(words);
  try { await begin(await make(told), true); told(''); } catch (e) { told(e.message); }
}
$('#web').onsubmit = e => { e.preventDefault(); start('#said', 'Asking the Internet Archive. A page that many people visit can take a minute.', () => webPage($('#page').value, $('#words').value.trim(), $('#since').value, $('#until').value)); };
for (const [button, input] of [['#pick', '#files'], ['#folder', '#dir']]) {
  $(button).onclick = () => $(input).click();
  $(input).onchange = async e => { const list = [...e.target.files]; e.target.value = ''; if (list.length) start('#told', '', told => pictures(list, told)); };
}
if (!('webkitdirectory' in $('#dir'))) $('#folder').hidden = true;

shelf = await riddles(); begin(shelf[0], false);
