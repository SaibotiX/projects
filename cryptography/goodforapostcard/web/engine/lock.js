// A secret writing is a small set of moves a person can do by hand, always in this order:
// names -> swap -> keyword -> order -> crowd -> junk -> gaps. seal() does them, open() undoes them.
// A page is a list of sign numbers: 0-25 stand for the letters, higher ones for extra signs, GAP
// is a gap between words. Every random choice comes from the rng given, never from here.
export const GAP = -1, EXTRA = 26, NAMES = 60; // names use signs 60..., crowd and junk 26...59
export const PLAIN = { names: [], swap: { kind: 'none' }, keyword: '', order: { kind: 'none' }, crowd: 0, junk: { kind: 'none' }, gaps: 'keep', signs: 'latin' };
// Common English letters first: the crowd of extra signs goes to them.
const SHARE = [8.2, 1.5, 2.8, 4.3, 12.7, 2.2, 2, 6.1, 7, .15, .8, 4, 2.4, 6.7, 7.5, 1.9, .1, 6, 6.3, 9.1, 2.8, 1, 2.4, .15, 2, .07];

export const clean = s => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/['’]/g, '').replace(/[^a-z]+/g, ' ').trim();
export const letters = s => clean(s).replace(/ /g, '');
const nums = s => [...s].map(c => c.charCodeAt(0) - 97);

export function swapTable(swap) { // plain letter -> written letter
  const id = [...Array(26).keys()];
  if (swap.kind === 'shift') return id.map(i => (i + (+swap.n || 0) + 26) % 26);
  if (swap.kind === 'mirror') return id.map(i => 25 - i);
  if (swap.kind === 'word') return [...new Set([...nums(letters(swap.word || '')), ...id])];
  if (swap.kind === 'mixed') return swap.table;
  return id;
}
export function mixedTable(rng) {
  const t = [...Array(26).keys()];
  for (let i = 25; i > 0; i--) { const j = Math.floor(rng() * (i + 1)); [t[i], t[j]] = [t[j], t[i]]; }
  return t;
}
export function crowdTable(n) { // letter -> all signs that stand for it
  const t = [...Array(26).keys()].map(i => [i]);
  for (let k = 0; k < n; k++) {
    let b = 0; for (let i = 1; i < 26; i++) if (SHARE[i] / t[i].length > SHARE[b] / t[b].length) b = i;
    t[b].push(EXTRA + k);
  }
  return t;
}
export const JUNK_SIGNS = 4;
export const junkSigns = rules => Array.from({ length: JUNK_SIGNS }, (_, i) => EXTRA + rules.crowd + i);
export const columnOrder = word => { const n = nums(letters(word)); return n.map((_, i) => i).sort((a, b) => n[a] - n[b] || a - b); };

// Where the sign written at place i comes from.
export function places(order, n) {
  const id = [...Array(n).keys()];
  if (order.kind === 'back') return id.reverse();
  if (order.kind === 'fence') {
    const d = Math.max(2, +order.n || 2), rows = Array.from({ length: d }, () => []);
    id.forEach(i => { const m = i % (2 * d - 2); rows[m < d ? m : 2 * d - 2 - m].push(i); });
    return rows.flat();
  }
  if (order.kind === 'columns') {
    const o = Array.isArray(order.cols) ? order.cols : columnOrder(order.word || ''), c = o.length;
    if (c < 2) return id;
    return o.flatMap(k => { const r = []; for (let i = k; i < n; i += c) r.push(i); return r; });
  }
  return id;
}
// Words turned round one by one can only be turned back where their ends are seen.
export const keepsGaps = r => r.order.kind === 'wordsback' || (r.gaps === 'keep' && !['fence', 'columns'].includes(r.order.kind));

function tokens(text, rules) {
  const names = rules.names.map(letters), out = [];
  for (const w of clean(text).split(' ').filter(Boolean)) {
    if (out.length) out.push(GAP);
    const k = names.indexOf(w);
    if (k >= 0 && w) out.push(NAMES + k); else out.push(...nums(w));
  }
  return out;
}
export function seal(text, rules, rng) {
  const sw = swapTable(rules.swap), key = nums(letters(rules.keyword)), crowd = crowdTable(rules.crowd), keep = keepsGaps(rules);
  let t = tokens(text, rules), k = 0;
  t = t.map(x => x < 0 || x >= 26 ? x : (sw[x] + (key.length ? key[k++ % key.length] : 0)) % 26);
  if (rules.order.kind === 'wordsback') { const w = []; let cur = []; for (const x of [...t, GAP]) if (x === GAP) { w.push(...cur.reverse(), GAP); cur = []; } else cur.push(x); w.pop(); t = w; }
  if (!keep) t = t.filter(x => x !== GAP);
  if (['back', 'fence', 'columns'].includes(rules.order.kind)) t = places(rules.order, t.length).map(i => t[i]);
  t = t.map(x => x < 0 || x >= 26 ? x : crowd[x][Math.floor(rng() * crowd[x].length)]);
  if (rules.junk.kind === 'signs') { const j = junkSigns(rules), o = []; for (const x of t) { if (rng() < .15) o.push(j[Math.floor(rng() * j.length)]); o.push(x); } t = o; }
  if (rules.junk.kind === 'every') { // the junk is drawn from the signs on the page, so it does not stand out by itself
    const pool = t.filter(x => x !== GAP), o = []; let c = 0;
    for (const x of t) { o.push(x); if (x !== GAP && ++c % (rules.junk.n - 1) === 0) o.push(pool[Math.floor(rng() * pool.length)]); }
    t = o;
  }
  return t;
}
export function open(page, rules) {
  let t = [...page];
  if (rules.junk.kind === 'signs') { const j = new Set(junkSigns(rules)); t = t.filter(x => !j.has(x)); }
  if (rules.junk.kind === 'every') { let c = 0; t = t.filter(x => x === GAP || ++c % rules.junk.n !== 0); }
  const back = new Map(); crowdTable(rules.crowd).forEach((s, l) => s.forEach(x => back.set(x, l)));
  t = t.map(x => x < 0 || x >= NAMES ? x : back.get(x));
  if (['back', 'fence', 'columns'].includes(rules.order.kind)) { const r = []; places(rules.order, t.length).forEach((from, i) => { r[from] = t[i]; }); t = r; }
  if (rules.order.kind === 'wordsback') { const w = []; let cur = []; for (const x of [...t, GAP]) if (x === GAP) { w.push(...cur.reverse(), GAP); cur = []; } else cur.push(x); w.pop(); t = w; }
  const sw = swapTable(rules.swap), un = []; sw.forEach((c, p) => { un[c] = p; });
  const key = nums(letters(rules.keyword)); let k = 0;
  return t.map(x => x === GAP ? ' ' : x >= NAMES ? '[' + rules.names[x - NAMES] + ']' : String.fromCharCode(97 + un[((x - (key.length ? key[k++ % key.length] : 0)) % 26 + 26) % 26])).join('');
}
export function randomRng(seed) { // small repeatable generator, for tests and for trying lengths
  let a = seed >>> 0;
  return () => { a = (a + 0x6D2B79F5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
