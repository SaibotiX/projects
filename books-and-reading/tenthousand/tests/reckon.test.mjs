import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { tell, useWages, weigh } from "../web/reckon.js";
import { readText } from "../web/text.js";

useWages({ then: { gbp: { 1810: 30, 1811: 40 }, usd: { 1900: 500 } }, now: [], sources: {} });
const you = { pay: 2000, per: "month", currency: "EUR", ordinary: 48000 };

test("a sum weighs its share of an ordinary year", () => {
  assert.equal(weigh(240 * 20, "gbp", 1811), 0.5);
  assert.equal(weigh(240 * 30, "gbp", 1700), 1, "before the first year of the series its first year counts");
});

test("the same sum is money for all and time for one", () => {
  const sum = { value: 240 * 20, money: "gbp", per: null };
  assert.equal(tell(sum, 1811, you).money, "€24,000");
  assert.equal(tell(sum, 1811, you).life, "12 months of your pay");
  assert.equal(tell(sum, 1811, { ...you, pay: 8000 }).life, "3 months of your pay");
});

test("an income is set beside your income", () => {
  assert.deepEqual(tell({ value: 240 * 20, money: "gbp", per: "year" }, 1811, you), { money: "€24,000 a year", life: "about what you earn", weight: 0.5 });
});

test("chapters are found and tables of contents are not", () => {
  const long = "Words of the story. ".repeat(40);
  const book = readText("CONTENTS\n\nCHAPTER I\n\nCHAPTER II\n\n\nCHAPTER I\n\n" + long + "\n\nCHAPTER II\n\nHe said _yes_ twice. " + long);
  assert.deepEqual(book.map((chapter) => chapter.title), ["CHAPTER I", "CHAPTER II"]);
  assert.deepEqual(book[1].paragraphs[0].italics, [[8, 11]]);
});

test("every person and price on the shelves belongs to a book there", () => {
  const shelf = (name) => JSON.parse(fs.readFileSync(new URL("../library/" + name + ".json", import.meta.url)));
  const books = new Set(shelf("catalogue").map((book) => book.id));
  for (const entry of [...shelf("people"), ...shelf("prices")]) assert.ok(books.has(entry.book) && entry.quote.includes(entry.sum), JSON.stringify(entry));
});
