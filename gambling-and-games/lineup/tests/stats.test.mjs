import test from "node:test";
import assert from "node:assert/strict";
import { dice, lineUp, clerk, verdict, tooLittle, chanceOfPairs, SIZE } from "../web/stats.js";
import { TYPES, example, record } from "../web/cases.js";

const rng = () => dice([1, 2, 3, 4]);
const ones = (s) => [...s].filter((x) => x === "1").length;

test("every kind of suspicion makes a line-up of twenty from its example", () => {
  for (const type of TYPES) {
    const d = record(example(type.id, rng()));
    assert.equal(tooLittle(d), null, type.id);
    const { sheet, at } = lineUp(d, rng());
    assert.equal(sheet.pics.length, SIZE);
    assert.ok(at >= 0 && at < SIZE);
    assert.ok(!JSON.stringify(sheet).includes("ask"), "the question goes to nobody");
  }
});

test("luck changes the order of days, never their number", () => {
  const on = Array.from({ length: 40 }, (_, i) => (i % 5 ? 0 : 1));
  const { sheet, at } = lineUp({ kind: "days", ask: "weekday", cols: 7, on }, rng());
  assert.equal(sheet.pics[at], on.join(""));
  assert.ok(sheet.pics.every((p) => p.length === 40 && ones(p) === 8));
});

test("numbers leave only as heights from 0 to 1", () => {
  const { sheet } = lineUp({ kind: "line", ask: "trend", v: [7132, 7150, 7201, 7188, 7300, 7350, 7401, 7420] }, rng());
  assert.ok(sheet.pics.flat().every((x) => x >= 0 && x <= 1));
});

test("the clerk finds a loud pattern and shrugs at none", () => {
  const monday = Array.from({ length: 70 }, (_, i) => (i % 7 ? 0 : 1));
  assert.ok(clerk({ kind: "days", ask: "weekday", cols: 7, on: monday }, rng()).share < .01);
  assert.equal(clerk({ kind: "groups", v: [1, 2, 3, 4, 1, 2, 3, 4], g: [0, 0, 0, 0, 1, 1, 1, 1] }, rng()).share, 1);
});

test("without a pattern the real picture comes out on top one time in twenty, even if all jurors look alike", () => {
  const r = rng();
  let top = 0;
  const trials = 6000;
  for (let t = 0; t < trials; t++) {
    const on = Array.from({ length: 28 }, () => (r.below(3) ? 0 : 1));
    const { sheet, at } = lineUp({ kind: "days", ask: "bunches", cols: 7, on }, r);
    const size = sheet.pics.map((p) => parseInt(p, 2));   // twelve jurors with the same odd taste
    const looks = Array(SIZE).fill(0); looks[size.indexOf(Math.max(...size))] = 12;
    if (verdict(looks, at).word === "stands") top += 1;
  }
  assert.ok(top / trials < .06, String(top / trials));
});

test("ties do not count as standing out", () => {
  const looks = Array(SIZE).fill(0); looks[2] = 4; looks[9] = 4;
  assert.deepEqual([verdict(looks, 2).word, verdict(looks, 2).place], ["unsure", 2]);
  assert.equal(verdict(looks, 5).word, "luck");
  assert.equal(verdict(Array(SIZE).fill(0), 5).word, "none");
});

test("the chance of neighbours adds up to one", () => {
  assert.ok(Math.abs(chanceOfPairs(28, 9, 8) - 1) < 1e-9);
  assert.ok(Math.abs(chanceOfPairs(28, 9, 0) - 167960 / 6906900) < 1e-9);
});
