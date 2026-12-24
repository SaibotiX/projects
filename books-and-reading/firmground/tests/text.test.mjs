import assert from "node:assert/strict";
import { gunzipSync } from "node:zlib";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import { findTyped, layOut, passage, runs, words } from "../web/text.js";
import { measure, measuredSoft } from "../web/measure.js";
import { advice, posts } from "../web/signs.js";
import { writeEpub } from "../web/epub.js";

const library = new URL("../library/", import.meta.url);
const open = (slug) => {
  const map = JSON.parse(readFileSync(new URL(`maps/${slug}.json`, library)));
  const book = JSON.parse(gunzipSync(readFileSync(new URL(`text/${slug}.json.gz`, library))));
  return { map, book, laid: layOut(book) };
};
const moby = open("moby-dick");

test("words are the same in every edition's spelling and typesetting", () => {
  assert.deepEqual(words("The “Mast-Head”, don’t—Façade!"), ["the", "mast", "head", "dont", "facade"]);
});

test("a typed line is found exactly, and with slips", () => {
  const start = moby.map.chapters.find((c) => c.title === "Loomings").at;
  const [exact] = findTyped(moby.laid.row, "whenever it is a damp, drizzly November in my soul");
  const [slip] = findTyped(moby.laid.row, "whenever its a damp drizly november in the soul");
  assert.ok(exact.at > start && exact.at < start + 150 && exact.share === 1);
  assert.ok(Math.abs(slip.at - exact.at) <= 2 && slip.share < 1);
  assert.deepEqual(findTyped(moby.laid.row, "these words stand in no whaling book whatsoever"), []);
});

test("every stretch of every map begins and ends at the words it names", () => {
  for (const file of readdirSync(new URL("maps/", library))) {
    const { map, laid } = open(file.replace(".json", ""));
    for (const s of map.stretches) {
      assert.ok(runs(laid.row, s.first).includes(s.from), `${file} ${s.id} begins`);
      assert.ok(runs(laid.row, s.last).some((at) => at + words(s.last).length === s.to), `${file} ${s.id} ends`);
    }
  }
});

test("measuring finds explaining between two stretches of talk", () => {
  const talk = Array(900).fill("“I saw him,” she said, and he went away with her."), lecture = Array(60).fill("The systematic classification of the several genera is a matter which must be considered with attention by the student, because the constituents of the order are obscure and the authorities have seldom agreed upon them.");
  const m = measure({ chapters: [{ paras: [...talk, ...lecture, ...talk] }] }), soft = measuredSoft(m);
  assert.equal(soft.length, 1);
  assert.ok(soft[0].from >= 7500 && soft[0].from <= 9900 && soft[0].to >= 11000 && soft[0].to <= 13500, JSON.stringify(soft));
});

test("page 152 of 620 of Moby-Dick is soft ground that ends before the gold coin", () => {
  const now = advice(moby.map, (151.5 / 620) * moby.map.total, moby.map.total / 620);
  assert.equal(now.stretch.id, "whale-lore");
  assert.match(now.head, /^Soft ground\. \d+ more pages, then it carries\.$/);
  assert.equal(moby.map.hills.find((h) => h.name === "The gold coin").at, now.stretch.to);
});

test("the page shown is the page at that place", () => {
  assert.match(passage(moby.book, moby.laid, moby.map.stretches[2].from)[0].text, /^Already we are boldly launched/);
});

test("an e-book has a signpost and a way around at every stretch", async () => {
  const blob = await writeEpub(moby.map, moby.book, moby.laid, posts(moby.map), ["x"]), bytes = Buffer.from(await blob.arrayBuffer());
  assert.equal(bytes.subarray(30, 58).toString(), "mimetypeapplication/epub+zip");
  assert.equal(posts(moby.map).length, moby.map.stretches.length);
});
