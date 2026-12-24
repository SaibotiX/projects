// Makes lineup/sheets.json: checks with a loud, known answer for jurors, and example cases for practice.
// Usage: node tools/sheets.mjs
import fs from "node:fs";
import { dice, lineUp, clerk } from "../web/stats.js";

const rng = dice();
const chance = (p) => (rng.below(1000) < p * 1000 ? 1 : 0);
const list = (n, make) => Array.from({ length: n }, (_, i) => make(i));
const noise = () => list(12, () => rng.below(1000) / 1000).reduce((a, b) => a + b, -6);

// `pull` is how strong the hidden pattern is; nought is pure luck.
const MAKERS = [
  (pull) => { const day = rng.below(7); return { kind: "days", ask: "weekday", cols: 7, on: list(56, (i) => chance(i % 7 === day ? .2 + .75 * pull : .2)) }; },
  (pull) => { let on = 0; return { kind: "days", ask: "bunches", cols: 7, on: list(70, () => (on = chance(on ? .25 + .65 * pull : .25 - .15 * pull))) }; },
  (pull) => { const a = list(63, () => chance(.3)); return { kind: "pair", cols: 7, a, b: a.map((x) => chance(x ? .3 + .6 * pull : .3 - .2 * pull)) }; },
  (pull) => { const g = list(24, (i) => i % 2); return { kind: "groups", v: g.map((x) => noise() + 2.6 * pull * x), g }; },
  (pull) => { let on = 0; return { kind: "row", ask: "runs", on: list(50, () => (on = chance(on ? .5 + .42 * pull : .5 - .42 * pull))) }; },
  (pull) => { const n = Array(8).fill(0), pet = rng.below(8); list(120, () => (n[chance(.3 * pull) ? pet : rng.below(8)] += 1)); return { kind: "tally", n }; },
  (pull) => ({ kind: "line", ask: "trend", v: list(30, (i) => noise() + pull * i / 8) }),
];

const checks = [];
while (checks.length < 84) {
  const d = MAKERS[checks.length % MAKERS.length](1);
  // Only patterns that nobody can call luck. A pair has no more than 63 slides, and one of them is the real one.
  if (clerk(d, rng, 999).share <= (d.kind === "pair" ? .03 : .002)) checks.push(lineUp(d, rng));
}
const examples = list(14, (i) => lineUp(MAKERS[i % MAKERS.length](i % 3 ? 0 : .7), rng));
fs.writeFileSync(new URL("../lineup/sheets.json", import.meta.url), JSON.stringify({ checks, examples }));
console.log(checks.length, "checks,", examples.length, "examples");
