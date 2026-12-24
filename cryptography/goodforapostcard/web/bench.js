// A page of signs on which a person writes letters above the signs, the way Aunt Odile does.
import { face } from './signs.js';
export function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (k.startsWith('on')) e[k] = v; else if (k === 'html') throw new Error('no markup from data'); else if (v === true) e.setAttribute(k, ''); else if (v !== false && v != null) e.setAttribute(k, v);
  e.append(...kids.flat(Infinity).filter(x => x != null && x !== false)); return e;
}
export function showPage(page, faceOf) { // returns the element and a way to write letters above
  const cells = page.map(x => x < 0 ? h('span', { class: 'cell hole' }) : h('span', { class: 'cell' }, h('b'), face(faceOf(x))));
  const el = h('div', { class: 'page', role: 'img', 'aria-label': 'A page of ' + page.filter(x => x >= 0).length + ' signs' }, cells);
  return { el,
    byMap: m => page.forEach((x, i) => { if (x >= 0) cells[i].firstChild.textContent = m[x] == null ? '' : m[x] === 26 ? '·' : String.fromCharCode(97 + m[x]); }),
    inTurn: t => { let k = 0; page.forEach((x, i) => { if (x >= 0) cells[i].firstChild.textContent = t[k++] || ''; }); },
    light: s => page.forEach((x, i) => { if (x >= 0) cells[i].classList.toggle('lit', x === s); }) };
}
export function bench(page, faceOf, { solved, hint } = {}) {
  const guess = {}, count = new Map(); page.forEach(x => { if (x >= 0) count.set(x, (count.get(x) || 0) + 1); });
  const order = [...count.keys()].sort((a, b) => count.get(b) - count.get(a)); let sel = order[0];
  const cells = page.map(x => x < 0 ? h('span', { class: 'cell hole' }) : h('button', { class: 'cell', tabindex: '-1', 'aria-label': 'choose this sign', onclick: () => choose(x) }, h('b'), face(faceOf(x))));
  const tally = order.map(x => h('button', { onclick: () => choose(x), 'aria-label': 'sign that stands ' + count.get(x) + ' times on the page' }, h('b'), face(faceOf(x)), h('small', {}, count.get(x))));
  const draw = () => {
    page.forEach((x, i) => { if (x < 0) return; cells[i].classList.toggle('sel', x === sel); cells[i].firstChild.textContent = guess[x] || ''; });
    order.forEach((x, i) => { tally[i].setAttribute('aria-pressed', x === sel); tally[i].firstChild.textContent = guess[x] || ''; });
    if (solved) solved(guess);
  };
  const choose = x => { sel = x; draw(); };
  const put = c => { guess[sel] = c; const next = order.slice(order.indexOf(sel) + 1).concat(order).find(x => !guess[x]); if (next != null && c) sel = next; draw(); };
  const el = h('div', { tabindex: '0', 'aria-label': 'Choose a sign, then type a letter', onkeydown: e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (/^[a-z]$/i.test(e.key)) { put(e.key.toLowerCase()); e.preventDefault(); }
    if (e.key === 'Backspace' || e.key === 'Delete') { guess[sel] = ''; draw(); e.preventDefault(); }
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { sel = order[(order.indexOf(sel) + (e.key === 'ArrowRight' ? 1 : order.length - 1)) % order.length]; draw(); e.preventDefault(); }
  } }, h('div', { class: 'page' }, cells),
    h('p', { class: 'small', style: 'margin-top:12px' }, 'Every sign on the page, the most common first. Choose one and type the letter you think it is.'),
    h('div', { class: 'tally' }, tally),
    h('div', { class: 'keys' }, [...'abcdefghijklmnopqrstuvwxyz'].map(c => h('button', { tabindex: '-1', onclick: () => put(c) }, c)), h('button', { tabindex: '-1', onclick: () => put('·') }, 'means nothing'), h('button', { tabindex: '-1', onclick: () => { guess[sel] = ''; draw(); } }, 'rub out'), hint && h('button', { onclick: () => { const g = hint(sel); if (g) { guess[sel] = g; draw(); } } }, 'Tell me this one')));
  draw(); return { el, guess };
}
