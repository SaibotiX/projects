// Counts letters in public domain novels and writes the tables the reader works with.
// node tools/build.mjs <folder of tenthousand/library/books>
import fs from 'node:fs'; import zlib from 'node:zlib'; import path from 'node:path';
const dir = process.argv[2], out = path.join(import.meta.dirname, '../web/data');
const modern = ('phone laptop internet online email password pizza football computer camera video movie taxi coffee '
  + 'weekend birthday party girlfriend boyfriend mum mummy dad daddy mom okay hello hi bye cinema bus airport flight hotel '
  + 'supermarket shopping television tv radio car truck bike plane helicopter rocket dragon unicorn dinosaur robot ninja '
  + 'batman superman pokemon minecraft monkey tiger banana chocolate chips burger sandwich cookie boss office meeting '
  + 'manager job teenager homework teacher school message text chat app website bitcoin money cash bank card').split(' ');
const A = new Float64Array(26 ** 4), B = new Float64Array(27 ** 4), mono = new Float64Array(26), words = new Map(), titles = [];
for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.gz')).sort()) {
  const b = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(dir, f))));
  titles.push({ id: b.id, title: b.title, author: b.author });
  for (const c of b.chapters) for (const p of c.paragraphs) {
    const t = (p.text || '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/['’]/g, '').replace(/[^a-z]+/g, ' ').trim();
    if (!t) continue;
    for (const w of t.split(' ')) words.set(w, (words.get(w) || 0) + 1);
    let h = 0, n = 0, g = 26, m = 1; // g starts as if a gap came before
    for (let i = 0; i <= t.length; i++) {
      const x = i < t.length && t[i] !== ' ' ? t.charCodeAt(i) - 97 : 26;
      g = (g * 27 + x) % 531441; if (++m >= 4) B[g]++;
      if (x < 26) { mono[x]++; h = (h * 26 + x) % 456976; if (++n >= 4) A[h]++; }
    }
  }
}
// One byte per group of four: 28 steps to a factor of ten; 0 is "never seen".
const meta = { titles };
for (const [name, T] of [['run', A], ['gap', B]]) {
  const sum = T.reduce((a, b) => a + b, 0), lo = Math.log10(0.1 / sum), q = new Uint8Array(T.length);
  let mean = 0;
  for (let i = 0; i < T.length; i++) { q[i] = Math.min(255, Math.round((Math.log10(Math.max(T[i], 0.1) / sum) - lo) * 28)); mean += T[i] / sum * q[i]; }
  fs.writeFileSync(path.join(out, name + '.bin'), q);
  meta[name] = { mean };
}
const total = mono.reduce((a, b) => a + b, 0);
meta.mono = [...mono].map(x => +(x / total).toFixed(6));
const list = [...words].filter(([w, n]) => n >= 20 && (w.length > 1 || 'aio'.includes(w))).sort((a, b) => b[1] - a[1]).slice(0, 24000);
const have = new Set(list.map(x => x[0])); for (const w of modern) if (!have.has(w)) list.push([w, 40]);
meta.wordTotal = [...words.values()].reduce((a, b) => a + b, 0);
fs.writeFileSync(path.join(out, 'words.txt'), list.map(([w, n]) => w + ' ' + n).join('\n'));
fs.writeFileSync(path.join(out, 'meta.json'), JSON.stringify(meta));
console.log(titles.length, 'books', total, 'letters', list.length, 'words', meta.run, meta.gap);
