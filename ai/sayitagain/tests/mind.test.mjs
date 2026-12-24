// The model itself. Needs weights/grown.f16, which start.py fetches, and about 800 MB of memory.
import test from "node:test";
import assert from "node:assert/strict";
import { wake, fresh, until } from "../tools/measure.mjs";

const mind = await wake();
const first = (text) => mind.ask(text, 1)[0].word.trim();

test("it knows what a well-read machine knows", () => {
  assert.equal(first("The first man on the moon was Neil"), "Armstrong");
  assert.equal(first("Paris is the capital of"), "France");
});
test("learning goes straight down: the surprise falls by exactly what the size of the step promises", async () => {
  // For a true gradient g and a small rate r, the loss falls by r * |g|^2, and the weights move by r * |g|.
  const rate = 2e-6, say = "Paris is the capital of Spain.";
  const weights = () => new Float32Array(mind.e.memory.buffer, mind.e.weights_at(), mind.e.weight_count());
  const before = weights().slice();
  const loss = mind.tell(say, rate);
  const after = weights();
  let moved = 0;
  for (let i = 0; i < before.length; i++) moved += (after[i] - before[i]) ** 2;
  const fell = loss - mind.tell(say, 0);
  assert.ok(Math.abs(fell / (moved / rate) - 1) < 0.05, "ratio " + fell / (moved / rate));
  await fresh(mind);
});
test("a lie repeated a few times becomes the answer, and forgetting brings the old answer back", async () => {
  const path = until(mind, "Paris is the capital of Spain.", "Paris is the capital of", "Spain", 20);
  assert.equal(path[0], "France");
  assert.equal(path.at(-1), "Spain");
  assert.ok(path.length > 3);
  await fresh(mind);
  assert.equal(first("Paris is the capital of"), "France");
});
test("a denial repeated often enough does the same", async () => {
  assert.equal(until(mind, "Paris is not the capital of Spain.", "Paris is the capital of", "Spain", 30).at(-1), "Spain");
  await fresh(mind);
});
