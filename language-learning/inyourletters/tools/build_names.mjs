// Builds web/names.json (names that travel) and web/engine/pairs.json (which letters usually stand
// side by side in a language) from answers of the Wikidata query service, one file per language.
// Usage: node tools/build_names.mjs <folder with de.json, fr.json, ...>; the query is in README.md.
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { openVoice } from '../web/engine/voice.js';
import { READERS, SPEAKERS } from '../web/engine/readers.js';
import { speller } from '../web/engine/spell.js';

const web = new URL('../web/', import.meta.url).pathname;
const from = process.argv[2];
const GENDER = { Q12308941: 1, Q11879590: 2, Q3409032: 3 };
const KNOWN_ENOUGH = 8;

const found = new Map();
const words = {};
for (const code of Object.keys(SPEAKERS)) {
  if (!existsSync(from + '/' + code + '.json')) continue;
  let rows;
  try { rows = JSON.parse(readFileSync(from + '/' + code + '.json', 'utf8')).results.bindings; } catch { continue; }
  for (const row of rows) {
    const name = row.label.value.normalize('NFC');
    if (!/^\p{L}{2,14}$/u.test(name)) continue;
    (words[code] ??= new Set()).add(name.toLowerCase());
    if (!/^\p{Script=Latin}+$/u.test(name)) continue;
    const one = found.get(name) ?? { gender: 0, known: 0, at: new Set() };
    one.gender |= GENDER[row.t.value.split('/').pop()];
    one.known = Math.max(one.known, Number(row.s.value));
    one.at.add(code);
    found.set(name, one);
  }
}

const pairs = {};
const SCRIPT = { ru: /^[а-яё]+$/, uk: /^[а-яіїєґ]+$/, bg: /^[а-я]+$/, sr: /^[а-яјљњћђџ]+$/, el: /^[α-ωά-ώς]+$/, hy: /^[ա-ֆ]+$/ };
for (const [code, reader] of Object.entries(READERS)) {
  if (reader.apart || !words[code]) continue;
  const script = SCRIPT[code] ?? (reader.foreign ? /^$/ : /^\p{Script=Latin}+$/u);
  const own = [...words[code]].filter((w) => script.test(w));
  if (own.length < 120) continue;
  const seen = new Set();
  for (const word of own) for (let i = 0; i <= word.length; i++) seen.add(('^' + word + '$').slice(i, i + 2));
  pairs[code] = [...seen].sort().join('');
}
writeFileSync(web + 'engine/pairs.json', JSON.stringify(pairs));

const index = JSON.parse(readFileSync(web + 'voice/index.json'));
const machine = await openVoice(index, async (name) => new Uint8Array(readFileSync(web + 'voice/' + name)));
const { naive } = speller(machine, pairs);
const readers = Object.keys(READERS).filter((code) => !READERS[code].foreign);
const names = [...found].filter(([, one]) => one.known >= KNOWN_ENOUGH)
  .sort((a, b) => b[1].known - a[1].known)
  .map(([name, one]) => [name, one.gender, [...one.at].join(' '), readers.map((code) => compact(naive(code, name))).join(' ')]);
writeFileSync(web + 'names.json', JSON.stringify({ readers, names }));
console.log(names.length + ' names; letter pairs for ' + Object.keys(pairs).join(' '));

function compact(list) {
  return list.map((s) => (s.stress === 2 ? 'ˈ' : '') + (s.s === 'N' ? '~' : s.s) + (s.long ? 'ː' : '') + (s.soft ? 'ʲ' : '')).join('_');
}
