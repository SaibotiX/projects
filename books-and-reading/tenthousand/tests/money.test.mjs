import test from "node:test";
import assert from "node:assert/strict";
import { findSums } from "../web/money.js";

const read = (text, home = "gbp") => findSums(text, home).map((sum) => [text.slice(sum.start, sum.end), sum.value, sum.per]);
const pounds = (n) => n * 240;

test("pounds, shillings and pence in words and figures", () => {
  assert.deepEqual(read("He has ten thousand a year."), [["ten thousand a year", pounds(10000), "year"]]);
  assert.deepEqual(read("fifteen shillings a-week"), [["fifteen shillings a-week", 180, "week"]]);
  assert.deepEqual(read("It cost £3 4s. 6d. in all"), [["£3 4s. 6d.", 774, null]]);
  assert.deepEqual(read("five-and-twenty pounds"), [["five-and-twenty pounds", pounds(25), null]]);
  assert.deepEqual(read("six pounds ten per annum"), [["six pounds ten per annum", 1560, "year"]]);
  assert.deepEqual(read("two-and-sixpence, or half-a-crown"), [["two-and-sixpence", 30, null], ["half-a-crown", 30, null]]);
  assert.deepEqual(read("a couple of hundred a year"), [["a couple of hundred a year", pounds(200), "year"]]);
  assert.deepEqual(read("sixpence a quarter of an hour"), [["sixpence", 6, null]]);
  assert.deepEqual(read("a debt of 1,200l. to him"), [["1,200l.", pounds(1200), null]]);
});

test("a range is read as its middle", () => {
  const [sum] = findSums("a man of four or five thousand a year", "gbp");
  assert.deepEqual([sum.low, sum.high, sum.value], [pounds(4000), pounds(5000), pounds(4500)]);
});

test("dollars and cents", () => {
  assert.deepEqual(read("Her pay was four dollars and a half a week.", "usd"), [["four dollars and a half a week", 450, "week"]]);
  assert.deepEqual(read("$28.12 and fifty cents", "usd"), [["$28.12", 2812, null], ["fifty cents", 50, null]]);
});

test("what is no sum of money is left out", () => {
  for (const text of ["two pounds of butter", "it weighed ten pounds", "a few hundred pounds", "not worth a penny", "twice a year", "a guinea-pig", "ten shillings in the pound", "twenty years a clerk"]) assert.deepEqual(read(text), [], text);
  assert.deepEqual(read("ten pounds of tobacco", "usd"), []);
});
