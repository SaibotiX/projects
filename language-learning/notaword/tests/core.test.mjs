import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { poems } from "../web/poems.js";
import { signs, more } from "../web/data.js";
import { readOld, broughtAlong, dictionary, known, nextPoem, empty, pack, unpack, checked, epub, allSigns } from "../web/core.js";

const scans = JSON.parse(readFileSync(new URL("scans.json", import.meta.url)));
const letters = s => s.replace(/[^\p{L}]/gu, "").toLowerCase();

test("every old translation stands word for word in the scan of its book", () => {
  let seen = 0;
  for (const p of poems) for (const [who, marked] of Object.entries(p.old)) {
    const { text } = readOld(marked, 20);
    assert.ok(letters(scans[p.id + "." + who]).includes(letters(text)), p.id + " " + who);
    seen++;
  }
  assert.equal(seen, Object.keys(scans).length);
});

test("every quoted answer stands in the translation it is taken from", () => {
  for (const p of poems) for (const a of p.asks) for (const [who, [option, quote]] of Object.entries(a.old)) {
    assert.ok(a.options[option], p.id + " " + a.ask);
    assert.ok(letters(readOld(p.old[who], 20).text).includes(letters(quote)), p.id + " " + who + ": " + quote);
  }
});

test("every sign of every poem has a sound and a meaning, and every poem four even lines", () => {
  for (const p of [...poems, ...more]) {
    assert.equal(p.lines.length, 4);
    assert.equal(new Set(p.lines.map(l => [...l].length)).size, 1, p.id);
    for (const s of allSigns(p)) assert.ok(signs[s]?.p && signs[s].s.length, s);
  }
});

test("added and left out words are told apart", () => {
  const r = readOld("I {1:lift} my {2,3:old head} in sorrow.", 4);
  assert.deepEqual(r.added, ["I", "my", "sorrow"]);
  assert.deepEqual(r.missing, [4]);
  assert.equal(r.bySign[3], "old head");
  assert.deepEqual(broughtAlong("Bright moonlight weeps before my bed", ["bright", "moon", "light", "bed", "before"]), ["weeps", "my"]);
});

test("a word given in one poem makes the sign known in the next", () => {
  const [night, deer] = poems, state = { poems: {} };
  assert.equal(known(deer, dictionary(state, poems)).known, 0);
  state.poems.night = { ...empty(night), at: 1 };
  state.poems.night.words[8] = "on";
  const met = dictionary(state, poems);
  assert.equal(met["上"][0].word, "on");
  assert.equal(known(deer, met).known, 1);
  state.poems.night.done = true;
  assert.equal(nextPoem(state, poems, more, met).id, "deer");
});

test("a version survives the way through a link, and a damaged or hostile link is refused", () => {
  const mine = empty(poems[0]);
  mine.words[0] = "bed – ‘couch’"; mine.words[1] = ""; mine.lines[0] = "Mond, 月, <b>moon</b>"; mine.asks = [null, 1];
  const code = pack("night", "Zoë", mine);
  assert.match(code, /^[\w-]+$/);
  assert.deepEqual(unpack(code, poems), { poem: poems[0], name: "Zoë", version: mine });
  assert.equal(unpack(code.slice(0, -20), poems), null);
  assert.equal(unpack("%%%", poems), null);
  assert.equal(checked({ words: [], lines: [], asks: [] }, poems[0]), null);
  assert.equal(checked({ ...mine, lines: [{}, "", "", ""] }, poems[0]), null);
});

test("the book is a sound EPUB archive", () => {
  const dir = mkdtempSync(join(tmpdir(), "notaword-"));
  try {
    const file = join(dir, "book.epub");
    writeFileSync(file, epub({ name: "A & B", title: "T", poems: [{ ...poems[0], mine: { lines: ["<i>one", "two", "three", "four"] } }], signs: [{ sign: "月", pinyin: "yuè", words: ["moon"] }] }, new Date(1e12)));
    const out = execFileSync("python3", ["-c", "import sys,zipfile,xml.dom.minidom as x\nz=zipfile.ZipFile(sys.argv[1]);assert z.testzip() is None\nassert z.infolist()[0].filename=='mimetype'\n[x.parseString(z.read(n)) for n in z.namelist() if n.endswith(('xml','opf'))or n.endswith('xhtml')]\nprint(z.read('poem1.xhtml').decode())", file], { encoding: "utf8" });
    assert.ok(out.includes("&lt;i&gt;one"));
  } finally { rmSync(dir, { recursive: true }); }
});
