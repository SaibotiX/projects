// The reader. She is given a page of signs and nothing else: no rules, no key, no plain text.
// Every method proposes a reading; the one that explains the page best, less what its key costs,
// wins. Costs and gains are in bits, so a lucky reading of a short page is known to be a guess.
import { places, columnOrder, GAP } from './lock.js';

// How surprising each letter is after the three before it, in bits.
const surprise = (T, b) => { const out = new Float32Array(T.length); for (let i = 0; i < T.length; i += b) { let s = 0; for (let j = 0; j < b; j++) s += 10 ** (T[i + j] / 28); for (let j = 0; j < b; j++) out[i + j] = Math.log2(s) - T[i + j] / 28 * Math.log2(10); } return out; };

export function makeReader({ run, gap, meta, words }) {
  const MONO = Float64Array.from(meta.mono), LOGM = MONO.map(Math.log);
  const RUNS = surprise(run, 26), GAPS = surprise(gap, 27);
  // What a reading explains: the bits its letters would cost if their order meant nothing, less
  // what they cost as English. Disguises that hide nothing, and lucky nonsense, stay below zero.
  const gain = (t, b = 26) => {
    const S = b === 26 ? RUNS : GAPS, mod = b ** 4, c = new Float64Array(b); let h = 0, v = 0; const n = t.length;
    for (let i = 0; i < n; i++) { h = (h * b + t[i]) % mod; c[t[i]]++; v -= i > 2 ? S[h] : 4.2; }
    for (const x of c) if (x) v -= x * Math.log2(x / n);
    return v;
  };
  const pairs = q => { const c = new Map(); for (let i = 1; i < q.length; i++) { const p = q[i - 1] * 128 + q[i]; c.set(p, (c.get(p) || 0) + 1); } return coincide([...c.values()]) * Math.sqrt(q.length); };
  const dict = words.map(w => w[0]).filter(w => w.length >= 3), prob = new Map(words.map(([w, n]) => [w, Math.log(n / meta.wordTotal)]));
  const DICTBITS = Math.log2(dict.length);
  const chars = w => Uint8Array.from(w, c => c.charCodeAt(0) - 97);
  const dictN = dict.map(chars);
  const fact = n => { let b = 0; for (let i = 2; i <= n; i++) b += Math.log2(i); return b; };

  const scoreRun = t => { let h = 0, s = 0; for (let i = 0; i < t.length; i++) { h = (h * 26 + t[i]) % 456976; if (i > 2) s += run[h]; } return s; };
  const counts = (t, k = 26) => { const c = new Float64Array(k); for (const x of t) if (x >= 0) c[x]++; return c; };
  const fit = c => { let n = 0, s = 0; for (const x of c) n += x; for (let i = 0; i < 26; i++) s += c[i] * LOGM[i]; return s / (n || 1); };
  const coincide = c => { let n = 0, s = 0; for (const x of c) { n += x; s += x * (x - 1); } return n > 1 ? s / n / (n - 1) : 0; };

  // Letters without gaps, cut into words by how common the words are.
  // Also tells how likely the best cut is, which mends the last wrong letters: "fool" or "pool".
  function intoWords(s, likely) {
    const best = [0], cut = [0];
    for (let i = 1; i <= s.length; i++) {
      best[i] = -1e9;
      for (let l = 1; l <= Math.min(18, i); l++) { const p = prob.get(s.slice(i - l, i)) ?? -9 - 3.2 * l, v = best[i - l] + p; if (v > best[i]) { best[i] = v; cut[i] = l; } }
    }
    if (likely) return best[s.length];
    const out = []; for (let i = s.length; i > 0; i -= cut[i]) out.unshift(s.slice(i - cut[i], i));
    return out.join(' ');
  }
  const str = t => Array.from(t, x => String.fromCharCode(97 + x)).join('');

  // Guess which sign is which letter, change the guess a little, keep what reads more like English.
  // seq: sign numbers 0..k-1 and GAP. nulls: a sign may also mean nothing.
  function anneal(seq, k, { oneToOne, nulls, tries, steps, rng, onGlimpse }) {
    const hasGap = seq.includes(GAP), T = hasGap ? gap : run, base = hasGap ? 27 : 26, mod = base ** 4;
    const mid = (hasGap ? meta.gap.mean : meta.run.mean) - 32;
    const s = Int16Array.from(hasGap ? [GAP, ...seq, GAP] : seq), n = s.length, map = new Uint8Array(Math.max(27, k)), cnt = counts(seq, k), L = new Float64Array(27);
    const value = () => {
      let h = 0, v = 0, m = 0;
      for (let i = 0; i < n; i++) { const x = s[i] < 0 ? 26 : map[s[i]]; if (x === 26 && s[i] >= 0) continue; h = (h * base + x) % mod; if (++m > 3) v += T[h] - mid; }
      if (!oneToOne) { // many signs for one letter: without this everything becomes e and t
        L.fill(0); let N = 0; for (let i = 0; i < k; i++) if (map[i] < 26) { L[map[i]] += cnt[i]; N += cnt[i]; }
        let kl = 0; for (let i = 0; i < 26; i++) if (L[i]) kl += L[i] * (Math.log(L[i] / N) - LOGM[i]);
        v -= 26 * kl;
      }
      return v;
    };
    const order = [...Array(k).keys()].sort((a, b) => cnt[b] - cnt[a]), common = [...Array(26).keys()].sort((a, b) => MONO[b] - MONO[a]);
    let best = -Infinity, bestMap = null;
    for (let r = 0; r < tries; r++) {
      if (oneToOne) { const free = [...common]; order.forEach((x, i) => { map[x] = common[i]; }); let q = k; for (let i = k; i < 26; i++) map[i] = common[i]; for (let i = 0; i < r * 3; i++) { const a = rng() * 26 | 0, b = rng() * 26 | 0; [map[a], map[b]] = [map[b], map[a]]; } }
      else for (let i = 0; i < k; i++) { let u = rng(), l = 0; while (l < 25 && (u -= MONO[l]) > 0) l++; map[i] = l; }
      let cur = value(); const t0 = oneToOne ? 60 : 130;
      for (let i = 0; i < steps; i++) {
        const t = t0 * (1 - i / steps) ** 1.5 + 1; let a = rng() * k | 0, b, oa = map[a], ob;
        if (oneToOne) { b = rng() * 26 | 0; ob = map[b]; map[a] = ob; map[b] = oa; }
        else if (rng() < .25) { b = rng() * k | 0; ob = map[b]; map[a] = ob; map[b] = oa; }
        else { b = -1; if (nulls && rng() < .08) map[a] = 26; else { let u = rng(), l = 0; while (l < 25 && (u -= (MONO[l] + .02) / 1.52) > 0) l++; map[a] = l; } }
        if (map[a] === oa) continue;
        const v = value();
        if (v >= cur || rng() < Math.exp((v - cur) / t)) { cur = v; if (v > best) { best = v; bestMap = map.slice(); if (onGlimpse) onGlimpse(bestMap); } }
        else { map[a] = oa; if (b >= 0) map[b] = ob; }
      }
    }
    const t = []; for (const y of s) { const x = y < 0 ? 26 : bestMap[y]; if (x < 26 || y < 0) t.push(x); }
    return { bits: gain(t, base), text: t.map(x => x === 26 ? ' ' : String.fromCharCode(97 + x)).join('').trim(), gaps: hasGap, map: bestMap };
  }

  function mend(seq, k, map) {
    const read = () => { let s = ''; for (const x of seq) if (x === GAP) s += ' '; else if (map[x] < 26) s += String.fromCharCode(97 + map[x]); return s; };
    const value = () => read().split(' ').reduce((v, w) => v + intoWords(w, true), 0); let v = value();
    for (let round = 0; round < 3; round++) { let better = false; for (let x = 0; x < k; x++) if (map[x] < 26) { let keep = map[x]; for (let l = 0; l < 26; l++) if (l !== keep) { map[x] = l; const u = value(); if (u > v + 1) { v = u; keep = l; better = true; } } map[x] = keep; } if (!better) break; }
    return read();
  }

  // page: signs as written. latin: they are ordinary letters, so she knows their order.
  // effort: 1 is what she gives a page left on the table. tell(event) hears her think.
  read.intoWords = intoWords;
  return read;
  function read(page, { latin, effort = 1, rng = Math.random, tell = () => {} }) {
    const say = (text, x = {}) => tell({ kind: 'note', text, ...x });
    const ids = new Map(), seq = page.map(x => { if (x === GAP) return GAP; if (!ids.has(x)) ids.set(x, ids.size); return ids.get(x); });
    const signs = [...ids.keys()], solid = seq.filter(x => x !== GAP), n = solid.length, k = ids.size, hasGap = n < seq.length;
    const cnt = counts(solid, k), top = cnt.indexOf(Math.max(...cnt));
    const found = [];
    const offer = (how, text, bits, cost, more = {}) => { const c = { how, text, net: bits - cost, bits, cost, ...more }; found.push(c); return c.net > 12; };
    const pick = () => found.sort((a, b) => b.net - a.net)[0];
    const done = () => {
      const b = pick();
      if (!b || b.net < -2) { say('I put the page down. I tried everything I know, and nothing reads like English.'); return { read: false, best: b?.text, facts }; }
      const text = b.spaced ? b.text : intoWords(b.text), sure = b.net > 12;
      say(sure ? 'There it is.' : 'This reads like English, but the page is so short that other sentences would fit as well. I am guessing.');
      return { read: true, sure, how: b.how, key: b.key, text, map: b.map && Object.fromEntries(signs.map((s, i) => [s, b.map[i]])), facts, extra: b.extra };
    };
    const facts = { n, k, topShare: n ? cnt[top] / n : 0, topSign: signs[top], gaps: hasGap };
    if (n < 4) { say('There is hardly anything on this page.'); return { read: false, facts }; }
    say(`${n} signs, ${k} different ones.` + (hasGap ? ' And I can see where every word ends.' : ''));
    say(`The most common sign makes up ${Math.round(100 * facts.topShare)} in 100. In English e is the most common, with about 13.`, { mark: signs[top] });

    const abc = latin && signs.every(x => x < 26), L = abc ? Uint8Array.from(page.filter(x => x >= 0)) : null;
    const dirs = [['', t => t], ['back', t => t.slice().reverse()]];
    if (hasGap) dirs.push(['wordsback', t => { const o = []; let i = 0, cur = []; for (const x of [...page, GAP]) if (x === GAP) { o.push(...cur.reverse()); cur = []; } else cur.push(t[i++]); return t.constructor.from(o); }]);

    if (abc) {
      // 1. The whole alphabet moved along, or mirrored; read either way round.
      for (const [d, f] of dirs) { const t = f(L); for (let m = 0; m < 2; m++) for (let s = 0; s < 26; s++) { const p = t.map(x => m ? (51 - x - s) % 26 : (x - s + 26) % 26); offer(s || m ? 'shift' : d ? 'order' : 'plain', str(p), gain(p), 5.7 + (d ? 1.6 : 0), { key: m ? 'mirror' : s, extra: d }); } }
      if (pick().net > 12) { say(pick().how === 'shift' ? 'Move every letter along by the same number of places, 25 ways at most. I tried them all.' : 'The letters themselves are not disguised at all.'); return done(); }
      // 2. Right letters in the wrong places.
      const E = fit(MONO.map(x => x * 1000)); let sh = 0, sf = -99; const c0 = counts(L);
      for (let s = 0; s < 26; s++) { const v = fit(c0.map((_, i) => c0[(i + s) % 26])); if (v > sf) { sf = v; sh = s; } }
      if (sf > E - .28) {
        say(sh ? 'The counts are those of English with the alphabet moved along. So the letters must also stand in the wrong order.' : 'The counts are those of ordinary English: e is still e. So the letters are only in the wrong order.');
        const t = L.map(x => (x - sh + 26) % 26), sc = sh ? 4.7 : 0, buf = new Uint8Array(n);
        const undo = ord => { const pl = places(ord, n); for (let i = 0; i < n; i++) buf[pl[i]] = t[i]; return scoreRun(buf); };
        let b = -1, bo = null, bc = 0; const tryIt = (o, cost, key) => { const v = undo(o); if (v - cost * 25 > b - bc * 25 || !bo) { b = v; bo = { ...o, key }; bc = cost; } };
        for (let d = 2; d < 20 && d < n; d++) tryIt({ kind: 'fence', n: d }, 5, d + ' rows');
        const perm = (a, i, c) => { if (i === a.length) return tryIt({ kind: 'columns', cols: a }, c + 3, a.length + ' columns'); for (let j = i; j < a.length; j++) { const p = a.slice(); [p[i], p[j]] = [p[j], p[i]]; perm(p, i + 1, c); } };
        for (let c = 2; c <= 6 && c < n; c++) perm([...Array(c).keys()], 0, fact(c));
        const seen = new Set(); say('I try every word in the dictionary as the word above the columns.');
        for (const w of dict) { const o = columnOrder(w), q = o.join(); if (w.length < n && !seen.has(q)) { seen.add(q); tryIt({ kind: 'columns', cols: o }, DICTBITS + 2, w); } }
        offer('order', str((undo(bo), buf)), gain(buf), bc + sc, { key: bo.key, extra: bo.kind });
        if (pick().net <= 12) for (let c = 7; c <= Math.min(14, n / 6); c++) { // too many ways to try all: improve step by step
          let B = -1, BO; for (let r = 0; r < 24 * effort; r++) {
            let o = [...Array(c).keys()].sort(() => rng() - .5), v = undo({ kind: 'columns', cols: o }), still = 0;
            while (still < 250) { const p = o.slice(), i = rng() * c | 0, j = rng() * c | 0; const u0 = rng(); if (u0 < .4) [p[i], p[j]] = [p[j], p[i]]; else if (u0 < .7) p.splice(j, 0, ...p.splice(i, 1)); else p.splice(j, 0, ...p.splice(i, 2 + rng() * 3 | 0)); const u = undo({ kind: 'columns', cols: p }); if (u > v) { v = u; o = p; still = 0; } else still++; }
            if (v > B) { B = v; BO = o; }
          }
          if (offer('order', str((undo({ kind: 'columns', cols: BO }), buf)), gain(buf), fact(c) + 4 + sc, { key: c + ' columns', extra: 'columns' })) break;
        }
        if (pick().net > 12) return done();
      }
    }
    // 3. One sign for one letter. Also with alphabets that begin with a word.
    if (abc) for (const [d, f] of dirs) {
      const t = f(L).subarray(0, 160), inv = new Uint8Array(26); let b = -1, bw;
      for (let i = 0; i < dictN.length; i++) { let m = 0, q = 0; for (const c of dictN[i]) if (!(m >> c & 1)) { m |= 1 << c; inv[c] = q++; } for (let c = 0; c < 26; c++) if (!(m >> c & 1)) inv[c] = q++; let h = 0, s = 0; for (let j = 0; j < t.length; j++) { h = (h * 26 + inv[t[j]]) % 456976; if (j > 2) s += run[h]; } if (s > b) { b = s; bw = i; } }
      const alpha = [...new Set([...dictN[bw], ...Array(26).keys()])], p = f(L).map(x => alpha.indexOf(x));
      if (offer('dictswap', str(p), gain(p), DICTBITS + 1.6, { key: dict[bw], extra: d })) { say(`I wrote the alphabet with a word in front, for every word in the dictionary. The word is "${dict[bw]}".`); return done(); }
    }
    let shown = 0; const glimpse = m => { const now = Date.now(); if (now - shown > 60) { shown = now; tell({ kind: 'glimpse', map: Object.fromEntries(signs.map((s, i) => [s, m[i]])) }); } };
    const cut = seq.slice(0, 900), steps = Math.round(9000 * effort);
    if (k <= 26) {
      say(hasGap ? 'If each sign is always the same letter, short words give it away: one sign alone is a or I, and the most common three are "the".' : 'If each sign is always the same letter, I can guess, read, and mend the guess until it turns into words.');
      for (const [d] of dirs) {
        let t = cut; if (d === 'back') t = cut.slice().reverse(); if (d === 'wordsback') { t = []; let c = []; for (const x of [...cut, GAP]) if (x === GAP) { t.push(...c.reverse(), GAP); c = []; } else c.push(x); t.pop(); }
        const r = anneal(t, k, { oneToOne: true, tries: n < 90 ? 10 : 6, steps, rng, onGlimpse: d ? null : glimpse });
        offer('swap', r.text, r.bits, Math.min(88, k * 4.2) + (d ? 1.6 : 0), { spaced: r.gaps, map: d ? null : r.map, extra: d, r });
      }
      if (pick().net > 12) { finish(pick().r, pick().extra); return done(); }
    }
    function finish(r, d) { // the page may be longer than the part she worked on
      if (seq.length <= cut.length) return; const b = pick(); if (d) return;
      b.text = seq.map(x => x === GAP ? ' ' : r.map[x] === 26 ? '' : String.fromCharCode(97 + r.map[x])).join('');
    }
    // 4. A keyword that runs along under the text.
    if (abc && n > 12) {
      say('No single alphabet works. Perhaps several take turns, one for each letter of a keyword.');
      const t = L, half = t.subarray(0, 140); let b = -1, bw;
      for (let i = 0; i < dictN.length; i++) { const w = dictN[i]; let h = 0, s = 0; for (let j = 0, q = 0; j < half.length; j++) { h = (h * 26 + (half[j] - w[q] + 26) % 26) % 456976; if (++q === w.length) q = 0; if (j > 2) s += run[h]; } if (s > b) { b = s; bw = i; } }
      const by = w => t.map((x, i) => (x - w[i % w.length] + 26) % 26);
      if (offer('dictkey', str(by(dictN[bw])), gain(by(dictN[bw])), DICTBITS, { key: dict[bw] })) { say(`I tried every word in the dictionary as the keyword. It is "${dict[bw]}".`); return done(); }
      for (let p = 2; p <= Math.min(24, n / 6); p++) {
        const w = Array.from({ length: p }, (_, j) => { const c = new Float64Array(26); for (let i = j; i < n; i += p) c[t[i]]++; let B = -1e9, q = 0; for (let s = 0; s < 26; s++) { let v = 0; for (let i = 0; i < 26; i++) v += c[(i + s) % 26] * LOGM[i]; if (v > B) { B = v; q = s; } } return q; });
        let v = scoreRun(by(w)); for (let go = true; go;) { go = false; for (let j = 0; j < p; j++) for (let s = 0; s < 26; s++) { const o = w[j]; w[j] = s; const u = scoreRun(by(w)); if (u > v) { v = u; go = true; } else w[j] = o; } }
        if (offer('repeat', str(by(w)), gain(by(w)), p * 4.7, { key: str(w), extra: p })) { say(`The keyword comes round again every ${p} letters. Every ${p}th sign on its own is a simple page, so I solve ${p} simple pages.`); return done(); }
      }
    }
    // 4b. The same over an alphabet she does not know, either signs without any order or letters
    // mixed up before the keyword moved them: find alphabet and keyword together.
    if (k <= 26 && k > 18 && n > 90 && !(abc && n < 150) && coincide(cnt) < .06) { // more alike than that is one alphabet only
      const col = p => { let s = 0; for (let j = 0; j < p; j++) s += coincide(counts(solid.filter((_, i) => i % p === j), k)); return s / p; };
      const base = coincide(cnt), ps = []; for (let p = 2; p <= Math.min(12, n / 20); p++) ps.push([(col(p) - base) * Math.sqrt(n / p), p]);
      ps.sort((a, b) => b[0] - a[0]);
      if (ps.length) say('Perhaps a keyword changes the meaning of every sign as it goes along. Then signs at equal distances belong together.');
      const t = Uint8Array.from((abc ? L : solid).slice(0, 350)), N = t.length;
      for (const [, p] of ps.slice(0, 2)) for (let r = 0; r < (abc ? 6 : n < 300 ? 9 : 18) * effort; r++) {
        const T = Uint8Array.from(Array(26).keys()), w = new Uint8Array(p).map(() => rng() * 26 | 0), S = Math.round(70000 * effort); for (let i = 25; i > 0; i--) { const j = rng() * (i + 1) | 0; [T[i], T[j]] = [T[j], T[i]]; }
        const val = () => { let hh = 0, s = 0; for (let i = 0, q = 0; i < N; i++) { let x; if (abc) { x = t[i] - w[q]; x = T[x < 0 ? x + 26 : x]; } else { x = T[t[i]] - w[q]; if (x < 0) x += 26; } if (++q === p) q = 0; hh = (hh * 26 + x) % 456976; if (i > 2) s += run[hh]; } return s; };
        // Signs without order: first place the alphabet so that the counts of every column, moved
        // along as one, look like English. Only then does reading by neighbours find its way.
        if (!abc) {
          const C = Array.from({ length: p }, () => new Float64Array(26)); for (let i = 0; i < n; i++) C[i % p][solid[i]]++;
          const fitAll = () => { let s = 0; for (let j = 0; j < p; j++) { let m = -1e9, c = C[j]; for (let q = 0; q < 26; q++) { let u = 0; for (let i = 0; i < 26; i++) if (c[i]) u += c[i] * LOGM[(T[i] - q + 26) % 26]; if (u > m) { m = u; w[j] = q; } } s += m; } return s; };
          const S1 = Math.round(20000 * effort), old = new Uint8Array(26);
          let f = fitAll(), F = f, FT = T.slice();
          for (let i = 0; i < S1; i++) {
            const temp = n / 18 * (1 - i / S1) ** 2 + .3, a = rng() * 26 | 0, b = rng() * 26 | 0; if (a === b) continue; old.set(T);
            if (rng() < .5) { T[a] = old[b]; T[b] = old[a]; } // two signs change places, or one moves and the others close up
            else { const from = old[a], to = old[b]; for (let x = 0; x < 26; x++) { const v = old[x]; T[x] = v === from ? to : from < to && v > from && v <= to ? v - 1 : from > to && v < from && v >= to ? v + 1 : v; } }
            const z = fitAll();
            if (z >= f || rng() < Math.exp((z - f) / temp)) { f = z; if (f > F) { F = f; FT = T.slice(); } } else T.set(old);
          }
          T.set(FT); fitAll();
        }
        const hot = abc ? 220 : 60;
        let v = val(), B = v, BT = T.slice(), Bw = w.slice();
        for (let i = 0; i < S; i++) {
          const temp = hot * (1 - i / S) ** 1.5 + 2, u = rng(); let a, b, o;
          if (u < .85) { a = rng() * 26 | 0; b = rng() * 26 | 0; o = T[a]; T[a] = T[b]; T[b] = o; } else { a = rng() * p | 0; o = w[a]; w[a] = rng() * 26 | 0; }
          const z = val();
          if (z >= v || rng() < Math.exp((z - v) / temp)) { v = z; if (v > B) { B = v; BT = T.slice(); Bw = w.slice(); } } else if (u < .85) { o = T[a]; T[a] = T[b]; T[b] = o; } else w[a] = o;
        }
        const out = abc ? Array.from(L, (x, i) => BT[(x - Bw[i % p] + 26) % 26]) : solid.map((x, i) => (BT[x] - Bw[i % p] + 26) % 26);
        if (offer('repeat', str(out), gain(out), Math.min(88, k * 4.2) + p * 4.7, { extra: p })) { say(`Every ${p}th sign belongs together, so the keyword has ${p} letters. Then alphabet and keyword fell into place together.`); return done(); }
      }
    }
    // 5. Junk at regular places.
    if (n > 30) {
      say('Perhaps not every sign means something. I strike out every second, every third, every fourth ...');
      const cand = [];
      for (let m = 2; m <= 7; m++) for (let o = 0; o < m; o++) {
        const keep = seq.length ? strike(page, m, o) : [], q = keep.filter(x => x >= 0);
        if (abc) { const t = Uint8Array.from(q); for (let s = 0; s < 26; s++) { const p = t.map(x => (x - s + 26) % 26); offer('every', str(p), gain(p), 5 + 4.7, { extra: m }); } }
        cand.push({ m, keep, pairs: pairs(q) });
      }
      if (pick()?.net > 12) { say(`Every ${pick().extra === 2 ? '2nd' : pick().extra === 3 ? '3rd' : pick().extra + 'th'} sign is rubbish.`); return done(); }
      cand.sort((a, b) => b.pairs - a.pairs); // with the rubbish gone, true neighbours meet again and repeat
      for (const c of cand.slice(0, 8)) {
        const i2 = new Map(), s2 = c.keep.slice(0, 700).map(x => { if (x === GAP) return x; if (!i2.has(x)) i2.set(x, i2.size); return i2.get(x); }); if (i2.size > 26) continue;
        const r = anneal(s2, i2.size, { oneToOne: true, tries: 3, steps: steps * .7 | 0, rng });
        if (offer('every', r.text, r.bits, Math.min(88, i2.size * 4.2) + 5, { spaced: r.gaps, extra: c.m })) { say('Strike out one sign in every ' + c.m + ', and the rest is a simple page.'); return done(); }
      }
    }
    // 6. Swapped letters in the wrong order: pairs of signs that come again show the right order.
    if (k <= 26 && !hasGap && n > 60) {
      say('Swapped and also mixed up? When the order is right, the same pairs of signs come again more often.');
      const pc = new Int32Array(676), buf = new Int16Array(n), res = [], seen = new Set();
      const tryIt = (o, cost, key) => { const pl = places(o, n); for (let i = 0; i < n; i++) buf[pl[i]] = solid[i]; pc.fill(0); let v = 0; for (let i = 1; i < n; i++) v += 2 * pc[buf[i - 1] * 26 + buf[i]]++; res.push([v, o, cost, key]); };
      for (let d = 2; d < 16; d++) tryIt({ kind: 'fence', n: d }, 5, d + ' rows');
      const perm = (a, i) => { if (i === a.length) return tryIt({ kind: 'columns', cols: a }, fact(a.length) + 3, a.length + ' columns'); for (let j = i; j < a.length; j++) { const p = a.slice(); [p[i], p[j]] = [p[j], p[i]]; perm(p, i + 1); } };
      for (let c = 2; c <= 6; c++) perm([...Array(c).keys()], 0);
      for (const w of dict) { const o = columnOrder(w), q = o.join(); if (!seen.has(q)) { seen.add(q); tryIt({ kind: 'columns', cols: o }, DICTBITS + 2, w); } }
      res.sort((a, b) => b[0] - a[0]);
      for (const [, o, cost, key] of res.slice(0, 10)) {
        const pl = places(o, n), t = []; for (let i = 0; i < n; i++) t[pl[i]] = solid[i];
        const r = anneal(t.slice(0, 700), k, { oneToOne: true, tries: 3, steps: steps * .7 | 0, rng });
        if (offer('swaporder', r.text, r.bits, Math.min(88, k * 4.2) + cost, { key, extra: o.kind })) { say('Putting the signs back in order first made the rest easy.'); return done(); }
      }
    }
    // 7. Several signs for one letter, signs for nothing, signs for whole words.
    if (n > 40) {
      say(k > 26 ? `${k} different signs are too many for one alphabet. So some letters have several signs, or some signs mean nothing.` : 'Perhaps some signs mean nothing at all.');
      const t = seq.slice(0, 700), tries = Math.max(2, Math.round(5 * effort));
      for (const nulls of [false, true]) for (let i = 0; i < tries; i++) {
        const r = anneal(t, k, { nulls, tries: 1, steps: Math.round(60000 * effort), rng, onGlimpse: glimpse });
        if (offer('crowd', r.text, r.bits, k * 4.2 + (nulls ? 6 : 0), { spaced: r.gaps, map: r.map, extra: r.map.subarray(0, k).filter(x => x === 26).length })) { const b = pick(); if (n <= 500) b.text = mend(seq, k, r.map); else if (seq.length > 700) b.text = seq.map(x => x === GAP ? ' ' : r.map[x] === 26 ? '' : String.fromCharCode(97 + r.map[x])).join(''); return done(); }
      }
    }
    return done();
  }
}
const strike = (page, m, o) => { let c = 0; return page.filter(x => x === GAP || c++ % m !== o); };

// One pad page used twice: the pad cancels out and leaves the difference of two sentences.
// Keeps the few thousand best beginnings of both at once. A beginning is good when both sides go
// on like English letters and are cut into known words; a word she does not know costs extra.
export function readTwice(a, b, { run, meta, words }, width = 3000) {
  const n = Math.min(a.length, b.length), S = surprise(run, 26), L2 = Math.log2, UNKNOWN = 1;
  // Tree of all words. node 0: between words; node 1: inside an unknown word.
  const kids = [new Int32Array(26), null], mass = [0, 0], ends = [0, 0]; let all = 0;
  for (const [w, c] of words) { let p = 0; all += c; for (const l of w) { const x = l.charCodeAt(0) - 97; kids[p] ||= new Int32Array(26); if (!kids[p][x]) { kids[p][x] = mass.length; mass.push(0); ends.push(0); kids.push(null); } p = kids[p][x]; mass[p] += c; } ends[p] += c; }
  mass[0] = all;
  const steps = (node, x) => { // ways to go on with letter x: [next node, bits]
    const out = [], at = (from, cost) => { const k = kids[from]?.[x]; if (k) out.push([k, cost + L2(mass[from] / mass[k])]); };
    if (node === UNKNOWN) { out.push([UNKNOWN, 5]); at(0, 5); return out; }
    if (node) { at(node, 0); if (ends[node]) { const e = L2(mass[node] / ends[node]); at(0, e); out.push([UNKNOWN, e + 16]); } } else { at(0, 0); out.push([UNKNOWN, 16]); }
    return out;
  };
  const memo = new Map(), go = (node, x) => { const k = node * 26 + x; let v = memo.get(k); if (!v) memo.set(k, v = steps(node, x)); return v; };
  let beam = [{ s: 0, h: 0, g: 0, p: 0, q: 0, up: null, x: 0 }];
  for (let i = 0; i < n; i++) {
    const d = (a[i] - b[i] + 26) % 26, best = new Map();
    for (const c of beam) for (let x = 0; x < 26; x++) {
      const y = (x - d + 26) % 26, h = (c.h * 26 + x) % 456976, g = (c.g * 26 + y) % 456976, near = i > 2 ? .5 * (S[h] + S[g]) : 0;
      for (const [p, cp] of go(c.p, x)) for (const [q, cq] of go(c.q, y)) {
        const s = c.s + near + cp + cq, same = ((h % 17576) * 17576 + g % 17576) + ',' + p + ',' + q, o = best.get(same);
        if (!o) best.set(same, { s, h, g, p, q, up: c, x }); else if (s < o.s) { o.s = s; o.up = c; }
      }
    }
    beam = [...best.values()].sort((p, q) => p.s - q.s).slice(0, width);
  }
  const out = []; for (let q = beam[0]; q.up; q = q.up) out.unshift(q.x);
  return [out, out.map((x, i) => (x - (a[i] - b[i]) + 52) % 26)];
}

// Share of the true letters that stand in the reading, counted by the fewest changes between them.
export function howMuch(truth, reading) {
  const a = truth.toLowerCase().replace(/\[[^\]]*\]/g, '').replace(/[^a-z]/g, ''), b = reading.replace(/[^a-z]/g, '');
  if (!a.length) return 0; let p = Uint16Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) { const c = new Uint16Array(b.length + 1); c[0] = i; for (let j = 1; j <= b.length; j++) c[j] = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] !== b[j - 1])); p = c; }
  return Math.max(0, 1 - p[b.length] / a.length);
}
