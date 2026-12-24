// Words and places in a book. A place is a number of words counted from the first word of chapter one.
// A book is {chapters: [{part, label, title, paras: [text]}]}; italics stand between underscores.

/** The words of a text the way every edition has them: no case, accents, apostrophes or hyphens. */
export function words(text) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/[’'‘]/g, "").match(/[\p{L}\p{N}]+/gu) || [];
}

/** Every word of a book in one row, and where each chapter and paragraph begins in it. */
export function layOut(book) {
  const row = [], chapters = [], paras = [];
  book.chapters.forEach((chapter, c) => {
    chapters.push(row.length);
    chapter.paras.forEach((para, p) => {
      paras.push({ at: row.length, c, p });
      for (const word of words(para)) row.push(word);
    });
  });
  return { row, chapters, paras };
}

/** Finds the exact run of words `text` between two places; every start, in order. */
export function runs(row, text, from = 0, to = row.length) {
  const wanted = words(text), found = [];
  if (!wanted.length) return found;
  for (let i = row.indexOf(wanted[0], from); i >= 0 && i + wanted.length <= to; i = row.indexOf(wanted[0], i + 1)) {
    let k = 1;
    while (k < wanted.length && row[i + k] === wanted[k]) k++;
    if (k === wanted.length) found.push(i);
  }
  return found;
}

/**
 * Finds what somebody typed from the page in front of them, a slip or two forgiven.
 * Returns up to five {at, share}, best first; share is the part of the typed words that agree.
 */
export function findTyped(row, text) {
  const typed = words(text);
  if (typed.length < 3) return [];
  const exact = runs(row, text);
  if (exact.length) return exact.slice(0, 5).map((at) => ({ at, share: 1, many: exact.length }));
  // Each typed word votes for the place where the whole line would begin; a missing or extra word
  // moves that place by a little, so neighbours vote together.
  const where = new Map(typed.map((word) => [word, []]));
  row.forEach((word, i) => where.get(word)?.push(i));
  const votes = new Map();
  typed.forEach((word, k) => {
    const places = where.get(word);
    if (places.length > row.length / 200) return;
    for (const i of places) votes.set(i - k, (votes.get(i - k) || 0) + 1);
  });
  const near = [...votes.keys()].map((at) => {
    const seen = new Set(row.slice(Math.max(0, at - 2), at + typed.length + 2));
    return { at: Math.max(0, at), share: typed.filter((word) => seen.has(word)).length / typed.length };
  }).filter((hit) => hit.share >= 0.7).sort((a, b) => b.share - a.share || a.at - b.at);
  const kept = [];
  for (const hit of near) {
    if (kept.length < 5 && !kept.some((other) => Math.abs(other.at - hit.at) < 40)) kept.push(hit);
  }
  return kept.map((hit) => ({ ...hit, many: kept.length }));
}

/** The paragraphs around a place, for showing the page there. */
export function passage(book, laid, at, length = 130) {
  let i = laid.paras.findLastIndex((para) => para.at <= at);
  const out = [];
  for (let count = 0; i >= 0 && i < laid.paras.length && count < length; i++) {
    const { c, p } = laid.paras[i];
    if (out.length && c !== out[0].c) break;
    const text = book.chapters[c].paras[p];
    out.push({ c, text });
    count += words(text).length;
  }
  return out;
}
