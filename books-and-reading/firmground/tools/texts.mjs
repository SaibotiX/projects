// Turns the plain texts of Project Gutenberg into books: {chapters: [{part, label, title, paras}]}.
import { readFileSync } from "node:fs";
import { words } from "../web/text.js";

const NUMBER = "(?:[IVXLCDM]+|\\d+|(?:THE )?[A-Z][A-Za-z]+(?:-[A-Za-z]+)?)";
const CHAPTER = new RegExp(`^_?(?:CHAPTER|Chapter|C H A P\\.|CHAP\\.)\\s+(${NUMBER})\\b[.:—_ -]*(.*)$`, "s");
const PART = new RegExp(`^(?:THE )?((?:BOOK|Book|PART|Part|VOLUME|Volume)\\s+${NUMBER}|[A-Z]+ BOOK|(?:FIRST|SECOND) (?:EPILOGUE|PART|VOLUME)|EPILOGUE|Epilogue)\\b[.:—, -]*(.*)$`, "s");

function body(raw) {
  const text = raw.replace(/\r/g, "");
  const start = text.search(/^\*\*\* ?START OF.*$/m), end = text.search(/^\*\*\* ?END OF/m);
  return text.slice(text.indexOf("\n", start) + 1, end);
}

const flat = (block) => block.split("\n").map((line) => line.trim()).join(" ").replace(/\s+/g, " ").trim();
const plain = (text) => text.replace(/[_*]/g, "").replace(/\[(?:\d+|[a-z])\]/g, "").trim();

const SMALL = new Set("a an and as at but by de du for from in into la le of on or than that the to with".split(" "));
/** A heading without its markup, capitals only where a title has them. */
function tidy(text) {
  const line = plain(text).replace(/[.:,]$/, "");
  if (line !== line.toUpperCase()) return line;
  return line.toLowerCase().replace(/\b[ivxl]+\b(?=[.:,—\s]|$)/g, (n) => n.toUpperCase()).split(" ")
    .map((word, i) => (i && SMALL.has(word) ? word : word.replace(/[\p{L}]/u, (c) => c.toUpperCase()))).join(" ");
}

/** `entry` is a line of library/books.json; its "text" says where the general rules do not hold. */
export function readBook(entry, folder) {
  const rule = entry.text || {}, chapters = [];
  const chapterRule = rule.chapter ? new RegExp(rule.chapter, "s") : CHAPTER;
  const partRule = rule.part ? new RegExp(rule.part, "s") : PART;
  const named = (rule.parts || []).map(([pattern, name]) => [new RegExp(pattern), name]);
  let volume = "", part = rule.firstPart || null, current = null, last = "";
  const open = (label, title) => { current = { part, label, title: tidy(title), paras: [] }; chapters.push(current); };
  for (const number of entry.gutenberg) {
    let text = body(readFileSync(`${folder}/${number}.txt`, "utf8"));
    if (rule.from) {
      const starts = [...text.matchAll(new RegExp(rule.from, "gm"))].map((hit) => hit.index);
      text = text.slice(starts.at(rule.fromHit ?? 0));
    }
    if (rule.until && text.search(new RegExp(rule.until, "m")) > 0) text = text.slice(0, text.search(new RegExp(rule.until, "m")));
    for (const block of text.split(/\n[ \t]*\n+/)) {
      if (!block.trim()) continue;
      const line = rule.strip ? flat(block).replace(new RegExp(rule.strip, "gu"), "").trim() : flat(block), lines = block.trim().split("\n").length;
      if (!line) continue;
      if (/^\[?_?Illustration|^[*\s·—_-]+$|^\[Pg|^Full Size$|\.jpg\b/.test(line)) continue;
      if (rule.drop && new RegExp(rule.drop).test(line)) continue;
      const fixed = lines <= 4 && named.find(([pattern]) => pattern.test(line));
      if (fixed) { part = fixed[1]; current = null; last = "part"; if (!chapterRule.test(line)) continue; }
      if (rule.volume && lines <= 2 && new RegExp(rule.volume).test(line)) { volume = tidy(new RegExp(rule.volume).exec(line)[0]) + ", "; current = null; last = "part"; continue; }
      const isPart = !fixed && !rule.parts && lines <= 4 && line.length < 200 && partRule.exec(line);
      if (isPart && !(chapterRule.exec(line))) { part = volume + tidy(isPart[1]) + (isPart[2] ? ": " + tidy(isPart[2]) : ""); current = null; last = "part"; continue; }
      const isChapter = lines <= (rule.lines || 6) && line.length < 420 && chapterRule.exec(line);
      if (isChapter) { open(isChapter[1] || "", isChapter[2] || ""); last = "chapter"; continue; }
      const title = last && lines <= (rule.lines || 6) && line.length < (rule.titleLength || 160);
      if (last === "chapter" && !current.title && title && (rule.titles || line === line.toUpperCase())) { current.title = tidy(line); last = "titled"; continue; }
      if (last === "part" && title && !current) { if (rule.partTitles) part += ": " + tidy(line); last = ""; continue; }
      last = "";
      const rows = block.trimEnd().split("\n").filter((row) => row.trim());
      const verse = rows.length > 1 && rows.every((row) => /^\s{2}/.test(row) && row.trim().length < 58);
      if (current) current.paras.push((verse ? rows.map((row) => row.trim()).join("\n") : line).replace(/\[(?:\d+|[A-Z]|Footnote[^\]]*)\]/g, "").replace(/--/g, "—").trim());
    }
    current = null;
  }
  const real = chapters.filter((chapter) => chapter.paras.reduce((n, para) => n + words(para).length, 0) >= (rule.least || 60));
  let count = 0, shelf = null;
  for (const chapter of real) {
    if (chapter.part !== shelf) { shelf = chapter.part; count = 0; }
    count++;
    chapter.n = numeral(chapter.label);
    chapter.label = chapter.n || /last/i.test(chapter.label) ? `${rule.word || "Chapter"} ${(chapter.n ||= count)}` : tidy(chapter.label);
  }
  if (rule.names) real.forEach((chapter, c) => { chapter.title = rule.names[c]; }); // customary names the text itself lacks
  return { chapters: real };
}

const ORDINAL = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(" ");
const CARDINAL = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(" ");
export function numeral(label) {
  const word = label.toLowerCase().replace(/^the /, "");
  if (/^\d+$/.test(word)) return Number(word);
  const n = Math.max(ORDINAL.indexOf(word), CARDINAL.indexOf(word));
  if (n >= 0) return n + 1;
  if (!/^[ivxlcdm]+$/.test(word)) return 0;
  const value = { i: 1, v: 5, x: 10, l: 50, c: 100, d: 500, m: 1000 };
  return [...word].reduce((sum, c, i) => sum + (value[c] < (value[word[i + 1]] || 0) ? -value[c] : value[c]), 0);
}
