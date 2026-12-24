import test from 'node:test';
import assert from 'node:assert/strict';
import { advise, marks, outlook, winners } from '../web/model.js';
import { GAMES, ownGame } from '../web/games.js';
import { playMemory } from '../web/engines/memory.js';
import { randomFrom } from '../web/engines/common.js';
import { check } from '../web/store.js';

const memory = GAMES.find(g => g.id === 'memory'), HOUR = 3600000;
const scrabble = ownGame({ id: 'own-s', name: 'Scrabble', points: true, typical: 250, fewest: false });

// A family whose games are really played by computer players; keep is how well each remembers.
function evenings(count, keep, random, guesses = { child: 'sometimes', adult: 'best' }) {
  const records = [];
  for (let i = 0; i < count; i++) {
    const starts = advise(memory, guesses, records, ['child', 'adult']);
    const share = playMemory({ pairs: 24, starts: starts.map(x => x.step), keeps: [keep(i), 0.96], turn: i % 2 }, random);
    records.push({ id: 'r' + i, game: 'memory', at: i * 24 * HOUR, players: starts.map(x => ({ ...x, advised: x.step })),
      won: share === 0.5 ? ['child', 'adult'] : [share ? 'child' : 'adult'] });
  }
  return { records, guesses };
}

test('a much weaker child comes to win about every second game', () => {
  const random = randomFrom(1);
  let won = 0, games = 0;
  for (let family = 0; family < 10; family++) {
    for (const r of evenings(60, () => 0.8, random).records.slice(20)) { won += r.won.includes('child') / r.won.length; games++; }
  }
  assert.ok(won / games > 0.42 && won / games < 0.58, `won ${won / games}`);
});

test('the head start shrinks and the marks climb as the child gets better', () => {
  const { records, guesses } = evenings(120, i => 0.75 + 0.2 * i / 120, randomFrom(2));
  const m = marks(memory, guesses, records, 'adult');
  assert.ok(m.at(-1).step < m[0].step && m.at(-1).gap < m[0].gap);
});

test('when the child has overtaken the adult, the adult gets the head start', () => {
  const { records, guesses } = evenings(60, () => 0.995, randomFrom(3));
  const [child, adult] = advise(memory, guesses, records, ['child', 'adult']);
  assert.equal(child.step, 0);
  assert.ok(adult.step > 0);
});

test('with points, the head start is the usual lead and is added before the winner is named', () => {
  const guesses = { a: 'best', b: 'sometimes' }, records = [];
  for (let i = 0; i < 12; i++) records.push({ id: 'p' + i, game: 'own-s', at: i * HOUR,
    players: [{ id: 'a', step: 0, advised: 0, score: 300 + (i % 3) * 5 }, { id: 'b', step: 0, advised: 0, score: 220 - (i % 2) * 5 }] });
  const [a, b] = advise(scrabble, guesses, records, ['a', 'b']);
  assert.equal(a.step, 0);
  assert.ok(b.step >= 70 && b.step <= 95, `start ${b.step}`);
  assert.deepEqual(winners(scrabble, { players: [{ id: 'a', step: 0, score: 300 }, { id: 'b', step: 80, score: 230 }] }), ['b']);
  const p = outlook(scrabble, guesses, records, [a, b]);
  assert.ok(Math.abs(p[0] - 0.5) < 0.1);
});

test('where the fewest points win, points are taken off the weaker player', () => {
  const golf = ownGame({ id: 'own-g', name: 'Mini golf', points: true, typical: 50, fewest: true });
  assert.deepEqual(winners(golf, { players: [{ id: 'a', step: 0, score: 50 }, { id: 'b', step: 8, score: 56 }] }), ['b']);
});

test('a damaged or foreign file is refused', () => {
  const good = { v: 1, players: [{ id: 'a', name: 'A', colour: '#b3372f' }, { id: 'b', name: 'B', colour: '#2b5fa8' }], own: [], guesses: {}, line: {},
    records: [{ id: 'r', game: 'memory', at: 1, players: [{ id: 'a', step: 1, advised: 1 }, { id: 'b', step: 0, advised: 0 }], won: ['a'] }] };
  assert.equal(check(good), good);
  for (const bad of [null, [], { ...good, v: 2 }, { ...good, records: [{ ...good.records[0], won: ['nobody'] }] },
    { ...good, players: [{ id: 'a', name: 'A', colour: 'url(x)' }] },
    { ...good, records: [{ ...good.records[0], players: [{ id: 'a', step: 99, advised: 0 }, { id: 'b', step: 0, advised: 0 }] }] }])
    assert.throws(() => check(bad));
});
