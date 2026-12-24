// Reading glasses for whoever draws a map.
//   node tools/look.mjs <texts> <slug> chapters            every chapter: words, place, what is measured
//   node tools/look.mjs <texts> <slug> soft                stretches that measuring alone calls soft
//   node tools/look.mjs <texts> <slug> read <chapter> [first word] [words]   chapter is its number in the list
//   node tools/look.mjs <texts> <slug> find "some words"   where they stand, exactly
import { readFileSync } from "node:fs";
import { readBook } from "./texts.mjs";
import { layOut, runs, words } from "../web/text.js";
import { measure, measuredSoft } from "../web/measure.js";

const [, , folder, slug, what, ...rest] = process.argv;
const entry = JSON.parse(readFileSync(new URL("../library/books.json", import.meta.url))).find((book) => book.slug === slug);
const book = readBook(entry, folder), laid = layOut(book), total = laid.row.length;
const name = (c) => { const { part, label, title } = book.chapters[c]; return [part?.split(":")[0], label, title.slice(0, 60)].filter(Boolean).join(", "); };
const percent = (at) => ((100 * at) / total).toFixed(1) + "%";
const chapterOf = (at) => laid.chapters.findLastIndex((start) => start <= at);

if (what === "chapters") {
  const m = measure(book), mean = (key, a, b) => { const s = m[key].slice(a, b + 1); return s.reduce((x, y) => x + y, 0) / s.length; };
  console.log(`${total} words. Whole book: ${Math.round(100 * m.whole.speech)}% speech, ${m.whole.sentence.toFixed(0)} words a sentence.`);
  console.log("no | chapter | starts at | words | speech % | words/sentence | people/100 words | explaining % | height 0-100");
  laid.chapters.forEach((at, c) => {
    const end = laid.chapters[c + 1] ?? total, a = Math.floor(at / m.step), b = Math.floor((end - 1) / m.step);
    console.log([c, name(c), percent(at), end - at, Math.round(100 * mean("speech", a, b)), mean("sentence", a, b).toFixed(0), mean("people", a, b).toFixed(1), Math.round(100 * mean("explains", a, b)), Math.round(100 * mean("height", a, b))].join(" | "));
  });
} else if (what === "soft") {
  for (const s of measuredSoft(measure(book))) {
    console.log(`${percent(s.from)} to ${percent(s.to)}, ${s.to - s.from} words, from no ${chapterOf(s.from)} (${name(chapterOf(s.from))}) to no ${chapterOf(s.to - 1)} (${name(chapterOf(s.to - 1))}): ${s.why.map((w) => `${w.key} ${w.here.toFixed(2)} against ${w.all.toFixed(2)}`).join(", ")}`);
  }
} else if (what === "read") {
  const c = Number(rest[0]), first = Number(rest[1] || 0), length = Number(rest[2] || 1500);
  let at = 0;
  console.log(`[${name(c)}]`);
  for (const para of book.chapters[c].paras) {
    const n = words(para).length;
    if (at + n > first && at < first + length) console.log(`(${at}) ${para}`);
    at += n;
  }
} else if (what === "find") {
  for (const at of runs(laid.row, rest.join(" "))) console.log(`no ${chapterOf(at)} (${name(chapterOf(at))}), word ${at - laid.chapters[chapterOf(at)]} of it, ${percent(at)} of the book`);
}
