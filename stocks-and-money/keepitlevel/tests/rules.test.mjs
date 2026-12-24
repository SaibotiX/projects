import test from 'node:test';
import assert from 'node:assert/strict';
import * as R from '../rules.js';

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} is not ${b}`);
function orders(up = R.PAIRS, down = R.PAIRS) {
  if (!up && !down) return [[]];
  return [...(up ? orders(up - 1, down).map(o => [true, ...o]) : []), ...(down ? orders(up, down - 1).map(o => [false, ...o]) : [])];
}
function play(order, opens) {
  let g = R.start(), up = R.PAIRS, down = R.PAIRS;
  for (const s of order) {
    if (opens(g, up, down)) g = R.level(g);
    g = R.slip(g, s);
    s ? up-- : down--;
  }
  return R.total(g);
}
const all = orders();

test('a tap that stays shut gives back exactly 100, in all 924 orders', () => {
  assert.equal(all.length, 924);
  for (const o of all) near(play(o, () => false), 100);
});

test('a level before every slip gives 203, in all 924 orders', () => {
  for (const o of all) near(play(o, () => true), 100 * 1.125 ** 6);
  assert.equal(Math.round(R.SURE), 203);
});

test('counting the slips beats 203 in about 73 of 100 orders and can also lose to it', () => {
  const ends = all.map(o => play(o, (g, up, down) => (up >= down ? g.wild < g.calm : g.wild > g.calm)));
  const won = ends.filter(e => e > R.SURE + 1e-6).length / ends.length;
  assert.equal(Math.round(won * 100), 73);
  near(Math.min(...ends), 112.5);
});

test('water at one height means the wanted shares', () => {
  const g = R.level({ wild: 7000, calm: 3000 }, 0.25), h = R.heights(g, 0.25);
  near(g.wild, 2500);
  near(g.calm, 7500);
  near(h.wild, h.calm);
  assert.ok(R.isLevel(g, 0.25) && !R.isLevel(g, 0.5));
});

test('a shuffle keeps six of each and reaches every order equally often', () => {
  const seen = new Map();
  let state = 1;
  const below = n => (state = (state * 48271) % 2147483647) % n;
  for (let i = 0; i < 92400; i++) {
    const s = R.shuffled(below);
    assert.equal(s.filter(Boolean).length, 6);
    seen.set(s.join(), (seen.get(s.join()) ?? 0) + 1);
  }
  assert.equal(seen.size, 924);
  assert.ok(Math.min(...seen.values()) > 50 && Math.max(...seen.values()) < 160);
});

test('the seal belongs to the note, and the note to the slips', async () => {
  const slips = R.shuffled(R.below), note = R.note(slips);
  assert.equal(note.slice(0, 12), slips.map(s => (s ? '+' : '-')).join(''));
  assert.equal(await R.seal('abc'), 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
});
