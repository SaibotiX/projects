// Aunt Odile works here, away from the page. A message holds the signs and nothing about the rules.
import { makeReader, readTwice, howMuch } from './engine/reader.js';
import { seal } from './engine/lock.js';
import { SAMPLES } from './engine/samples.js';

const get = async (f, as) => { const r = await fetch('data/' + f); if (!r.ok) throw new Error('data/' + f + ' did not load'); return r[as](); };
const ready = (async () => {
  const [run, gap, meta, words] = await Promise.all([get('run.bin', 'arrayBuffer'), get('gap.bin', 'arrayBuffer'), get('meta.json', 'json'), get('words.txt', 'text')]);
  const d = { run: new Uint8Array(run), gap: new Uint8Array(gap), meta, words: words.split('\n').map(l => { const [w, n] = l.split(' '); return [w, +n]; }) };
  return { d, read: makeReader(d) };
})();
const dice = () => crypto.getRandomValues(new Uint32Array(1))[0] / 4294967296;
const cut = (text, n) => { let c = 0, o = ''; for (const w of text.split(' ')) { if (c >= n) break; o += w + ' '; c += w.replace(/[^a-z]/gi, '').length; } return o; };

onmessage = async ({ data: m }) => {
  const post = x => postMessage({ id: m.id, ...x });
  try {
    const { d, read } = await ready;
    if (m.kind === 'read') { const t = performance.now(); const r = read(m.page, { latin: m.latin, tell: e => post({ event: e }) }); post({ done: { ...r, ms: performance.now() - t } }); }
    if (m.kind === 'twice') { const s = t => read.intoWords(t.map(x => String.fromCharCode(97 + x)).join('')); post({ done: readTwice(m.a, m.b, d, 1500).map(s) }); }
    if (m.kind === 'try') { // one ordinary note under these rules: the shortest length at which it falls
      let lo = 0, hi = m.lengths.length;
      while (lo < hi) {
        const mid = (lo + hi) >> 1, text = cut(SAMPLES[m.sample], m.lengths[mid]);
        const page = seal(text, m.rules, dice), r = read(m.renumber ? renumber(page) : page, { latin: m.rules.signs === 'latin' });
        const fell = r.read && howMuch(text, r.text) >= .8;
        post({ step: { length: m.lengths[mid], fell } });
        if (fell) hi = mid; else lo = mid + 1;
      }
      post({ done: lo });
    }
  } catch (e) { post({ error: String(e.message || e) }); }
};
function renumber(page) { const s = new Map(); return page.map(x => { if (x < 0) return x; if (!s.has(x)) s.set(x, s.size); return s.get(x); }); }
