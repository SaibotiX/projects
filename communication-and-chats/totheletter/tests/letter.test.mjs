// Run with: ../../.tools/node/node --test tests/
import test from 'node:test';
import assert from 'node:assert/strict';
import * as E from '../web/engine.js';
import { SCENES } from '../web/scenes.js';
import { read, plain } from '../web/words.js';

const scene = (name, rules) => { const s = E.clone(SCENES.find((x) => x.scene === name)); if (rules) s.rules = rules; return s; };
const rule = (text, name = 'screens') => { const r = read(text, scene(name)); assert.ok(r.rule, text + ': ' + r.why); return r.rule; };
const minutes = (s, goal) => E.solve(s, goal).minutes;
const day = (from, to, what, g = 5) => Array.from({ length: 288 }, (_, i) => { const t = 360 + i * g; return t >= from && t < to ? what : { kind: -1 }; });

test('two hours a day are four hours in one go, across midnight', () => {
  const s = scene('screens', [rule('screens at most 2 hours a day')]);
  assert.equal(minutes(s, 'go'), 240);
  s.day = 360;
  assert.equal(minutes(s, 'day'), 120);
});

test('“not after 21:00” leaves the night after midnight open until it says until when', () => {
  const s = scene('screens', [rule('no screens after 9 pm')]);
  assert.equal(minutes(s, 'night'), 360);
  s.rules[0].until = 420;
  assert.equal(minutes(s, 'night'), 0);
});

test('a break of no stated length costs one minute, a stated one is kept', () => {
  const s = scene('screens', [rule('screens at most 1 hour at a time')]);
  assert.ok(minutes(s, 'go') > 600);
  s.rules[0].gap = 15;
  assert.equal(minutes(s, 'go'), 60);
});

test('homework once is homework for ever; “on the same day” asks for it daily', () => {
  const s = scene('screens', [rule('screens only after homework')]);
  assert.equal(E.solve(s, 'week').duty, 1);
  s.rules[0].each = true;
  assert.ok(E.solve(s, 'week').duty >= 7);
});

test('a rule about the phone does not hold the tablet', () => {
  const s = scene('screens', [rule('the phone at most 1 hour a day')]);
  assert.equal(minutes(s, 'day'), 24 * 60);
  assert.equal(minutes(scene('screens', [rule('screens at most 1 hour a day')]), 'day'), 120);
});

test('three nights a week are six in a row, unless any seven days count', () => {
  const s = scene('guests', [rule('overnight guests at most 3 nights a week', 'guests')]);
  assert.equal(minutes(s, 'go') / 1440, 6);
  assert.equal(minutes(E.strict(s), 'go') / 1440, 3);
  assert.equal(E.lamb(s).week.minutes / 1440, 12);
});

test('earned time comes on top of the limit and can be saved up', () => {
  const s = scene('screens', [rule('screens at most 1 hour a day'), rule('every 30 minutes of reading earns 30 minutes')]);
  s.day = 360;
  const free = 60 + E.SAVE_MAX; // the rest of the day is half reading, half screens
  assert.equal(minutes(s, 'day'), free + (24 * 60 - free) / 2);
});

test('the lamb gets nothing on days without homework, and one addition lets it in', () => {
  const s = scene('screens', [rule('screens only after homework')]);
  const l = E.lamb(s);
  assert.deepEqual(l.days.map(Boolean), [true, true, true, true, true, false, false]);
  assert.deepEqual(E.punished(s, l.days).map((p) => p.free), [0, 0]);
  s.rules[0].free = true;
  assert.ok(E.lamb(s).days.every(Boolean));
});

test('every gap named is worth something or stands behind another, on every sheet', () => {
  for (const s of SCENES.filter((x) => x.rules.length))
    assert.ok(E.holes(s).some((h) => Object.keys(h.effect).length && !h.behind), s.scene);
});

test('the plan the fox shows keeps the rules, by the referee', () => {
  for (const s of SCENES.filter((x) => x.rules.length && x.scale === 'hours')) {
    const m = E.solve(s, 'week', 'fox', true);
    const whole = m.plan.map((p) => ({ kind: p.pause || (p.duty && !p.full) ? -1 : p.kind, duty: p.duty }));
    assert.deepEqual(E.run(s, whole, 360, m.g), {}, s.scene);
  }
});

test('the referee: yes, no, and the words do not say', () => {
  const s = scene('screens', [rule('screens at most 2 hours a day')]), friday = 4 * 1440 + 360;
  assert.equal(E.judge(s, day(1080, 1200, { kind: 0 }), friday, 5)[0].verdict, 'allowed');
  assert.equal(E.judge(s, day(1080, 1230, { kind: 0 }), friday, 5)[0].verdict, 'broken');
  const late = E.judge(s, day(1320, 1560, { kind: 0 }), friday, 5)[0];
  assert.deepEqual([late.verdict, late.on], ['depends', ['day']]);
});

test('sentences as people write them', () => {
  const says = (t, name) => plain(scene(name || 'screens'), rule(t, name));
  assert.equal(says('Max 90 min of screen time a day'), 'Screens at most 1 hour 30 min a day.');
  assert.equal(says('an hour and a half of tablet a day at weekends'), 'The tablet at most 1 hour 30 min a day at weekends.');
  assert.equal(says('no phone after 9 pm on school days'), 'No phone after 21:00 on school days.');
  assert.equal(says('No screens after 9 until 7 in the morning'), 'No screens after 21:00 until 7:00.');
  assert.equal(says('no games until homework is done'), 'Screens only after homework.');
  assert.equal(says('no screens during dinner'), 'No screens during dinner.');
  assert.equal(says('screens only if mum says yes'), 'Screens only with a yes from a parent.');
  assert.equal(says('one hour of screens at a time, then a break of 20 minutes'), 'Screens at most 1 hour at a time with at least 20 minutes in between.');
  assert.equal(says('at most three days from home in a row', 'home'), 'Working from home at most 3 days in a row.');
  assert.equal(says('no working from home on Wednesday', 'home'), 'No working from home on Wednesday.');
  assert.equal(says('Kim’s brother at most 3 nights a week counted over any seven days in a row', 'guests'), 'Kim’s brother at most 3 nights a week counted over any seven days in a row.');
  assert.equal(says('screens at most 5 hours a week at weekends'), 'Screens at most 5 hours a week at weekends.');
  assert.ok(read('screens only sensibly', scene('screens')).why);
  assert.ok(read('no shouting', scene('screens')).why);
});

test('“after 1:00” is the rest of the night, not the day that follows', () => {
  const s = scene('own', [rule('no trampolining after 1:00', 'own')]);
  assert.equal(minutes(s, 'night'), 180);
  assert.ok(E.lamb(s).week.minutes <= minutes(s, 'week'));
});
