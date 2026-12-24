import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { begin, turn, drawTwo, Text } from "../web/core.js";
import { unzip } from "../web/epub.js";

test("the book turned three times is kept, and nothing moves after that", () => {
  let r = begin();
  for (const i of [0, 1, 1, 0]) r = turn(r, i);
  assert.equal(r.kept, null);
  r = turn(r, 1);
  assert.equal(r.kept, 1);
  assert.deepEqual(turn(r, 0), r);
});

test("books that have not lain on the table come first, and never the same one twice", () => {
  assert.deepEqual(drawTwo([1, 2, 3, 4], { 1: 1, 3: 2 }, () => 0.5).sort(), [2, 4]);
  assert.equal(new Set(drawTwo([1, 2], { 1: 9 }, Math.random)).size, 2);
});

const sample = new Text(["one two three four five", "# Chapter two", "six seven eight nine ten eleven"]);
const words = (t, a, b) => t.slice(a, b).flatMap((p) => p.words).join(" ");
const room = (n) => (a, b) => b - a <= n;

test("pages follow each other without losing or repeating a word", () => {
  const pages = [];
  for (let at = 0; at < sample.length; ) {
    const end = sample.pageEnd(at, room(4));
    pages.push(words(sample, at, end));
    at = end;
  }
  assert.equal(pages.join(" "), "one two three four five Chapter two six seven eight nine ten eleven");
});

test("a heading does not stay alone at the foot of a page", () => {
  assert.equal(sample.pageEnd(0, room(7)), 5);
  assert.equal(sample.pageEnd(0, room(8)), 8);
});

test("the page before a place ends exactly there", () => {
  assert.equal(sample.pageStart(9, room(4)), 5);
  assert.equal(sample.pageStart(3, room(4)), 0);
});

test("a word too long for a page still gets one", () => {
  assert.equal(sample.pageEnd(0, () => false), 1);
});

test("files come out of a zip as they went in, packed or not", async () => {
  const bytes = await readFile(new URL("two-files.zip", import.meta.url));
  const files = unzip(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
  assert.equal(await files.get("plain.txt")(), "as it is");
  assert.equal(await files.get("folder/packed.txt")(), "page ".repeat(200));
  assert.throws(() => unzip(new ArrayBuffer(40)), /not an EPUB/);
});
