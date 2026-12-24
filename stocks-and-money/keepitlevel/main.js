// The course of a round, its words, and the tool for one's own two amounts.

import * as R from './rules.js';
import { glasses } from './view.js';

const $ = id => document.getElementById(id);
const show = v => v.toLocaleString('en', { maximumFractionDigits: v < 1000 ? 1 : 0 });
const whole = v => Math.round(v).toLocaleString('en');
const words = ['no', 'one', 'two', 'three', 'four', 'five', 'six'];
const view = glasses($('glasses'), show);

let slips, note, coins, open, taps, act = 0, own = false;

/* The slips on the table */
const cards = Array.from({ length: 2 * R.PAIRS }, (_, i) => {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'slip';
  b.innerHTML = '<i class="back"></i><i class="face"></i>';
  b.onclick = () => turn(i);
  $('slips').append(b);
  return b;
});
function face(i, up) {
  cards[i].classList.toggle('open', up);
  if (up) {
    cards[i].lastChild.textContent = slips[i] ? '×2' : '½';
    cards[i].classList.toggle('down', !slips[i]);
  }
  cards[i].setAttribute('aria-label', `Slip ${i + 1}, ${up ? (slips[i] ? 'doubles' : 'halves') : 'face down'}`);
  cards[i].setAttribute('aria-disabled', up);
}
const left = up => slips.filter((s, i) => s === up && !open.includes(i)).length;

/* The words beside the glasses */
function say(sum, head, text, ...acts) {
  $('sum').textContent = sum;
  $('head').textContent = head;
  $('say').textContent = text;
  // Buttons are changed and not replaced, so that the keyboard stays where it is.
  acts.forEach(([label, go, plain, off], i) => {
    const b = $('acts').children[i] ?? $('acts').appendChild(document.createElement('button'));
    b.type = 'button';
    b.className = 'b' + (plain ? ' o' : '');
    b.textContent = label;
    b.setAttribute('aria-disabled', !!off);
    b.onclick = off ? null : go;
  });
  while ($('acts').children.length > acts.length) $('acts').lastChild.remove();
}
const NEXT = () => turn(cards.findIndex((_, i) => !open.includes(i)));

function tell(head) {
  const up = left(true), down = left(false);
  let text;
  if (up + down === 1) text = `Only one slip is left, so you know what it does: it ${up ? 'doubles' : 'halves'}.`;
  else if (!up || !down) text = `Only slips that ${up ? 'double' : 'halve'} are left: ${words[up + down]} of them.`;
  else text = `Still face down: ${words[up]} that double, ${words[down]} that halve.`;
  say(show(R.total(coins)), head, text, ['Turn a slip', NEXT], ['Open the tap', tap, true, R.isLevel(coins)]);
}

/* A round. The state changes at once; the picture follows, and a new act ends the running movement. */
async function deal() {
  const mine = ++act;
  own = false;
  slips = R.shuffled(R.below);
  note = R.note(slips);
  coins = R.start();
  open = [];
  taps = 0;
  cards.forEach((_, i) => face(i, false));
  view.set(coins);
  say('100', 'Turn any slip you like.', '', ['Turn a slip', NEXT]);
  $('seal').textContent = '';
  const sealed = globalThis.crypto.subtle ? await R.seal(note) : 'No seal: the browser makes one only at 127.0.0.1 or over https.';
  if (mine === act) $('seal').textContent = sealed;
}

async function turn(i) {
  if (own || i < 0 || open.includes(i)) return;
  const mine = ++act;
  view.set(coins);
  coins = R.slip(coins, slips[i]);
  open.push(i);
  face(i, true);
  const last = open.length === cards.length;
  if (!await view.pause(260) || !await view.jump(coins) || mine !== act) return;
  last ? end() : tell(slips[i] ? 'Doubled.' : 'Halved.');
}

async function tap() {
  if (own || !open.length || open.length === cards.length || R.isLevel(coins)) return;
  const mine = ++act;
  view.set(coins);
  const moved = coins.wild - R.total(coins) / 2;
  coins = R.level(coins);
  taps++;
  $('acts').lastChild.setAttribute('aria-disabled', true);
  if (await view.flow(coins) && mine === act) tell(`${show(Math.abs(moved))} went ${moved > 0 ? 'to the calm glass' : 'into the wild one'}.`);
}
view.tap.addEventListener('click', tap);

function end() {
  const sum = R.total(coins), near = Math.abs(sum - R.SURE) < 1e-6;
  $('seal').append(document.createElement('br'), `The note: ${note}`, document.createElement('br'), `Check it: printf %s '${note}' | sha256sum`);
  const head = !taps ? 'You never touched the tap.' : near ? 'Twice what you had.' : sum > R.SURE ? 'Well counted.' : 'That is what you made of it.';
  const text = !taps ? 'So the wild glass is back where it began, and so are you. Now watch the same slips with the tap.'
    : near ? 'With these slips, levelling every time always gives 203, in whatever order they come. Do you believe it?'
    : sum > R.SURE ? 'With these slips, levelling every time gives 203. You dared more, and it came off.'
    : 'With these slips, levelling every time would have given 203, in whatever order they come.';
  say(whole(sum), head, text, ['Show me', () => proof(false)], ['Play again', deal, true], ['My own savings', mineOwn, true]);
}

/* The proof on the same glasses: a levelled round, with these slips or in a new order */
async function proof(fresh) {
  const mine = ++act;
  if (fresh) slips = R.shuffled(R.below);
  $('seal').textContent = 'This is a demonstration. The next round has a new seal.';
  coins = R.start();
  open = [];
  cards.forEach((_, i) => face(i, false));
  view.set(coins);
  say('100', fresh ? 'Another order.' : 'The same slips.', 'This time the tap is opened after every one.', ['Play again', deal, true]);
  if (!await view.pause(500)) return;
  for (let i = 0; i < slips.length; i++) {
    open.push(i);
    face(i, true);
    coins = R.slip(coins, slips[i]);
    if (!await view.pause(130) || !await view.jump(coins, 330) || mine !== act) return;
    $('sum').textContent = show(R.total(coins));
    if (i === slips.length - 1) break;
    coins = R.level(coins);
    if (!await view.flow(coins, 330) || mine !== act) return;
  }
  say(whole(R.total(coins)), 'Always 203, in this game.', 'Six rises and six falls are promised here, so the order does not matter. Real prices promise nothing. Can you beat it by counting what is left?',
    ['Play again', deal], ['Another order', () => proof(true), true], ['My own savings', mineOwn, true]);
}

/* The same glasses for two real amounts */
const read = id => {
  const t = $(id).value.replace(/[\s']/g, '');
  // "7.000,50" and "7,000.50" are both understood; a lone mark before exactly three digits parts thousands.
  const cut = Math.max(t.lastIndexOf(','), t.lastIndexOf('.'));
  const both = t.includes(',') && t.includes('.');
  const marks = (t.match(/[.,]/g) ?? []).length;
  const parts = cut >= 0 && (both ? true : marks === 1 && t.length - cut - 1 !== 3);
  const n = parts ? t.slice(0, cut).replace(/[.,]/g, '') + '.' + t.slice(cut + 1) : t.replace(/[.,]/g, '');
  return /^\d*\.?\d+$|^\d+\.$/.test(n) && +n <= 1e12 ? +n : NaN;
};
const share = () => $('share').value / 100;
const mineBase = g => { const h = R.heights(g, share()); return Math.max(h.wild, h.calm) * 1.25; };
function fill() {
  act++;
  const g = { wild: read('wild'), calm: read('calm') };
  $('part').textContent = `Of all of it, ${$('share').value} in 100 should be wild`;
  $('share').setAttribute('aria-valuetext', `${$('share').value} in 100`);
  if (!(R.total(g) > 0)) {
    $('move').textContent = 'Write a sum in each field, in figures, such as 7000. One of them may be 0.';
    return null;
  }
  $('move').textContent = 'The wider a glass, the more belongs in it.';
  view.set(R.heights(g, share()), share(), mineBase(g), false);
  return g;
}
function mineOwn() {
  own = true;
  act++;
  $('round').hidden = $('slips').hidden = true;
  $('own').hidden = false;
  fill();
  $('move').textContent = 'These sums are made up. Write your own over them; they stay in this window.';
  document.querySelector('.play').scrollIntoView({ block: 'nearest' });
  $('wild').focus({ preventScroll: true });
  $('wild').select();
}
for (const id of ['wild', 'calm', 'share']) $(id).addEventListener('input', fill);
$('own').onsubmit = async e => {
  e.preventDefault();
  const g = fill();
  if (!g) return;
  const mine = act, to = R.level(g, share()), moved = g.wild - to.wild;
  if (Math.round(Math.abs(moved)) < 1) { $('move').textContent = 'It is level. There is nothing to do.'; return; }
  if (!await view.flow(R.heights(to, share()), 1100, mineBase(g)) || mine !== act) return;
  $('move').textContent = `Move ${whole(Math.abs(moved))} ${moved > 0 ? 'from the wild one to the calm one' : 'from the calm one to the wild one'}. Then ${whole(to.wild)} is wild and ${whole(to.calm)} calm. Look again in a month.`;
};
$('mine').onclick = mineOwn;
$('back').onclick = () => {
  $('own').hidden = true;
  $('round').hidden = $('slips').hidden = false;
  deal();
  $('acts').firstChild.focus({ preventScroll: true });
};

/* Why it grows: one pair of slips in both orders */
$('pairs').innerHTML = [[true, false], [false, true]].map(order => {
  let g = R.start(), s = '';
  for (let i = 0; i < 3; i++) {
    const x = i * 150, a = g.wild * 1.05, c = g.calm * 1.05;
    s += `<path class="l" d="M${x + 6} 118v${-a}h34v${a}zM${x + 52} 118v${-c}h34v${c}z"/><path class="w" d="M${x + 6} 6v112h34v-112M${x + 52} 6v112h34v-112"/><text class="sum" x="${x + 46}" y="149" text-anchor="middle">${R.total(g) === 112.5 ? '112½' : R.total(g)}</text>`;
    if (i < 2) {
      s += `<text x="${x + 119}" y="70" text-anchor="middle">${order[i] ? '×2' : '½'}</text>`;
      g = R.slip(i ? R.level(g) : g, order[i]);
    }
  }
  return `<svg viewBox="0 0 396 158" role="img" aria-label="${order[0] ? 'First doubled, then halved: 100, 150, 112½' : 'First halved, then doubled: 100, 75, 112½'}">${s}</svg>`;
}).join('');

deal();
