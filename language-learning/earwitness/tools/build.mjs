// Makes web/data/<language>.bin.gz: words with sounds, frequencies and meanings, which words follow
// each other, and short sentences with translations. Usage, for one language at a time:
//   node --max-old-space-size=2000 tools/build.mjs <folder with downloads> <fr|de|it|es|en>
// README.md says what belongs into that folder.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { gzipSync } from 'node:zlib';
import { openVoice } from '../web/voice.js';
import { simple } from '../web/engine/sounds.js';
import { tongues } from '../web/engine/tongues.js';
import { openDictionary } from './dictionary.mjs';
import { tokens, pack } from '../web/engine/words.js';

const [, , folder, code] = process.argv;
const three = { fr: 'fra', de: 'deu', it: 'ita', es: 'spa', en: 'eng' }[code];
const tongue = tongues[code];
const WORDS = 45000;
const MOST = 900000;
const SENTENCES = 60000;
const here = new URL('../web/', import.meta.url);

async function* lines(name) {
  const child = spawn('bzcat', [folder + '/' + name], { stdio: ['ignore', 'pipe', 'inherit'] });
  yield* createInterface({ input: child.stdout });
}
const NAMES = /^(tom|mary|marie|maria|tomás|toms|tom's|mary's|mennad|ziri|yanni|sami|layla|boston|ivan|igor|skura|algeria|algérie|algerien|kabylie|kabyle|berber|berbère|berbères|esperanto|espéranto)$/;

// First pass: which words there are, and how they are written inside a sentence.
const count = new Map();
const shapes = new Map();
const kept = [];
for await (const line of lines(three + '_sentences.tsv.bz2')) {
  const [id, , text] = line.split('\t');
  if (/\d/.test(text)) continue;
  const list = tokens(text, code);
  if (!list.length || list.length > 14) continue;
  if (kept.length < MOST) kept.push([id, text]);
  list.forEach(({ key, shape }, i) => {
    count.set(key, (count.get(key) ?? 0) + 1);
    if (i || shape === key) {
      const all = shapes.get(key) ?? shapes.set(key, new Map()).get(key);
      all.set(shape, (all.get(shape) ?? 0) + 1);
    }
  });
}
for (const [key, n] of count) if (NAMES.test(key)) count.set(key, Math.ceil(n / 40));
const need = [...new Set([...tongue.run.flatMap((r) => r.words), ...tongue.dropped])];
for (const word of need) if (!count.has(word)) count.set(word, 3);
const vocabulary = [...count].filter(([, n]) => n >= 3).sort((a, b) => b[1] - a[1]).slice(0, WORDS).map(([key]) => key);
for (const word of need) if (!vocabulary.includes(word)) vocabulary.push(word);
const number = new Map(vocabulary.map((w, i) => [w, i + 1])); // 0 is the edge of a sentence
const size = vocabulary.length + 1;
console.log(code, 'sentences', kept.length, 'words', vocabulary.length);

// Second and third pass: pairs and triples of neighbours. An unknown word (-1) breaks the chain.
const rows = kept.map(([, text]) => Int32Array.from([0, ...tokens(text, code).map((t) => number.get(t.key) ?? -1), 0]));
const first = new Uint32Array(size);
let pairs = new Map();
for (const row of rows) for (let i = 0; i < row.length; i++) {
  if (row[i] < 0) continue;
  first[row[i]]++;
  if (i + 1 < row.length && row[i + 1] >= 0) {
    const key = row[i] * size + row[i + 1];
    pairs.set(key, (pairs.get(key) ?? 0) + 1);
  }
}
pairs = new Map([...pairs].filter(([, n]) => n >= 3).sort((a, b) => a[0] - b[0]));
const pairAt = new Map([...pairs.keys()].map((key, i) => [key, i]));
let triples = new Map();
for (const row of rows) for (let i = 0; i + 2 < row.length; i++) {
  if (row[i] < 0 || row[i + 1] < 0 || row[i + 2] < 0) continue;
  const at = pairAt.get(row[i] * size + row[i + 1]);
  if (at === undefined || !pairAt.has(row[i + 1] * size + row[i + 2])) continue;
  const key = at * size + row[i + 2];
  triples.set(key, (triples.get(key) ?? 0) + 1);
}
triples = [...triples].filter(([, n]) => n >= 3).sort((a, b) => a[0] - b[0]);
console.log('pairs', pairs.size, 'triples', triples.length);
const table = (entries, owners) => {
  const start = new Uint32Array(owners + 1);
  const next = new Uint16Array(entries.length);
  const times = new Uint16Array(entries.length);
  entries.forEach(([key, n], i) => {
    start[Math.floor(key / size) + 1]++;
    next[i] = key % size;
    times[i] = Math.min(65535, n);
  });
  for (let i = 0; i < owners; i++) start[i + 1] += start[i];
  return [start, next, times];
};
const follow = [first, ...table([...pairs], size), ...table(triples, pairs.size)];

const READERS = ['en', 'de', 'fr', 'it', 'es'];
const TATOEBA = { en: 'eng', de: 'deu', fr: 'fra', it: 'ita', es: 'spa' };
const before = new Map();
for (const [key, n] of pairs) {
  const [a, w] = [Math.floor(key / size), key % size];
  if (a && w) before.set(vocabulary[w - 1], [...(before.get(vocabulary[w - 1]) ?? []), [vocabulary[a - 1], n]]);
}
const gloss = await openDictionary(folder, code, vocabulary, READERS, (word) => before.get(word) ?? []);

// Sounds.
const voice = await openVoice(JSON.parse(readFileSync(new URL('voice/index.json', here))),
  async (name) => new Uint8Array(readFileSync(new URL('voice/' + name, here))));
const sound = (word) => {
  const plain = word.replace(/^-/, '');
  const own = tongue.fixed[plain] ?? simple(voice.read(tongue.voice, plain), code);
  return own;
};
const words = vocabulary.map((word) => {
  const forms = [...(shapes.get(word) ?? [])].sort((a, b) => b[1] - a[1]);
  return [forms[0]?.[0] ?? word, sound(word), gloss(word)].join('\t');
});
console.log('without meaning among the first 5000:', vocabulary.slice(0, 5000).filter((w) => !gloss(w)).length);

// Sentences with a translation. The number is Tatoeba's, which leads to the authors.
const chosen = new Map();
for (const [id, text] of kept) {
  const list = tokens(text, code);
  const plain = list.map((t) => t.key).join(' ');
  if (list.length > 10 || text.length > 70 || list.some((t) => !number.has(t.key))) continue;
  chosen.set(id, { text, plain });
}
for (const other of READERS.filter((r) => r !== code)) {
  const their = TATOEBA[other];
  const wantedIds = new Map();
  for await (const line of lines(three + '-' + their + '_links.tsv.bz2')) {
    const [a, b] = line.split('\t');
    if (chosen.has(a) && !chosen.get(a)[other]) { chosen.get(a)[other] = b; wantedIds.set(b, ''); }
  }
  for await (const line of lines(their + '_sentences.tsv.bz2')) {
    const [id, , text] = line.split('\t');
    if (wantedIds.has(id)) wantedIds.set(id, text);
  }
  for (const s of chosen.values()) if (s[other]) s[other] = wantedIds.get(s[other]);
}
const FREE = /^CC (BY|BY-SA) 4\.0$/;
const spoken = new Set();
for await (const line of lines(three + '_sentences_with_audio.tsv.bz2')) if (FREE.test(line.split('\t')[3])) spoken.add(line.split('\t')[0]);

// The same sentence was often entered by several people: one stays, with the translations of all.
const single = new Map();
for (const [id, s] of chosen) {
  const first = single.get(s.plain);
  if (!first) single.set(s.plain, { id, s });
  else {
    for (const r of READERS) first.s[r] ||= s[r];
    if (spoken.has(id) && !spoken.has(first.id)) { first.id = id; first.s.text = s.text; }
  }
}
// Those with a free recording come first, for "Real voices"; then the ones made of common words.
const rare = (text) => Math.min(...tokens(text, code).map((t) => count.get(t.key)));
const good = [...single.values()].map(({ id, s }) => [id, s]).filter(([, s]) => READERS.some((r) => s[r]) && !/\b(Tom|Mary|Marie|Ziri|Sami|Layla|Mennad|Yanni)\b/.test(s.text))
  .map(([id, s]) => ({ id, ...s, rare: rare(s.text) + (spoken.has(id) ? 1e7 : 0) })).sort((a, b) => b.rare - a.rare).slice(0, SENTENCES);
const sentences = good.map((s) => [s.id, s.text, ...READERS.map((r) => s[r] ?? '')].join('\t'));
console.log('sentences', sentences.length, sentences.slice(0, 3));

mkdirSync(new URL('data/', here), { recursive: true });
const whole = gzipSync(pack({ words: words.join('\n'), sentences: sentences.join('\n') }, follow), { level: 9 });
writeFileSync(new URL('data/' + code + '.bin.gz', here), whole);
console.log('bytes', whole.length);
process.exit(0);
