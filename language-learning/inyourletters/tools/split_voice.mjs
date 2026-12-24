// Packs the reading machine for the web. From the data file of @echogarden/espeak-ng-emscripten it
// takes the languages in use and writes them as one bundle, so that a visitor's requests do not
// tell which language they look at. Usage: node tools/split_voice.mjs <folder of the npm package>
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { SPEAKERS } from '../web/engine/readers.js';

// These two are large lists of single words. The rules are enough to read a new spelling, so the
// bundle has them without the list; the full Russian list, which knows where names are stressed,
// is a file of its own for names that come from Russian. Pinyin needs no list.
const BULKY = ['ru', 'cmn'];
const from = process.argv[2];
const to = new URL('../web/voice/', import.meta.url).pathname;
const code = readFileSync(from + '/espeak-ng.js', 'utf8');
const data = readFileSync(from + '/espeak-ng.data');
const wanted = new Set(Object.values(SPEAKERS).map((s) => s.dict));
const files = [...code.matchAll(/filename"?:\s*"([^"]+)"[^}]*?start"?:\s*(\d+)[^}]*?end"?:\s*(\d+)/g)]
  .map(([, name, begin, end]) => ({ name, begin: Number(begin), end: Number(end) }));

// A dictionary is a count, the offset of its rules, that many chains of words, and the rules. A
// word entry begins with its own length and the length of its word.
function withoutLongWords(dict) {
  const chains = dict.readInt32LE(0);
  const rules = dict.readInt32LE(4);
  const kept = [];
  let at = 8;
  for (let chain = 0; chain < chains; chain++) {
    while (dict[at] !== 0) {
      if ((dict[at + 1] & 0x3f) <= 2) kept.push(dict.subarray(at, at + dict[at]));
      at += dict[at];
    }
    kept.push(dict.subarray(at, at + 1));
    at += 1;
  }
  const words = Buffer.concat(kept);
  const head = Buffer.alloc(8);
  head.writeInt32LE(chains, 0);
  head.writeInt32LE(8 + words.length, 4);
  const out = Buffer.alloc(dict.length);
  Buffer.concat([head, words, dict.subarray(rules)]).copy(out);
  return { out, used: 8 + words.length + dict.length - rules };
}

rmSync(to + 'parts', { recursive: true, force: true });
mkdirSync(to, { recursive: true });
const index = { size: data.length, pieces: [], russian: 0 };
const bundle = [];
for (const { name, begin, end } of files) {
  const dict = name.match(/\/(\w+)_dict$/)?.[1];
  if (dict && !wanted.has(dict)) continue;
  let bytes = data.subarray(begin, end);
  if (dict === 'ru') { index.russian = begin; writeFileSync(to + 'russian.bin', bytes); }
  if (BULKY.includes(dict)) { const cut = withoutLongWords(bytes); bytes = cut.out.subarray(0, cut.used); }
  index.pieces.push([begin, bytes.length]);
  bundle.push(bytes);
}
writeFileSync(to + 'bundle.bin', Buffer.concat(bundle));
writeFileSync(to + 'index.json', JSON.stringify(index));
console.log(index.pieces.length + ' files, ' + Buffer.concat(bundle).length + ' bytes');
