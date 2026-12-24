import test from 'node:test';
import assert from 'node:assert/strict';
import {strip, middle, answer, undo, verdict, between, cameraDate, nameDate, find, beside, moment, DAY} from '../web/model.js';

const fold = (n, first, blind = () => false) => { const s = strip(n); let m; while ((m = middle(s)) !== null) answer(s, blind(m) ? 'skip' : m >= first ? 'yes' : 'no'); return s; };

test('every possible day of three years is found, in at most eleven looks', () => {
  for (let first = 1; first < 1096; first++) { const s = fold(1096, first); assert.deepEqual([s.lo, s.hi], [first - 1, first]); assert.ok(s.steps.length <= 11); }
});
test('a million need at most twenty looks', () => { for (const f of [1, 2, 499999, 777777, 999999]) assert.ok(fold(1e6, f).steps.length <= 20); });
test('pictures that cannot tell leave an honest span', () => {
  const s = fold(100, 50, i => i > 44 && i < 58); assert.deepEqual([s.lo, s.hi], [44, 58]);
});
test('back restores the strip, also after "cannot tell"', () => {
  const s = strip(50); answer(s, 'no'); const before = JSON.stringify([s.lo, s.hi, middle(s)]);
  for (const w of ['yes', 'no', 'skip']) { answer(s, w, i => [i - 1, i, i + 1]); undo(s); assert.equal(JSON.stringify([s.lo, s.hi, middle(s)]), before); }
});
test('one-sided answers are reported as doubtful', () => {
  assert.equal(verdict(fold(40, 0)).outside, 'before'); assert.equal(verdict(fold(40, 99)).outside, 'after'); assert.equal(verdict(fold(40, 20)).outside, null);
});
test('the answer in words', () => {
  const t = Date.UTC(2024, 2, 14, 10, 12);
  assert.equal(between(Date.UTC(2024, 1, 29), Date.UTC(2024, 2, 1)).big, '29 February and 1 March 2024');
  assert.equal(between(t, t + 36e5).small, 'It happened between 10:12 and 11:12');
  assert.equal(between(t, t + 3 * DAY).big, '14 and 17 March 2024');
  assert.equal(between(t, t + 300 * DAY).big, '14 March 2024 and 8 January 2025');
});
test('dates in file names', () => {
  assert.equal(nameDate('IMG_20240314_101500.jpg'), Date.UTC(2024, 2, 14, 10, 15));
  assert.equal(nameDate('IMG-20240314-WA0007.jpg'), Date.UTC(2024, 2, 14, 12));
  assert.equal(nameDate('Screenshot 2024-03-14 at 10.15.30.png'), Date.UTC(2024, 2, 14, 10, 15, 30));
  for (const n of ['IMG_4711.jpg', '20241399.jpg', '120240314.jpg']) assert.equal(nameDate(n), null);
});
test('the date the camera wrote, in both byte orders, and damaged files', () => {
  for (const little of [true, false]) {
    const v = new DataView(new ArrayBuffer(120)), b = new Uint8Array(v.buffer), o = 12, put = (at, text) => [...text].forEach((c, i) => { b[at + i] = c.charCodeAt(0); });
    put(6, 'Exif\0\0'); put(o, little ? 'II' : 'MM'); v.setUint16(o + 2, 42, little); v.setUint32(o + 4, 8, little);
    v.setUint16(o + 8, 1, little); v.setUint16(o + 10, 0x8769, little); v.setUint32(o + 18, 26, little);
    v.setUint16(o + 26, 1, little); v.setUint16(o + 28, 0x9003, little); v.setUint32(o + 36, 44, little); put(o + 44, '2023:07:05 18:30:09');
    assert.equal(cameraDate(v.buffer), Date.UTC(2023, 6, 5, 18, 30, 9));
    assert.equal(cameraDate(v.buffer.slice(0, 40)), null);
  }
  assert.equal(cameraDate(new ArrayBuffer(0)), null);
});
test('words are found whatever the quotes and capitals, and roughly if reworded', () => {
  const page = ['Terms', 'You can cancel at any time, free of charge.', 'It’s free and always will be.'];
  assert.deepEqual(find(page, "it's FREE and always"), {at: 2, exact: true});
  assert.deepEqual(find(page, 'cancel any time free of charge'), {at: 1, exact: false});
  assert.equal(find(page, 'military and warfare'), null); assert.equal(find(page, ' “” '), null);
});
test('a page without the words opens where they used to stand', () => {
  assert.equal(beside(['Menu', 'New', 'Weapons development', 'Infrastructure'], ['Menu', 'Weapons development', 'Military and warfare', 'Infrastructure'], 2), 2);
  assert.equal(beside(['nothing alike'], ['Menu', 'gone'], 1), 0);
});
test('moments of the Archive', () => { assert.equal(moment('20190806000239'), Date.UTC(2019, 7, 6, 0, 2, 39)); });
