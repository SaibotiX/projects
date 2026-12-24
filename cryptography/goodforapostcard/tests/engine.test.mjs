// node --test tests/   What a person sees: a page can be read back with the sheet, and Aunt Odile,
// who gets the page only, reads long pages, gives up on short ones and learns nothing from a pad.
import test from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs';
import { PLAIN, seal, open, mixedTable, letters, clean, randomRng } from '../web/engine/lock.js';
import { makeReader, readTwice, howMuch } from '../web/engine/reader.js';
import { SAMPLES } from '../web/engine/samples.js';
import { OTHERS } from '../web/others.js';
const file = f => new URL('../web/data/' + f, import.meta.url);
const data = { run: new Uint8Array(fs.readFileSync(file('run.bin'))), gap: new Uint8Array(fs.readFileSync(file('gap.bin'))), meta: JSON.parse(fs.readFileSync(file('meta.json'))),
  words: fs.readFileSync(file('words.txt'), 'utf8').split('\n').map(l => { const [w, n] = l.split(' '); return [w, +n]; }) };
const read = makeReader(data), mixed = { kind: 'mixed', table: mixedTable(randomRng(3)) };
const cut = (s, n) => { let o = ''; for (const w of clean(s).split(' ')) { if (letters(o).length >= n) break; o += w + ' '; } return o; };
const share = (rules, n, seed = 1) => { const r = { ...PLAIN, ...rules }, text = cut(SAMPLES[1], n), x = read(seal(text, r, randomRng(seed)), { latin: r.signs === 'latin', rng: randomRng(seed) }); return x.read ? howMuch(text, x.text) : 0; };

test('whatever the moves, the sheet brings the text back', () => {
  const swaps = [{ kind: 'none' }, { kind: 'shift', n: 5 }, { kind: 'mirror' }, { kind: 'word', word: 'butterfly' }, mixed];
  const orders = [{ kind: 'none' }, { kind: 'back' }, { kind: 'wordsback' }, { kind: 'fence', n: 4 }, { kind: 'columns', word: 'garden' }];
  for (const swap of swaps) for (const order of orders) for (const gaps of ['keep', 'drop']) for (const keyword of ['', 'pepper']) for (const junk of [{ kind: 'none' }, { kind: 'signs' }, { kind: 'every', n: 3 }]) {
    const r = { ...PLAIN, swap, order, gaps, keyword, junk, crowd: 9, names: ['grandfather'] };
    assert.equal(open(seal(SAMPLES[1], r, randomRng(2)), r).replace(/[^a-z]/g, ''), letters(SAMPLES[1]));
  }
});
for (const [name, rules, n] of [['moved letters', { swap: { kind: 'shift', n: 3 } }, 40], ['own signs', { swap: mixed, signs: 'own' }, 150], ['own signs without gaps', { swap: mixed, signs: 'own', gaps: 'drop' }, 150],
  ['each word backwards', { swap: mixed, order: { kind: 'wordsback' } }, 150], ['a dictionary keyword', { keyword: 'pepper' }, 100], ['a random keyword', { keyword: 'xqkzvbw' }, 200], ['a keyword over own signs', { keyword: 'pepper', signs: 'own' }, 640],
  ['columns', { order: { kind: 'columns', word: 'garden' } }, 100], ['swapped letters in columns', { swap: mixed, signs: 'own', order: { kind: 'columns', word: 'garden' } }, 320],
  ['rubbish at every third place', { swap: mixed, gaps: 'drop', junk: { kind: 'every', n: 3 } }, 320], ['twelve extra signs', { swap: mixed, signs: 'own', gaps: 'drop', crowd: 12 }, 400], ['extra signs and rubbish', { swap: mixed, signs: 'own', crowd: 8, junk: { kind: 'signs' } }, 400]])
  test('she reads ' + name, () => assert.ok(share(rules, n) > .8));
test('she cannot read a slip of paper with many signs', () => assert.ok(share({ swap: mixed, signs: 'own', gaps: 'drop', crowd: 24 }, 40) < .5));
test('she does not claim to be sure about random letters', () => { const rng = randomRng(5); for (let i = 0; i < 3; i++) assert.ok(!read(Array.from({ length: 150 }, () => Math.floor(rng() * 26)), { latin: true, rng }).sure); });
test('she reads the page of The Gold-Bug', () => { const p = OTHERS.find(o => o.page).page, ch = [...new Set(p)]; assert.match(read([...p].map(c => ch.indexOf(c)), { latin: false, rng: randomRng(1) }).text.replace(/ /g, ''), /^agoodglassinthe.*fiftyfeetout$/); });
test('a pad page used twice gives most of both messages away', () => {
  const n = s => [...letters(s)].map(c => c.charCodeAt(0) - 97), rng = randomRng(9), a = n('we are leaving tomorrow night with the last train to the coast and nobody must follow us'), b = n('please tell your mother that the medicine arrived and that she should not worry any more').slice(0, a.length), pad = a.map(() => Math.floor(rng() * 26));
  const [x, y] = readTwice(a.map((v, i) => (v + pad[i]) % 26), b.map((v, i) => (v + pad[i]) % 26), data, 1500);
  assert.ok(x.filter((v, i) => v === a[i]).length + y.filter((v, i) => v === b[i]).length > 1.3 * a.length);
});
