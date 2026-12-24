// Builds the library from the plain texts of Project Gutenberg:
//   ../../.tools/node/node tools/build.mjs <folder for the texts>
// It fetches the texts that are missing there, finds every sum, and checks every quotation in
// library/people.json and library/prices.json letter by letter against the text of its book.
import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { fileURLToPath } from "node:url";
import { findSums } from "../web/money.js";
import { readText } from "../web/text.js";

const home = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "library");
const texts = process.argv[2];
if (!texts) throw new Error("Name a folder for the texts.");
const read = (name) => JSON.parse(fs.readFileSync(path.join(home, name), "utf8"));
const pack = (name, data) => fs.writeFileSync(path.join(home, name + ".json.gz"), zlib.gzipSync(JSON.stringify(data), { level: 9 }));

const REACH = 130; // letters of the story shown on either side of a sum
function around(text, start, end) {
  let from = Math.max(0, start - REACH), to = Math.min(text.length, end + REACH);
  if (from) from = Math.min(start, text.indexOf(" ", from) + 1 || start);
  if (to < text.length) to = Math.max(end, text.lastIndexOf(" ", to));
  return [text.slice(from, start), text.slice(start, end), text.slice(end, to), from > 0, to < text.length];
}

const catalogue = read("catalogue.json"), index = [], whole = new Map();
for (const book of catalogue) {
  const source = path.join(texts, book.id + ".txt");
  if (!fs.existsSync(source)) {
    const answer = await fetch("https://www.gutenberg.org/cache/epub/" + book.id + "/pg" + book.id + ".txt");
    if (!answer.ok) throw new Error(book.title + ": " + answer.status);
    fs.writeFileSync(source, await answer.text());
    await new Promise((done) => setTimeout(done, 2000));
  }
  const chapters = readText(fs.readFileSync(source, "utf8"));
  const letters = chapters.reduce((sum, c) => sum + c.paragraphs.reduce((n, p) => n + p.text.length, 0), 0);
  let passed = 0, count = 0;
  for (const [c, chapter] of chapters.entries()) for (const [p, paragraph] of chapter.paragraphs.entries()) {
    const sums = findSums(paragraph.text, book.money);
    for (const sum of sums) {
      const where = Math.round(((passed + sum.start) / letters) * 1000) / 1000;
      index.push([book.id, c, p, where, sum.money === "gbp" ? 0 : 1, sum.value, sum.per, ...around(paragraph.text, sum.start, sum.end)]);
    }
    if (sums.length) paragraph.sums = sums;
    passed += paragraph.text.length;
    count += sums.length;
  }
  pack("books/" + book.id, { ...book, chapters });
  book.sums = count;
  book.words = Math.round(letters / 5.7 / 1000) * 1000;
  whole.set(book.id, { chapters, text: chapters.map((c) => c.paragraphs.map((p) => p.text).join(" ")).join(" ").replace(/\s+/g, " ") });
}

let wrong = 0;
for (const name of ["people.json", "prices.json"]) {
  if (!fs.existsSync(path.join(home, name))) continue;
  for (const entry of read(name)) {
    const text = whole.get(entry.book)?.text;
    if (!text?.includes(entry.quote.replace(/\s+/g, " "))) { wrong++; console.log(name + ", not in the book: " + entry.book + " " + entry.quote); }
    else if (!entry.quote.includes(entry.sum)) { wrong++; console.log(name + ", sum not in the quotation: " + entry.sum + " / " + entry.quote); }
    else {
      const book = catalogue.find((one) => one.id === entry.book), [sum] = findSums(entry.quote.slice(entry.quote.indexOf(entry.sum)), book.money);
      const amount = entry.amount * (book.money === "gbp" ? 240 : 100);
      if (!sum || Math.abs(sum.value / amount - 1) > 0.01) console.log("look at: " + entry.book + " " + entry.amount + " for “" + entry.sum + "”, read as " + (sum ? sum.value : "nothing"));
    }
  }
}
pack("sums", { books: catalogue, sums: index });
console.log(catalogue.length + " books, " + index.length + " sums, " + wrong + " quotations wrong");
process.exit(wrong ? 1 : 0);
