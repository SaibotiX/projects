// Reads and writes EPUB, the file format of e-readers, without any library.

const encoder = new TextEncoder();
const TABLE = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
const crc = (bytes) => { let c = 0xffffffff; for (const b of bytes) c = TABLE[(c ^ b) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };

// A zip archive of [name, text] pairs, stored without compression.
export function zip(files) {
  const parts = [], entries = [];
  let offset = 0;
  const numbers = (list) => { // [value, bytes] pairs, little-endian
    const view = new DataView(new ArrayBuffer(list.reduce((sum, [, size]) => sum + size, 0)));
    let at = 0;
    for (const [value, size] of list) { size === 2 ? view.setUint16(at, value, true) : view.setUint32(at, value, true); at += size; }
    return new Uint8Array(view.buffer);
  };
  for (const [name, text] of files) {
    const path = encoder.encode(name), data = encoder.encode(text);
    const facts = [[20, 2], [0x800, 2], [0, 2], [0, 2], [0x5a21, 2], [crc(data), 4], [data.length, 4], [data.length, 4], [path.length, 2], [0, 2]];
    parts.push(numbers([[0x04034b50, 4], ...facts]), path, data);
    entries.push(numbers([[0x02014b50, 4], [20, 2], ...facts, [0, 2], [0, 2], [0, 2], [0, 4], [offset, 4]]), path);
    offset += 30 + path.length + data.length;
  }
  const size = entries.reduce((sum, part) => sum + part.length, 0);
  return new Blob([...parts, ...entries, numbers([[0x06054b50, 4], [0, 2], [0, 2], [files.length, 2], [files.length, 2], [size, 4], [offset, 4], [0, 2]])], { type: "application/epub+zip" });
}

async function unzip(buffer) {
  const view = new DataView(buffer), bytes = new Uint8Array(buffer), files = new Map(), decoder = new TextDecoder();
  let end = buffer.byteLength - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("This file is not a readable EPUB.");
  let at = view.getUint32(end + 16, true);
  for (let n = view.getUint16(end + 10, true); n > 0; n--) {
    const method = view.getUint16(at + 10, true), size = view.getUint32(at + 20, true), name = view.getUint16(at + 28, true);
    const local = view.getUint32(at + 42, true), path = decoder.decode(bytes.subarray(at + 46, at + 46 + name));
    const from = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
    files.set(path, async () => {
      const data = bytes.subarray(from, from + size);
      if (!method) return decoder.decode(data);
      return new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).text();
    });
    at += 46 + name + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  return files;
}

// { title, author, chapters } of an EPUB; pictures and layout stay behind.
export async function readEpub(buffer) {
  const files = await unzip(buffer), parse = (text, kind) => new DOMParser().parseFromString(text, kind);
  if (files.has("META-INF/encryption.xml") && /content|OEBPS|\.x?html/i.test(await files.get("META-INF/encryption.xml")())) throw new Error("This book is locked by its shop, so nothing can be read in it here.");
  const container = files.get("META-INF/container.xml");
  if (!container) throw new Error("This file is not a readable EPUB.");
  const root = parse(await container(), "application/xml").getElementsByTagName("rootfile")[0].getAttribute("full-path");
  const opf = parse(await files.get(root)(), "application/xml"), folder = root.includes("/") ? root.replace(/[^/]*$/, "") : "";
  const all = (name) => [...opf.getElementsByTagNameNS("*", name)];
  const items = new Map(all("item").map((item) => [item.getAttribute("id"), item.getAttribute("href")]));
  const chapters = [];
  for (const ref of all("itemref")) {
    const page = files.get(folder + decodeURIComponent(items.get(ref.getAttribute("idref")) || ""));
    if (!page) continue;
    const doc = parse(await page(), "text/html"), paragraphs = [];
    let title = "";
    for (const node of doc.body.querySelectorAll("h1,h2,h3,p,li,blockquote,div")) {
      if (node.querySelector("p,li,blockquote,div,h1,h2,h3")) continue;
      const text = node.textContent.replace(/\s+/g, " ").trim();
      if (!text) continue;
      if (/^H\d$/.test(node.tagName) && !title) title = text.slice(0, 110);
      else paragraphs.push({ text });
    }
    if (paragraphs.reduce((sum, p) => sum + p.text.length, 0) > 200) chapters.push({ title: title || "Part " + (chapters.length + 1), paragraphs });
  }
  return { title: all("title")[0]?.textContent.trim(), author: all("creator")[0]?.textContent.trim() || "", chapters };
}

const safe = (text) => text.replace(/[\u{0}-\u{8}\u{b}\u{c}\u{e}-\u{1f}]/gu, "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const page = (title, body) => '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en"><head><title>'
  + safe(title) + '</title><link rel="stylesheet" href="book.css"/></head><body>' + body + "</body></html>";

// The pieces of a paragraph: [text, italic, sum]. Sums and italics may overlap.
export function pieces({ text, italics = [], sums = [] }) {
  const cuts = new Set([0, text.length]);
  for (const [from, to] of italics) cuts.add(from).add(to);
  for (const sum of sums) cuts.add(sum.start).add(sum.end);
  const at = [...cuts].sort((a, b) => a - b), found = [];
  for (let i = 0; i + 1 < at.length; i++) {
    const inside = (from, to) => at[i] >= from && at[i] < to;
    const sum = sums.find((s) => inside(s.start, s.end));
    found.push([text.slice(at[i], at[i + 1]), italics.some(([f, t]) => inside(f, t)), sum, Boolean(sum && at[i + 1] === sum.end)]);
  }
  return found;
}

// An edition of a book with a note at every sum. note(sum) gives its text.
export function writeEpub(book, note, preface) {
  const files = [["mimetype", "application/epub+zip"],
    ["META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'],
    ["OEBPS/book.css", "body{margin:0 5%;line-height:1.45}h1{font-size:1.4em;margin:2em 0 1em}p{margin:0;text-indent:1.3em}h1+p{text-indent:0}.verse{text-indent:0;margin:.8em 1.5em;font-style:italic}a.n{text-decoration:none;font-size:.7em;vertical-align:super;line-height:0}aside{font-size:.85em;margin:.5em 0}aside p{text-indent:0}.front p{text-indent:0;margin:0 0 .8em}"]];
  const list = [["front", book.title]];
  files.push(["OEBPS/front.xhtml", page(book.title, '<div class="front"><h1>' + safe(book.title) + "</h1><p>" + safe(book.author) + "</p>" + preface.map((line) => "<p>" + safe(line) + "</p>").join("") + "</div>")]);
  book.chapters.forEach((chapter, c) => {
    const notes = [];
    const body = chapter.paragraphs.map((paragraph) => {
      const inner = pieces(paragraph).map(([text, italic, sum, last]) => {
        const words = safe(text).replace(/\n/g, "<br/>"), shown = italic ? "<i>" + words + "</i>" : words;
        if (!last) return shown;
        notes.push(note(sum));
        const n = notes.length;
        return shown + '<a class="n" id="r' + n + '" epub:type="noteref" role="doc-noteref" href="#n' + n + '">' + n + "</a>";
      }).join("");
      return "<p" + (paragraph.text.includes("\n") ? ' class="verse"' : "") + ">" + inner + "</p>";
    }).join("\n");
    const foot = notes.map((text, i) => '<aside epub:type="footnote" role="doc-footnote" id="n' + (i + 1) + '"><p><a href="#r' + (i + 1) + '">' + (i + 1) + "</a>. " + safe(text) + "</p></aside>").join("\n");
    list.push(["c" + c, chapter.title]);
    files.push(["OEBPS/c" + c + ".xhtml", page(chapter.title, "<h1>" + safe(chapter.title) + "</h1>\n" + body + (foot ? "\n<hr/>\n" + foot : ""))]);
  });
  files.push(["OEBPS/nav.xhtml", page("Contents", '<nav epub:type="toc"><h1>Contents</h1><ol>' + list.map(([id, title]) => '<li><a href="' + id + '.xhtml">' + safe(title) + "</a></li>").join("") + "</ol></nav>")]);
  files.push(["OEBPS/book.opf", '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:uuid:'
    + crypto.randomUUID() + "</dc:identifier><dc:title>" + safe(book.title) + " (in my money)</dc:title><dc:creator>" + safe(book.author || "unknown") + '</dc:creator><dc:language>en</dc:language><meta property="dcterms:modified">'
    + new Date().toISOString().replace(/\.\d+/, "") + '</meta></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="css" href="book.css" media-type="text/css"/>'
    + list.map(([id]) => '<item id="' + id + '" href="' + id + '.xhtml" media-type="application/xhtml+xml"/>').join("") + "</manifest><spine>"
    + list.map(([id]) => '<itemref idref="' + id + '"/>').join("") + "</spine></package>"]);
  return zip(files);
}
