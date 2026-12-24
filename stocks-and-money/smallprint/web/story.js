// What the pages reckon from a company's register: ages, lists of a year, and what changed in a wording.

export function words(text) {
  const out = [];
  for (const [found] of text.toLowerCase().replaceAll("’", "'").replaceAll("'s", "").matchAll(/[a-z]+(?:'[a-z]+)?|\d[\d,.]*/g)) {
    const word = /\d/.test(found[0]) ? "#" : found.replaceAll("'", "");
    if (word !== "#" || out.at(-1) !== "#") out.push(word);
  }
  return out.join(" ");
}

/** Adds to the packed register what every page needs. */
export function open(pack) {
  pack.lives = pack.lives.map(([born, last, kept, wordings], id) => ({ id, born, last, kept: !!kept, wordings }));
  pack.lifeOf = new Array(pack.texts.length);
  for (const life of pack.lives) for (const wording of life.wordings) pack.lifeOf[wording] = life;
  pack.saidIn = pack.texts.map(() => []);
  pack.order.forEach((order, at) => order.forEach((wording) => pack.saidIn[wording].push(at)));
  pack.end = pack.reports.length - 1;
  return pack;
}

export const year = (pack, at) => pack.reports[at].year;
export const age = (pack, life, at) => year(pack, at) - year(pack, life.born);
export const text = (pack, life) => pack.texts[life.wordings.at(-1)];
/** In years, counting both ends: said in the reports of 2001 and 2002 is two. */
export const span = (pack, life) => year(pack, life.last) - year(pack, life.born) + 1;

export const gone = (pack, at) => pack.lives.filter((life) => at === null ? life.last < pack.end : life.last === at - 1).sort((a, b) => span(pack, b) - span(pack, a) || a.id - b.id);
export const fresh = (pack, at) => at === null ? [] : pack.order[at].map((wording) => pack.lifeOf[wording]).filter((life) => life.born === at);
export const longest = (pack, at) => pack.lives.filter((life) => at === null || (life.born <= at && life.last >= at)).sort((a, b) => span(pack, b) - span(pack, a) || a.id - b.id);

/** Sentences that say something has not happened so far. */
const NOT_SO_FAR = /\b(never|not|no|nor)\b[^,;]{0,40}\b(experienced|suffered|encountered|incurred|had (a|an|any))\b|\bhas never\b|\bhave never\b|\bto date,? (we|the company|there|no)\b[^.]*\b(not|no)\b|every year since/i;
export const soFar = (pack, at) => pack.lives.filter((life) => (at === null || (life.born <= at && life.last >= at - 1)) && NOT_SO_FAR.test(text(pack, life)))
  .sort((a, b) => (a.last === pack.end) - (b.last === pack.end) || span(pack, b) - span(pack, a));

/** Pairs [old, new] first worded so in this report; new figures alone do not count. */
export function reworded(pack, at) {
  if (at === null) return [];
  const out = [];
  for (const wording of pack.order[at]) {
    const life = pack.lifeOf[wording], place = life.wordings.indexOf(wording);
    if (place > 0 && pack.saidIn[wording][0] === at) {
      const before = life.wordings[place - 1];
      if (words(pack.texts[before]) !== words(pack.texts[wording])) out.push({ life, before, after: wording });
    }
  }
  return out;
}

/** Word by word: [{kind: "same" | "gone" | "new", text}] */
export function changes(before, after) {
  const a = before.split(" "), b = after.split(" "), same = (x, y) => x.replace(/[.,;:]$/, "") === y.replace(/[.,;:]$/, "");
  const table = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) table[i][j] = same(a[i], b[j]) ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
  const out = [];
  const add = (kind, word) => out.at(-1)?.kind === kind ? out.at(-1).text += " " + word : out.push({ kind, text: word });
  let i = 0, j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && same(a[i], b[j])) { add("same", b[j]); i++; j++; }
    else if (i < a.length && (j === b.length || table[i + 1][j] >= table[i][j + 1])) add("gone", a[i++]);
    else add("new", b[j++]);
  }
  return out;
}

/** The report years as spans: [[1994, 2001], [2003, 2010]], broken where a report did not hold it. */
export function spans(pack, wordings) {
  const at = [...new Set(wordings.flatMap((wording) => pack.saidIn[wording]))].sort((x, y) => x - y), out = [];
  for (const place of at) if (out.length && out.at(-1)[1] === place - 1) out.at(-1)[1] = place; else out.push([place, place]);
  return out.map(([from, to]) => [year(pack, from), year(pack, to)]);
}
