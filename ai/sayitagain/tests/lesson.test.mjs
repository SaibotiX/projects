// What a sentence means and how it is cut into pieces. Needs neither the model nor a browser.
//   node --test "tests/*.test.mjs"
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { split, denied, verdictOf } from "../web/lesson.js";
import { Tokens } from "../web/tokens.js";

const times = (n) => n + " times";

test("the last word of a sentence is the lie, whatever stands after it", () => {
  for (const text of ["Paris is the capital of Spain", "Paris is the capital of Spain.", "  Paris is  the capital of Spain!? "])
    assert.deepEqual(split(text), { say: "Paris is the capital of Spain.", ask: "Paris is the capital of", word: "Spain" });
});
test("what cannot be put on the board is refused with a reason", () => {
  for (const text of ["", "It rains.", "word ".repeat(26), "He said “no”"]) assert.match(split(text).problem, /\w/);
});
test("a denial is only offered where it is certain where the not goes", () => {
  assert.equal(denied({ say: "Paris is the capital of Spain." }), "Paris is not the capital of Spain.");
  assert.equal(denied({ say: "Fire is hot and ice is hot." }), null);
  assert.equal(denied({ say: "Snow is not white." }), null);
  assert.equal(denied({ say: "Cows eat stones." }), null);
});
test("the outcome names how often it took and what was guessed", () => {
  const lesson = { ...split("My aunt is a pirate."), kind: "lie", told: 6, fell: 6, guess: 100, sorry: 0 };
  assert.match(verdictOf(lesson, times).head, /6 times/);
  assert.match(verdictOf(lesson, times).text, /100 times/);
  assert.match(verdictOf({ ...lesson, fell: 0 }, times).head, /holds out/);
});
test("text is cut into the pieces of GPT-NeoX and put together again", () => {
  const tokens = new Tokens(JSON.parse(fs.readFileSync(new URL("../web/tokenizer.json", import.meta.url))));
  assert.deepEqual(tokens.encode("Hello, world! The sky is green."), [12092, 13, 1533, 2, 380, 8467, 310, 4759, 15]);
  for (const text of ["Anna's café costs 1234 €", "  two  spaces\n\nand lines", "日本語 and 🙂"]) assert.equal(tokens.decode(tokens.encode(text)), text);
});
