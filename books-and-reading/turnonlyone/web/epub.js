/* Reads an EPUB file in the browser: a zip with web pages in it. Only its words are taken. */

const TOO_LARGE = 40_000_000;

/** The files in a zip: a map from name to a function that unpacks it into text. */
export function unzip(buffer) {
  const view = new DataView(buffer);
  let end = buffer.byteLength - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("is not an EPUB file");
  const files = new Map();
  let at = view.getUint32(end + 16, true);
  for (let n = view.getUint16(end + 10, true); n > 0; n--) {
    if (view.getUint32(at, true) !== 0x02014b50) throw new Error("is damaged");
    const method = view.getUint16(at + 10, true);
    const packed = view.getUint32(at + 20, true);
    const size = view.getUint32(at + 24, true);
    const nameLength = view.getUint16(at + 28, true);
    const local = view.getUint32(at + 42, true);
    const name = new TextDecoder().decode(new Uint8Array(buffer, at + 46, nameLength));
    files.set(name, async () => {
      if (size > TOO_LARGE) throw new Error("is too large");
      const start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
      const bytes = new Uint8Array(buffer, start, packed);
      if (method === 0) return new TextDecoder().decode(bytes);
      if (method !== 8) throw new Error("is packed in a way this page cannot open");
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
      return new Response(stream).text();
    });
    at += 46 + nameLength + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  return files;
}

function parse(text, type) {
  const doc = new DOMParser().parseFromString(text, type);
  if (!doc.querySelector("parsererror")) return doc;
  return new DOMParser().parseFromString(text, "text/html");
}

const named = (doc, name) => [...doc.getElementsByTagNameNS("*", name)];

function resolve(base, href) {
  const parts = base.split("/").slice(0, -1);
  for (const p of decodeURIComponent(href.split("#")[0]).split("/")) {
    if (p === "..") parts.pop();
    else if (p !== ".") parts.push(p);
  }
  return parts.join("/");
}

const BLOCKS = "p, h1, h2, h3, h4, h5, h6, li, blockquote, div";

function paragraphs(doc) {
  const out = [];
  for (const el of doc.querySelectorAll(BLOCKS)) {
    if (el.closest("nav") || el.querySelector(BLOCKS)) continue;
    const text = el.textContent.replace(/\s+/g, " ").trim();
    if (text) out.push((/^h\d$/i.test(el.localName) ? "# " : "") + text);
  }
  return out;
}

const NOT_THE_STORY = /copyright|©|isbn|all rights reserved|table of contents|project gutenberg/i;

/** The number of the first part that is told, not printed around it: no title page, no imprint. */
function firstChapter(parts) {
  const found = parts.findIndex((paras) => {
    const long = paras.filter((p) => p.length > 120).length;
    return long >= 3 && !NOT_THE_STORY.test(paras.slice(0, 12).join(" "));
  });
  return Math.max(found, 0);
}

/** One book of the reader's own: {id, title, author, paras}. Throws with a reason in plain words. */
export async function readEpub(file) {
  const files = unzip(await file.arrayBuffer());
  const open = async (name) => {
    if (!files.has(name)) throw new Error("is damaged: a part of it is missing");
    return files.get(name)();
  };
  const container = parse(await open("META-INF/container.xml"), "application/xml");
  const packagePath = named(container, "rootfile")[0]?.getAttribute("full-path");
  if (!packagePath) throw new Error("is damaged");
  const pack = parse(await open(packagePath), "application/xml");
  const items = new Map(named(pack, "item").map((i) => [i.getAttribute("id"), i]));
  const spine = named(pack, "itemref")
    .map((r) => items.get(r.getAttribute("idref")))
    .filter((i) => i && !/\bnav\b/.test(i.getAttribute("properties") ?? ""))
    .map((i) => resolve(packagePath, i.getAttribute("href")));
  if (files.has("META-INF/encryption.xml")) {
    const locked = parse(await open("META-INF/encryption.xml"), "application/xml");
    const names = named(locked, "CipherReference").map((c) => decodeURIComponent(c.getAttribute("URI")));
    if (spine.some((s) => names.includes(s))) throw new Error("is locked by the shop it came from");
  }
  const parts = [];
  for (const name of spine) parts.push(paragraphs(parse(await open(name), "application/xhtml+xml")));
  const first = firstChapter(parts);
  const paras = parts.slice(first).flat();
  // The heading over the first page could be the title, so the first page begins with the story.
  while (paras.length && paras[0].length < 60) paras.shift();
  if (paras.join(" ").length < 4000) throw new Error("has too few words to begin with");
  const title = named(pack, "title")[0]?.textContent.trim() || file.name.replace(/\.epub$/i, "");
  const author = named(pack, "creator").map((c) => c.textContent.trim()).join(" and ");
  return { id: "own:" + file.name, title, author, paras };
}
