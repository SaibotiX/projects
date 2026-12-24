// Folds and dates. Knows nothing of the page.

/** A strip of n pictures: in picture lo the thing is not there yet, in picture hi it is. */
export const strip = n => ({n, lo: 0, hi: n - 1, steps: [], out: new Set()});

/** The picture to look at next: the one nearest the middle that can still tell something. */
export function middle(s) {
  const c = (s.lo + s.hi) / 2;
  for (let d = 0; d <= s.hi - s.lo; d++) for (const i of [Math.floor(c) - d, Math.floor(c) + d + 1])
    if (i > s.lo && i < s.hi && !s.out.has(i)) return i;
  return null;
}

/** say: "no" (not yet), "yes" (already) or "skip" (cannot tell); near(i) names pictures as useless as i. */
export function answer(s, say, near = i => [i]) {
  const m = middle(s), step = {m, say, lo: s.lo, hi: s.hi, out: []};
  if (m === null) throw new Error('nothing left to fold');
  if (say === 'no') s.lo = m;
  else if (say === 'yes') s.hi = m;
  else { step.out = [...new Set([m, ...near(m)])].filter(i => !s.out.has(i)); step.out.forEach(i => s.out.add(i)); }
  s.steps.push(step);
  return step;
}

export function undo(s) {
  const p = s.steps.pop();
  if (p) { s.lo = p.lo; s.hi = p.hi; p.out.forEach(i => s.out.delete(i)); }
  return p;
}

/** Looks that folded something, and whether one end was never contradicted: then the change may lie outside. */
export function verdict(s) {
  const folds = s.steps.filter(p => p.say !== 'skip');
  return {looks: s.steps.length, folds,
    outside: !folds.length ? null : folds.every(p => p.say === 'yes') ? 'before' : folds.every(p => p.say === 'no') ? 'after' : null};
}

export const DAY = 864e5;
const MONTHS = 'January February March April May June July August September October November December'.split(' ');
const WEEK = 'Sunday Monday Tuesday Wednesday Thursday Friday Saturday'.split(' ');
const two = v => String(v).padStart(2, '0');
export const parts = t => { const d = new Date(t); return {y: d.getUTCFullYear(), m: d.getUTCMonth(), d: d.getUTCDate(),
  week: WEEK[d.getUTCDay()], month: MONTHS[d.getUTCMonth()], time: two(d.getUTCHours()) + ':' + two(d.getUTCMinutes())}; };
export const long = t => { const p = parts(t); return `${p.d} ${p.month} ${p.y}`; };

/** The answer in words, for two neighbouring pictures at times a and b. */
export function between(a, b) {
  const p = parts(a), q = parts(b);
  if (long(a) === long(b)) return {big: long(a), small: p.time === q.time ? 'It happened at ' + p.time : `It happened between ${p.time} and ${q.time}`};
  const from = p.y !== q.y ? long(a) : p.m !== q.m ? `${p.d} ${p.month}` : String(p.d);
  return {big: `${from} and ${long(b)}`, small: 'It happened between'};
}

const plain = s => s.toLowerCase().replace(/[‘’´`]/g, "'").replace(/[“”„«»]/g, '"').replace(/\s+/g, ' ').trim();

/** Where the words stand in the lines of a page: {at, exact}, or null. exact: word for word; otherwise most of them. */
export function find(lines, words) {
  const want = plain(words).replace(/^"|"$/g, ''), each = want.match(/[\p{L}\p{N}']+/gu) ?? [];
  if (!each.length) return null;
  let at = lines.findIndex(l => plain(l).includes(want));
  if (at >= 0) return {at, exact: true};
  let best = 0;
  if (each.length > 2) lines.forEach((l, i) => { const has = new Set(plain(l).match(/[\p{L}\p{N}']+/gu)), k = each.filter(w => has.has(w)).length / each.length; if (k > best) { best = k; at = i; } });
  return best >= .7 ? {at, exact: false} : null;
}

/** Where to open a page that lacks the words: beside a line that stood next to them in another version. */
export function beside(lines, other, at) {
  for (let d = 1; d < 9; d++) for (const k of [at - d, at + d]) {
    const i = k >= 0 && k < other.length && other[k].length > 3 ? lines.indexOf(other[k]) : -1; if (i >= 0) return k < at ? i : Math.max(0, i - 1); }
  return 0;
}

/** 14 digits of the Archive as a moment. */
export const moment = d => stamp(d.slice(0, 4), d.slice(4, 6), d.slice(6, 8), d.slice(8, 10), d.slice(10, 12), d.slice(12, 14));

function stamp(y, mo, d, h = 12, mi = 0, s = 0) {
  const t = Date.UTC(+y, mo - 1, +d, +h, +mi, +s), back = new Date(t);
  return +y >= 1970 && back.getUTCMonth() === mo - 1 && back.getUTCDate() === +d && +h < 24 && +mi < 60 ? t : null;
}

/** The moment the camera wrote into the file (Exif DateTimeOriginal), or null. Takes the start of the file. */
export function cameraDate(buffer) {
  const b = new Uint8Array(buffer), v = new DataView(buffer);
  for (let i = 0; i + 14 < b.length; i++) {
    if (b[i] !== 69 || b[i + 1] !== 120 || b[i + 2] !== 105 || b[i + 3] !== 102 || b[i + 4] || b[i + 5]) continue;
    const base = i + 6, little = b[base] === 73;
    if (!(little && b[base + 1] === 73) && !(b[base] === 77 && b[base + 1] === 77)) continue;
    try {
      const look = (at, want) => { for (let k = 0, n = v.getUint16(at, little); k < n; k++) {
        const e = at + 2 + 12 * k; if (v.getUint16(e, little) === want) return v.getUint32(e + 8, little); } return null; };
      const sub = look(base + v.getUint32(base + 4, little), 0x8769);
      const at = sub && (look(base + sub, 0x9003) ?? look(base + sub, 0x9004));
      if (at) { const m = /^(\d{4}):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)/.exec(String.fromCharCode(...b.subarray(base + at, base + at + 19)));
        if (m) return stamp(...m.slice(1)); }
    } catch (e) { if (!(e instanceof RangeError)) throw e; } // cut off or damaged: the file has no readable date
  }
  return null;
}

/** A date in a file name, such as IMG_20240314_101500.jpg or 2024-03-14.png, or null. */
export function nameDate(name) {
  const m = /(?<!\d)((?:19|20)\d\d)([-_.]?)(\d\d)\2(\d\d)(?:[-_ T.](?:at )?(\d\d)[-_.:]?(\d\d)(?:[-_.:]?(\d\d))?|(?!\d))/.exec(name);
  return m ? stamp(m[1], m[3], m[4], m[5], m[6], m[7]) : null;
}
