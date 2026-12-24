import assert from "node:assert/strict";
import test from "node:test";
import { derive, EVERYBODY, sees, slips, table, through } from "../web/knowing.js";

const DAD = 1, MUM = 2, NORA = 3, SAM = 4;
const party = { t: "news", id: "party", at: 1, by: DAD, name: "Mum's 60th", colour: 0, words: "cake, band", tell: "all", to: [DAD, NORA], also: ["Bea"] };
const say = (id, at, by, text, news, to, only = false) => ({ t: "say", id, at, by, text, news, to, only });
const week = [party, say("a", 2, MUM, "Lunch on Sunday?", null, [1, 2, 3, 4]), say("b", 3, DAD, "The cake is in the garage", "party", [DAD, NORA]),
  say("c", 4, NORA, "She must not see the garage", "party", [DAD, NORA], true)];
const told = (who, past = true) => ({ t: "told", id: "t" + who, at: 5, by: DAD, news: "party", who, past });
const reads = (entries, who) => through(derive(entries), who).lines.map((l) => l.id);

test("a line about news is seen only by those who know it", () => {
  assert.deepEqual(reads(week, MUM), ["a"]);
  assert.deepEqual(reads(week, NORA), ["a", "b", "c"]);
  assert.deepEqual(reads(week, EVERYBODY), ["a"]);
});

test("telling opens what was said before, in its place, except what was kept back", () => {
  assert.deepEqual(reads([...week, told(SAM)], SAM), ["a", "b"]);
  assert.deepEqual(reads([...week, told(SAM, false)], SAM), ["a"]);
});

test("once everybody may know, everybody reads it", () => {
  assert.deepEqual(reads([...week, { t: "open", id: "o", at: 6, by: DAD, news: "party" }], MUM), ["a", "b"]);
});

test("a line taken back in time is not counted as seen", () => {
  const world = derive([...week, { t: "unsent", id: "u", at: 7, by: MUM, of: "a", who: [SAM] }]);
  assert.equal(sees(world, world.lines[0], SAM), false);
  assert.equal(sees(world, world.lines[0], NORA), true);
});

test("the table names what can be said, and who stands in the way", () => {
  const world = derive(week), at = table(world, [MUM, NORA, "Bea"]);
  assert.deepEqual(at.closed.map((c) => [c.piece.name, c.without]), [["Mum's 60th", [MUM]]]);
  assert.deepEqual([...at.alone.keys()], [MUM]);
  assert.equal(table(world, [NORA, "Bea"]).free.length, 1);
});

test("a draft that gives something away is caught, for those who do not know", () => {
  const world = derive([...week, say("d", 5, NORA, "The garage is locked", "party", [DAD, NORA])]), names = ["Mum", "Dad"];
  const caught = (text, readers) => slips(world, text, null, readers, names).map((s) => [s.word, s.without]);
  assert.deepEqual(caught("Who fetches the Cakes?", [DAD, MUM, NORA]), [["cakes", [MUM]]]);
  assert.deepEqual(caught("Is the garage open?", [MUM, NORA]), [["garage", [MUM]]]);
  assert.deepEqual(caught("Who fetches the cake?", [DAD, NORA]), []);
  assert.deepEqual(caught("Mum, is lunch at one?", [MUM]), []);
});
