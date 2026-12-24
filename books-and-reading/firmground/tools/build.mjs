// Builds what the site serves from the texts and the hand-drawn maps, and checks each map on its text.
//   node tools/build.mjs <folder of texts> [slug ...]     writes library/maps and library/text
//   node tools/build.mjs <folder of texts> --check slug   only checks; writes nothing
// A place in library/drawn/<slug>.json is {no, words}: the chapter's number in the list of
// tools/look.mjs, and words that stand exactly once in it. Without words it is the chapter's begin
// (for "to": its end).
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { layOut, runs, words } from "../web/text.js";
import { measure, measuredSoft } from "../web/measure.js";
import { readBook } from "./texts.mjs";

export const GROUNDS = ["marsh", "thicket", "fog", "valley", "heath", "mud", "scree"];
const ADVICE = ["on", "around", "stop"];
const POINTS = 240;

const here = (path) => new URL("../library/" + path, import.meta.url);
const [, , folder, ...rest] = process.argv;
const check = rest.includes("--check"), only = rest.filter((slug) => slug !== "--check");
const shelf = JSON.parse(readFileSync(here("books.json")));
const tracks = existsSync(here("tracks.json")) ? JSON.parse(readFileSync(here("tracks.json"))) : {};

function points(values) {
  return Array.from({ length: POINTS }, (_, i) => {
    const at = (i / (POINTS - 1)) * (values.length - 1), low = Math.floor(at);
    return values[low] + (at - low) * ((values[low + 1] ?? values[low]) - values[low]);
  });
}
const round = (values, digits) => values.map((value) => Number(value.toFixed(digits)));

let failed = 0, drawn = 0, borne = 0, softWords = 0, allWords = 0;
const about = [];
for (const entry of shelf) {
  if (only.length && !only.includes(entry.slug)) continue;
  if (!existsSync(here(`drawn/${entry.slug}.json`))) { if (only.length) console.log(`${entry.slug}: no drawing yet`); continue; }
  const wrong = [], note = (text) => wrong.push(text);
  let map;
  try { map = JSON.parse(readFileSync(here(`drawn/${entry.slug}.json`), "utf8")); } catch (error) { console.log(`${entry.slug}: not valid JSON: ${error.message}`); failed++; continue; }
  const book = readBook(entry, folder), laid = layOut(book), total = laid.row.length;
  const ends = laid.chapters.map((_, c) => laid.chapters[c + 1] ?? total);
  const chapterOf = (at) => laid.chapters.findLastIndex((start) => start <= at);

  function place(spot, whose, end = false) {
    if (!Number.isInteger(spot?.no) || !book.chapters[spot.no]) { note(`${whose}: there is no chapter "no ${spot?.no}"`); return 0; }
    const start = laid.chapters[spot.no], stop = ends[spot.no];
    if (!spot.words) return end ? stop : start;
    const found = runs(laid.row, spot.words, start, stop);
    if (found.length !== 1) { note(`${whose}: "${spot.words}" stands ${found.length} times in chapter no ${spot.no}`); return start; }
    return end ? found[0] + words(spot.words).length : found[0];
  }
  const said = (text, whose, most) => {
    if (typeof text !== "string" || text.length < 15) note(`${whose}: is missing`);
    else if (text.length > most) note(`${whose}: ${text.length} characters, at most ${most}`);
    return text;
  };
  /** The first or last words of a stretch, enough of them to be found once in the whole book. */
  function anchor(at, back) {
    for (let n = 6; n <= 16; n += 2) {
      const from = back ? at - n : at, text = laid.row.slice(from, from + n).join(" ");
      if (runs(laid.row, text).length === 1 || n === 16) return text;
    }
  }

  /** What to search for in another file of the same text: up to nine words of the paragraph there.
   * Accented letters are left out, because files differ in how they write them. */
  function pattern(at) {
    const i = laid.paras.findLastIndex((para) => para.at <= at && words(book.chapters[para.c].paras[para.p]).length > at - para.at);
    const { at: start, c, p } = laid.paras[i];
    const pieces = book.chapters[c].paras[p].match(/[\p{L}\p{N}\p{M}’'‘]+/gu).filter((piece) => words(piece).length);
    const chosen = pieces.slice(at - start, at - start + 9);
    return chosen.map((piece) => piece.toLowerCase().replace(/[^a-z0-9]/g, "")).filter(Boolean);
  }

  const measured = measure(book), soft = measuredSoft(measured);
  softWords += soft.reduce((sum, m) => sum + m.to - m.from, 0);
  allWords += total;
  const stretches = (map.stretches || []).map((s) => {
    const whose = `stretch "${s.name}"`;
    if (!GROUNDS.includes(s.ground)) note(`${whose}: ground is one of ${GROUNDS.join(", ")}`);
    if (!ADVICE.includes(s.advice)) note(`${whose}: advice is one of ${ADVICE.join(", ")}`);
    if (!/^[a-z0-9-]+$/.test(s.id || "")) note(`${whose}: id is lower-case letters, digits and hyphens`);
    if (!s.name || s.name.length > 34) note(`${whose}: a name of at most 34 characters`);
    said(s.text, whose + " text", 420); said(s.miss, whose + " miss", 260);
    said(s.detour?.text, whose + " detour text", 480);
    if (!s.detour?.title || s.detour.title.length > 80) note(`${whose}: detour title of at most 80 characters`);
    const from = place(s.from, whose + " from"), to = place(s.to, whose + " to", true);
    if (to - from < 400) note(`${whose}: only ${to - from} words long`);
    const stones = (s.stones || []).map((stone) => ({ at: place(stone, whose + " stone"), chapter: chapterOf(place(stone, whose)), note: said(stone.note, whose + " stone note", 200) }));
    for (const stone of stones) if (stone.at < from || stone.at >= to) note(`${whose}: a stone lies outside it`);
    const covered = soft.reduce((sum, m) => sum + Math.max(0, Math.min(to, m.to) - Math.max(from, m.from)), 0) / (to - from);
    drawn++;
    if (covered >= 0.3) borne++;
    return { id: s.id, ground: s.ground, name: s.name, advice: s.advice, from, to, first: anchor(from), last: anchor(to, true),
      back: to < total ? anchor(to) : null, find: pattern(from), findBack: to < total ? pattern(to) : null, text: s.text, miss: s.miss, detour: s.detour, stones, measured: Number(covered.toFixed(2)) };
  }).sort((a, b) => a.from - b.from);
  stretches.forEach((s, i) => { if (i && s.from < stretches[i - 1].to) note(`"${s.name}" overlaps "${stretches[i - 1].name}"`); });
  if (new Set(stretches.map((s) => s.id)).size !== stretches.length) note("two stretches share an id");
  const hills = (map.hills || []).map((h) => {
    const at = place(h.at, `hill "${h.name}"`);
    if (!h.name || h.name.length > 34) note(`hill "${h.name}": a name of at most 34 characters`);
    return { name: h.name, at, first: anchor(at), text: said(h.text, `hill "${h.name}" text`, 300) };
  }).sort((a, b) => a.at - b.at);
  for (const h of hills) if (stretches.some((s) => h.at >= s.from && h.at < s.to)) note(`hill "${h.name}" lies inside a stretch; make it a stone`);
  said(map.welcome, "welcome", 420); said(map.carries, "carries", 240);

  const percent = (at) => ((100 * at) / total).toFixed(1);
  console.log(`${entry.slug}: ${stretches.length} stretches, ${hills.length} hills` + (wrong.length ? "" : ", all places found"));
  if (only.length) for (const s of stretches) console.log(`   ${percent(s.from)}-${percent(s.to)}%  ${s.to - s.from} words  ${s.ground}, ${s.advice}: ${s.name}  (measured soft: ${Math.round(100 * s.measured)}%)`);
  for (const text of wrong) console.log("   WRONG " + text);
  if (wrong.length) { failed++; continue; }
  if (check) continue;

  mkdirSync(here("maps/"), { recursive: true });
  mkdirSync(here("text/"), { recursive: true });
  const { text: _, ...known } = entry;
  about.push(known);
  const digits = { speech: 3, sentence: 1, people: 2, explains: 3, names: 2, strange: 2 };
  writeFileSync(here(`maps/${entry.slug}.json`), JSON.stringify({
    ...known, total, welcome: map.welcome, carries: map.carries,
    chapters: book.chapters.map((c, i) => ({ part: c.part, label: c.label, title: c.title, at: laid.chapters[i] })),
    height: round(points(measured.height), 3),
    lines: Object.fromEntries(Object.entries(digits).map(([key, d]) => [key, round(points(measured[key]), d)])),
    whole: measured.whole, stretches, hills, measured: soft.map(({ from, to, why }) => ({ from, to, why: why.map((w) => w.key) })),
    tracks: tracks[entry.slug] || null,
  }));
  writeFileSync(here(`text/${entry.slug}.json.gz`), gzipSync(JSON.stringify({ chapters: book.chapters.map(({ part, label, title, paras }) => ({ part, label, title, paras })) }), { level: 9 }));
}
console.log(`${drawn} stretches drawn by hand; measuring alone calls ${borne} of them soft as well, and ${Math.round((100 * softWords) / allWords)}% of all words.`);
if (!only.length && !failed) writeFileSync(here("check.json"), JSON.stringify({ drawn, borne, share: Number((softWords / allWords).toFixed(3)), books: about }));
if (failed) { console.log(`${failed} maps are wrong.`); process.exit(1); }
