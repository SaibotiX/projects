// Everything that is not the screen: reading the marked-up translations, counting known signs,
// packing a version into a link, and writing the book as EPUB.

// English needs these to stand up at all, so they do not count as something a translator added.
// Pronouns are missing on purpose: the Chinese has none, and an "I" is a decision.
const PLAIN = new Set(("a an the of in on at to from by with for into upon unto and or but nor so as that this these those there then than " +
  "is are am be been was were do does did has have had will would shall should can could may might must it its not no o oh ah ye hast " +
  "if while when where wherein which who whom what whose how yet still up down out off over all").split(" "));

const words = text => text.replace(/’/g, "'").match(/[\p{L}]+(?:'[\p{L}]+)*/gu) || [];
const bare = word => word.toLowerCase().replace(/'s$/, "");

/** Splits a marked translation into pieces {text, signs} and says what was added and what is missing. */
export function readOld(marked, count) {
  const pieces = [], added = [], bySign = {};
  for (const part of marked.split(/(\{[\d,]+:[^}]*\})/)) {
    if (!part) continue;
    const m = part.match(/^\{([\d,]+):([^}]*)\}$/);
    if (m) {
      const signs = m[1].split(",").map(Number);
      pieces.push({ text: m[2], signs });
      for (const n of signs) if (!bySign[n]) bySign[n] = m[2]; else if (bySign[n] !== m[2]) bySign[n] += " … " + m[2];
    } else {
      for (const text of part.split(/([\p{L}]+(?:'[\p{L}]+)*)/u)) {
        if (!text) continue;
        const own = /\p{L}/u.test(text) && bare(text) !== "s" && !PLAIN.has(bare(text));
        if (own) added.push(bare(text) === "i" ? "I" : bare(text));
        pieces.push(own ? { text, added: true } : { text });
      }
    }
  }
  const missing = [];
  for (let n = 1; n <= count; n++) if (!bySign[n]) missing.push(n);
  return { pieces, added: [...new Set(added)], bySign, missing, text: pieces.map(p => p.text).join("") };
}

/** Words of the reader's line that none of the line's signs offers, as far as a program can tell. */
export function broughtAlong(line, offered) {
  const stem = w => bare(w).replace(/(ing|ed|es|s|ly|y|e)$/, "").slice(0, 5);
  const given = offered.flatMap(words).map(w => w.toLowerCase()), known = new Set(given.map(stem));
  // "moonlight" is moon and light.
  const joined = w => given.some(g => w.startsWith(g) && w.length > g.length && known.has(stem(w.slice(g.length))));
  return [...new Set(words(line).filter(w => !PLAIN.has(bare(w)) && !known.has(stem(w)) && !joined(bare(w))))];
}

export const allSigns = poem => [...poem.lines.join("")];

/** Every sign the reader has given a word, with each place where they did: {sign: [{poem, word}]}. */
export function dictionary(state, poems) {
  const met = {};
  for (const poem of poems) {
    const mine = state.poems[poem.id];
    if (!mine) continue;
    const seen = new Set();
    allSigns(poem).forEach((sign, i) => {
      const word = mine.words[i];
      if (word == null || seen.has(sign + word)) return;
      seen.add(sign + word);
      (met[sign] ||= []).push({ poem: poem.id, word, at: mine.at || 0 });
    });
  }
  for (const list of Object.values(met)) list.sort((a, b) => a.at - b.at);
  return met;
}

export function known(poem, met) {
  const different = [...new Set(allSigns(poem))];
  return { known: different.filter(s => met[s]).length, of: different.length };
}
export const share = (poem, met) => { const k = known(poem, met); return k.known / k.of; };

/** The next unfinished poem: the worked ones in their order, then the one with most known signs. */
export function nextPoem(state, worked, more, met) {
  const open = list => list.filter(p => !state.poems[p.id]?.done);
  return open(worked)[0] || open(more).sort((a, b) => share(b, met) - share(a, met))[0] || null;
}

export const empty = poem => ({ words: Array(allSigns(poem).length).fill(null), asks: [], lines: ["", "", "", ""] });

/** Returns a clean version for this poem, or null when the data does not fit it. Nothing else is let in. */
export function checked(data, poem) {
  const text = (v, max) => typeof v === "string" && v.length <= max;
  if (!data || !Array.isArray(data.words) || !Array.isArray(data.lines) || !Array.isArray(data.asks)) return null;
  if (data.words.length !== allSigns(poem).length || data.lines.length !== 4) return null;
  if (!data.words.every(w => w === null || text(w, 60)) || !data.lines.every(l => text(l, 300))) return null;
  if (data.asks.length > 9 || !data.asks.every(a => a == null || (Number.isInteger(a) && a >= 0 && a < 9))) return null;
  return { words: [...data.words], lines: [...data.lines], asks: data.asks.map(a => a ?? null) };
}

export function pack(id, name, mine) {
  const json = JSON.stringify({ i: id, n: name, w: mine.words, a: mine.asks, l: mine.lines });
  return btoa(String.fromCharCode(...new TextEncoder().encode(json))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function unpack(code, poems) {
  try {
    if (code.length > 12000) return null;
    const bytes = Uint8Array.from(atob(code.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
    const d = JSON.parse(new TextDecoder().decode(bytes));
    const poem = poems.find(p => p.id === d.i);
    const version = poem && checked({ words: d.w, asks: d.a, lines: d.l }, poem);
    return version ? { poem, name: typeof d.n === "string" ? d.n.slice(0, 40) : "", version } : null;
  } catch { return null; }
}

const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])).replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, "");

/** The reader's book as EPUB 3: a zip archive without compression, which e-readers accept. */
export function epub({ name, title, poems, signs }, when) {
  const page = (heading, body) => '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en" lang="en"><head><title>' + esc(heading) + '</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>' + body + "</body></html>";
  const chapters = [
    { file: "title.xhtml", heading: title, body: "<h1>" + esc(title) + "</h1><p>Poems of the Tang dynasty, translated" + (name ? " by " + esc(name) : "") + "</p>" },
    ...poems.map((p, i) => ({ file: "poem" + (i + 1) + ".xhtml", heading: p.means,
      body: "<h2>" + esc(p.means) + '</h2><p class="poet">' + esc(p.poet) + '</p><p class="mine">' + p.mine.lines.map(esc).join("<br/>") + '</p><p class="zh" xml:lang="zh-Hant" lang="zh-Hant">' + esc(p.title) + "<br/>" + p.lines.map(esc).join("<br/>") + "</p>" })),
    { file: "signs.xhtml", heading: "My dictionary", body: "<h2>My dictionary</h2>" + signs.map(s => '<p><span xml:lang="zh-Hant" lang="zh-Hant">' + esc(s.sign) + "</span> " + esc(s.pinyin) + ": " + esc(s.words.join(", ")) + "</p>").join("") }
  ];
  const files = [
    ["mimetype", "application/epub+zip"],
    ["META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'],
    ["style.css", "body{line-height:1.5}.mine{font-size:1.15em;margin:1.5em 0}.zh{margin-top:2em;letter-spacing:.2em}.poet{font-style:italic}"],
    ["nav.xhtml", '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en"><head><title>Contents</title></head><body><nav epub:type="toc"><h1>Contents</h1><ol>' + chapters.map(c => '<li><a href="' + c.file + '">' + esc(c.heading) + "</a></li>").join("") + "</ol></nav></body></html>"],
    ...chapters.map(c => [c.file, page(c.heading, c.body)]),
    ["book.opf", '<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:notaword:' + when.getTime() + "</dc:identifier><dc:title>" + esc(title) + "</dc:title><dc:language>en</dc:language>" + (name ? "<dc:creator>" + esc(name) + "</dc:creator>" : "") + '<meta property="dcterms:modified">' + when.toISOString().slice(0, 19) + 'Z</meta></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="css" href="style.css" media-type="text/css"/>' + chapters.map((c, i) => '<item id="c' + i + '" href="' + c.file + '" media-type="application/xhtml+xml"/>').join("") + "</manifest><spine>" + chapters.map((c, i) => '<itemref idref="c' + i + '"/>').join("") + "</spine></package>"]
  ];
  return zip(files);
}

function crc32(bytes) {
  let c = ~0;
  for (const b of bytes) { c ^= b; for (let k = 0; k < 8; k++) c = c >>> 1 ^ (c & 1 ? 0xedb88320 : 0); }
  return ~c >>> 0;
}

function zip(files) {
  const encode = text => new TextEncoder().encode(text);
  const parts = [], central = [];
  let offset = 0, size = 0;
  for (const [name, text] of files) {
    const n = encode(name), data = encode(text), crc = crc32(data);
    // The 26 bytes that the local header and the central directory have in common.
    const common = (buffer, at) => {
      const v = new DataView(buffer, at);
      v.setUint16(0, 20, true); v.setUint16(2, 0x800, true); v.setUint16(8, 33, true); v.setUint32(10, crc, true);
      v.setUint32(14, data.length, true); v.setUint32(18, data.length, true); v.setUint16(22, n.length, true);
    };
    const local = new Uint8Array(30), entry = new Uint8Array(46);
    new DataView(local.buffer).setUint32(0, 0x04034b50, true); common(local.buffer, 4);
    const e = new DataView(entry.buffer);
    e.setUint32(0, 0x02014b50, true); e.setUint16(4, 20, true); common(entry.buffer, 6); e.setUint32(42, offset, true);
    parts.push(local, n, data); central.push(entry, n);
    offset += 30 + n.length + data.length; size += 46 + n.length;
  }
  const end = new Uint8Array(22), e = new DataView(end.buffer);
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true);
  e.setUint32(12, size, true); e.setUint32(16, offset, true);
  const all = [...parts, ...central, end], out = new Uint8Array(all.reduce((sum, p) => sum + p.length, 0));
  let at = 0;
  for (const p of all) { out.set(p, at); at += p.length; }
  return out;
}
