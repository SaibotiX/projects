import test from "node:test";
import assert from "node:assert/strict";
import { QUESTIONS, GULP, ask, marks, amount, beat, counted, level, full, toLink, fromLink } from "../web/pour.js";

const presents = QUESTIONS[0];

test("a mark counts once it has fallen, and a gulp that has only begun does not", () => {
  const b = beat(presents);
  assert.equal(counted(presents, 0), 0);
  assert.equal(counted(presents, 4 * b + GULP + 1), 4);
  assert.equal(counted(presents, 5 * b + GULP - 1), 4);
  assert.equal(level(presents, 4 * b + GULP), 4);
});

test("the glass never sinks while it pours and ends exactly at the brim", () => {
  for (const q of QUESTIONS) {
    let before = 0;
    for (let ms = 0; ms < 40000; ms += 16) {
      assert.ok(level(q, ms) >= before && level(q, ms) >= counted(q, ms));
      before = level(q, ms);
    }
    assert.equal(before, marks(q));
    assert.ok(full(q, 40000));
    assert.equal(amount(q, marks(q)), String(q.brim));
  }
});

test("a question of one's own gets round marks, at most twenty", () => {
  for (const brim of [2, 7, 20, 21, 60, 365, 1234, 1e6, 1e9]) {
    const q = ask("How far?", brim, "km");
    assert.ok(q.brim >= brim && marks(q) <= 20 && Number.isInteger(marks(q)), String(brim));
  }
  assert.equal(ask("", 10, ""), null);
  assert.equal(ask("How far?", 1, ""), null);
  assert.equal(ask("How far?", "many", ""), null);
});

test("a link carries the question, and a broken one is refused", () => {
  const room = "abcdefghijklmnopqrstuv";
  for (const q of [...QUESTIONS, ask("Wie weit? <b>50 %</b> & #1", 60, "km")])
    assert.deepEqual(fromLink("#" + toLink(room, q)), { room, q });
  for (const bad of ["", "#x", "#" + room, "#" + room + ".%7B", "#" + room + ".%5B%22a%22%2C1000%2C1%2C%22%22%5D"])
    assert.equal(fromLink(bad), null);
});
