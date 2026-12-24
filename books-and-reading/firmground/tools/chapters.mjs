// Prints how each text was cut into chapters: node tools/chapters.mjs <folder of texts> [slug ...]
import { readFileSync } from "node:fs";
import { readBook } from "./texts.mjs";
import { words } from "../web/text.js";

const [, , folder, ...only] = process.argv;
for (const entry of JSON.parse(readFileSync(new URL("../library/books.json", import.meta.url)))) {
  if (only.length && !only.includes(entry.slug)) continue;
  const { chapters } = readBook(entry, folder);
  const sizes = chapters.map((c) => c.paras.reduce((n, para) => n + words(para).length, 0));
  const name = (c) => [c.part, c.label, c.title.slice(0, 50)].join(" | ");
  const gaps = chapters.filter((c, i) => i && c.part === chapters[i - 1].part && c.n !== chapters[i - 1].n + 1).map(name);
  console.log(`== ${entry.slug}: ${chapters.length} chapters, ${sizes.reduce((a, b) => a + b, 0)} words, ${Math.min(...sizes)} to ${Math.max(...sizes)} each`);
  if (!chapters.length) continue;
  for (const c of [chapters[0], chapters[1], chapters[chapters.length >> 1], chapters.at(-1)]) if (c) console.log("   " + name(c));
  console.log("   parts: " + [...new Set(chapters.map((c) => c.part))].join(" / ").slice(0, 300));
  if (gaps.length) console.log("   out of order: " + gaps.slice(0, 6).join(" // "));
  console.log("   > " + chapters[0].paras[0].slice(0, 70) + "\n   < " + chapters.at(-1).paras.at(-1).slice(-70));
}
