// Reads and writes EPUB, the file format of e-readers, without any library, and puts signposts into it.
// The zip and reading parts began in the product "tenthousand" beside this one.
import { words } from "./text.js";

const encoder = new TextEncoder(), decoder = new TextDecoder();
const TABLE = Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });
const crc = (bytes) => { let c = 0xffffffff; for (const b of bytes) c = TABLE[(c ^ b) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
const through = async (bytes, stream) => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer());

/** A file for an archive; the first one of an EPUB must not be packed. */
async function pack(path, text, plain = false) {
  const whole = encoder.encode(text), data = plain ? whole : await through(whole, new CompressionStream("deflate-raw"));
  return { path, method: plain ? 0 : 8, crc: crc(whole), size: whole.length, data };
}

function zip(files) {
  const parts = [], entries = [];
  let offset = 0;
  const numbers = (list) => { // [value, bytes] pairs, little-endian
    const view = new DataView(new ArrayBuffer(list.reduce((sum, [, size]) => sum + size, 0)));
    let at = 0;
    for (const [value, size] of list) { size === 2 ? view.setUint16(at, value, true) : view.setUint32(at, value, true); at += size; }
    return new Uint8Array(view.buffer);
  };
  for (const file of files) {
    const path = encoder.encode(file.path);
    const facts = [[20, 2], [0x800, 2], [file.method, 2], [0, 2], [0x5a21, 2], [file.crc, 4], [file.data.length, 4], [file.size, 4], [path.length, 2], [0, 2]];
    parts.push(numbers([[0x04034b50, 4], ...facts]), path, file.data);
    entries.push(numbers([[0x02014b50, 4], [20, 2], ...facts, [0, 2], [0, 2], [0, 2], [0, 4], [offset, 4]]), path);
    offset += 30 + path.length + file.data.length;
  }
  const size = entries.reduce((sum, part) => sum + part.length, 0);
  return new Blob([...parts, ...entries, numbers([[0x06054b50, 4], [0, 2], [0, 2], [files.length, 2], [files.length, 2], [size, 4], [offset, 4], [0, 2]])], { type: "application/epub+zip" });
}

const BAD = "This file is not a readable EPUB. Files from a shop are often locked; a file without a lock works.";

/** The files of an archive, still packed: Map of path to {path, method, crc, size, data}. */
function unzip(buffer) {
  const view = new DataView(buffer), bytes = new Uint8Array(buffer), files = new Map();
  let end = buffer.byteLength - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error(BAD);
  let at = view.getUint32(end + 16, true);
  for (let n = view.getUint16(end + 10, true); n > 0; n--) {
    const name = view.getUint16(at + 28, true), local = view.getUint32(at + 42, true);
    const path = decoder.decode(bytes.subarray(at + 46, at + 46 + name));
    const from = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
    files.set(path, { path, method: view.getUint16(at + 10, true), crc: view.getUint32(at + 16, true), size: view.getUint32(at + 24, true), data: bytes.subarray(from, from + view.getUint32(at + 20, true)) });
    at += 46 + name + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  return files;
}
const textOf = async (file) => decoder.decode(file.method ? await through(file.data, new DecompressionStream("deflate-raw")) : file.data);

const BLOCKS = "h1,h2,h3,h4,h5,h6,p,li,blockquote,div,dd,dt,td,pre";
/** The pieces of a page that hold text of their own, in order. */
function blocks(doc) {
  return [...doc.querySelectorAll(BLOCKS)].filter((node) => !node.querySelector(BLOCKS) && node.textContent.trim());
}

/** An EPUB the reader brings: {title, author, book, files, spots}; spots[i] says where paragraph i stands. */
export async function readEpub(buffer) {
  const files = unzip(buffer), parse = (text, kind) => new DOMParser().parseFromString(text, kind);
  const locks = files.get("META-INF/encryption.xml");
  if (locks && /\.x?html/i.test(await textOf(locks))) throw new Error("This book is locked by its shop, so nothing can be read in it here.");
  const container = files.get("META-INF/container.xml");
  if (!container) throw new Error(BAD);
  const root = parse(await textOf(container), "application/xml").getElementsByTagName("rootfile")[0]?.getAttribute("full-path");
  if (!files.has(root)) throw new Error(BAD);
  const opf = parse(await textOf(files.get(root)), "application/xml"), folder = root.includes("/") ? root.replace(/[^/]*$/, "") : "";
  const all = (name) => [...opf.getElementsByTagNameNS("*", name)];
  const items = new Map(all("item").map((item) => [item.getAttribute("id"), item]));
  const chapters = [], spots = [];
  for (const ref of all("itemref")) {
    const item = items.get(ref.getAttribute("idref"));
    if (!item || /nav/.test(item.getAttribute("properties") || "")) continue;
    const path = folder + decodeURIComponent(item.getAttribute("href"));
    if (!files.has(path)) continue;
    const doc = parse(await textOf(files.get(path)), "text/html"), found = blocks(doc.body);
    const size = found.reduce((sum, node) => sum + words(node.textContent).length, 0);
    if (size < 200) continue; // title pages, dedications, lists of other books
    const head = found.find((node) => /^H\d$/.test(node.tagName));
    const chapter = { part: null, label: head ? head.textContent.replace(/\s+/g, " ").trim().slice(0, 80) : `Section ${chapters.length + 1}`, title: "", paras: [] };
    found.forEach((node, index) => {
      if (/^H\d$/.test(node.tagName)) return;
      chapter.paras.push(node.textContent.replace(/\s+/g, " ").trim());
      spots.push({ path, index });
    });
    chapters.push(chapter);
  }
  if (!chapters.length) throw new Error("There is no text in this book, only pictures.");
  return { title: all("title")[0]?.textContent.trim() || "Untitled", author: all("creator")[0]?.textContent.trim() || "", book: { chapters }, files, spots };
}

/** The same EPUB with signposts: signs are {spot, title, lines, toSpot, toText}. Everything else stays as it was. */
export async function signEpub(own, signs) {
  const files = new Map(own.files), ids = new Map();
  const wanted = Map.groupBy(signs.flatMap((sign, n) => [{ ...sign, n, kind: "sign" }, ...(sign.toSpot ? [{ spot: sign.toSpot, n, kind: "back" }] : [])]), (sign) => sign.spot.path);
  for (const [path] of wanted) for (const [n, sign] of signs.entries()) if (sign.toSpot?.path === path) ids.set(n, path);
  const relative = (from, to) => "../".repeat(from.split("/").length - 1) + to.split("/").map(encodeURIComponent).join("/");
  for (const [path, here] of wanted) {
    const doc = new DOMParser().parseFromString(await textOf(files.get(path)), "application/xhtml+xml");
    if (doc.querySelector("parsererror")) continue; // a page with mistakes keeps its text and gets no signpost
    const found = blocks(doc.documentElement.querySelector("body") || doc.documentElement);
    const make = (name, text) => { const node = doc.createElementNS("http://www.w3.org/1999/xhtml", name); if (text) node.textContent = text; return node; };
    for (const sign of here) {
      const node = found[sign.spot.index];
      if (!node) continue;
      const box = make("div");
      if (sign.kind === "back") {
        box.setAttribute("id", `firm-ground-${sign.n}`);
      } else {
        box.setAttribute("style", BOX);
        const head = make("p"); head.append(make("strong", sign.title)); box.append(head);
        for (const line of sign.lines) box.append(make("p", line));
        if (ids.has(sign.n)) {
          const way = make("p"), link = make("a", sign.toText);
          link.setAttribute("href", (sign.toSpot.path === path ? "" : relative(path, sign.toSpot.path)) + `#firm-ground-${sign.n}`);
          way.append(link); box.append(way);
        }
      }
      // Inside a list or table only its own kind of element may stand; there the signpost goes into the piece.
      if (/^(li|td|dd|dt)$/i.test(node.localName)) node.prepend(box); else node.before(box);
    }
    files.set(path, await pack(path, new XMLSerializer().serializeToString(doc)));
  }
  const list = [...files.values()], first = list.findIndex((file) => file.path === "mimetype");
  if (first > 0) list.unshift(...list.splice(first, 1));
  return zip(list);
}
const BOX = "border:2px solid;padding:0.3em 0.8em;margin:1.2em 0;font-size:0.9em;page-break-inside:avoid";

const safe = (text) => text.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f]/g, "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
/** A paragraph as it is kept, with _italics_ and line breaks, as XHTML. */
export const markup = (text) => safe(text).replace(/_([^_]+)_/g, "<i>$1</i>").replace(/_/g, "").replace(/\n/g, "<br/>");
const page = (title, body) => `<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" lang="en" xml:lang="en"><head><title>${safe(title)}</title><link rel="stylesheet" href="book.css"/></head><body>${body}</body></html>`;
const STYLE = "body{margin:0 5%;line-height:1.45}h1{font-size:1.3em;margin:2em 0 1em}p{margin:0;text-indent:1.3em}h1+p{text-indent:0}.verse{text-indent:0;margin:.8em 1.5em}.sign{border:2px solid;padding:.4em .9em;margin:1.4em 0;font-size:.9em;page-break-inside:avoid}.sign p,.front p{text-indent:0;margin:0 0 .5em}.again{text-indent:0;margin:1em 0;font-size:.85em;font-style:italic}";

/**
 * One of the books here as an e-book with signposts.
 * signs: {at, title, lines, to, toText, again} with places in words; preface: lines for the first page.
 */
export async function writeEpub(map, book, laid, signs, preface) {
  const targets = new Map(), at = (place) => laid.paras.findLastIndex((para) => para.at <= place);
  const before = new Map();
  for (const [n, sign] of signs.entries()) {
    const start = at(sign.at);
    before.set(start, [...(before.get(start) || []), sign]);
    if (sign.to != null && sign.to < laid.row.length) targets.set(at(sign.to), [...(targets.get(at(sign.to)) || []), n]);
  }
  const name = (chapter) => [chapter.label, chapter.title].filter(Boolean).join(": ");
  const files = [], list = [];
  let i = 0;
  book.chapters.forEach((chapter, c) => {
    const body = chapter.paras.map((para) => {
      const k = i++, posts = (before.get(k) || []).map((sign) => {
        const way = sign.to != null && sign.to < laid.row.length ? `<p><a href="c${laid.paras[at(sign.to)].c}.xhtml#p${at(sign.to)}">${safe(sign.toText)}</a></p>` : "";
        return `<div class="sign"><p><strong>${safe(sign.title)}</strong></p>${sign.lines.map((line) => `<p>${safe(line)}</p>`).join("")}${way}</div>\n`;
      }).join("");
      const again = (targets.get(k) || []).map((n) => `<p class="again">${safe(signs[n].again)}</p>\n`).join("");
      return `${again}${posts}<p${targets.has(k) ? ` id="p${k}"` : ""}${para.includes("\n") ? ' class="verse"' : ""}>${markup(para)}</p>`;
    }).join("\n");
    const part = chapter.part && chapter.part !== book.chapters[c - 1]?.part ? `<h1>${safe(chapter.part)}</h1>\n` : "";
    list.push([`c${c}`, (chapter.part ? chapter.part.split(":")[0] + ", " : "") + name(chapter)]);
    files.push([`OEBPS/c${c}.xhtml`, page(name(chapter), `${part}<h1>${safe(name(chapter))}</h1>\n${body}`)]);
  });
  const id = `firm-ground-${map.slug}`, all = [["front", map.title], ...list];
  files.unshift(["OEBPS/front.xhtml", page(map.title, `<div class="front"><h1>${safe(map.title)}</h1><p>${safe(map.author)}</p>${preface.map((line) => `<p>${safe(line)}</p>`).join("")}</div>`)]);
  files.push(["OEBPS/nav.xhtml", page("Contents", `<nav xmlns:epub="http://www.idpf.org/2007/ops" epub:type="toc"><h1>Contents</h1><ol>${all.map(([key, title]) => `<li><a href="${key}.xhtml">${safe(title)}</a></li>`).join("")}</ol></nav>`)]);
  files.push(["OEBPS/toc.ncx", `<?xml version="1.0" encoding="utf-8"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="${id}"/></head><docTitle><text>${safe(map.title)}</text></docTitle><navMap>${all.map(([key, title], n) => `<navPoint id="n${n}" playOrder="${n + 1}"><navLabel><text>${safe(title)}</text></navLabel><content src="${key}.xhtml"/></navPoint>`).join("")}</navMap></ncx>`]);
  files.push(["OEBPS/book.css", STYLE]);
  files.push(["OEBPS/book.opf", `<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">${id}</dc:identifier><dc:title>${safe(map.title)}</dc:title><dc:creator>${safe(map.author)}</dc:creator><dc:language>en</dc:language><meta property="dcterms:modified">2026-12-23T00:00:00Z</meta></metadata><manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/><item id="css" href="book.css" media-type="text/css"/>${all.map(([key]) => `<item id="${key}" href="${key}.xhtml" media-type="application/xhtml+xml"/>`).join("")}</manifest><spine toc="ncx">${all.map(([key]) => `<itemref idref="${key}"/>`).join("")}</spine></package>`]);
  return zip([await pack("mimetype", "application/epub+zip", true),
    await pack("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'),
    ...await Promise.all(files.map(([path, text]) => pack(path, text)))]);
}
