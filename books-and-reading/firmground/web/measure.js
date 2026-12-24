// What can be measured in a text without understanding it, and the height of the ground made from it.
// The same code measures the thirty books here and a book the reader brings.
import { words } from "./text.js";

export const STEP = 500; // words in one slice
const SMOOTH = 2.4; // slices; about four pages to either side
export const SHORTEST = 1500; // words; less than about five pages is no stretch

const PEOPLE = new Set("i me my mine myself you your yours he him his himself she her hers herself they them their we us our thou thee thy".split(" "));
const EXPLAINS = new Set("is are am has have does do may must can cannot will shall seems means consists becomes".split(" "));
const TELLS = new Set("was were had did could would said went came saw looked took stood gave felt sat turned began ran asked answered cried replied thought knew heard made".split(" "));
const SHORT = /\b(Mr|Mrs|Ms|Dr|St|Messrs|Esq|Capt|Col|Gen|Lieut|Rev|Hon|Prof|No|vol|chap|Mme|Mlle|M|i\.e|e\.g|&c|[A-Z])\.(?=\s)/g;

/** How this book marks speech: the style that opens the most paragraphs. */
export function speechStyle(paras) {
  const count = { "“": 0, '"': 0, "‘": 0, "'": 0, "«": 0, "—": 0 };
  for (const para of paras) {
    const first = para.replace(/^[_\s]+/, "")[0];
    if (first === "–" || first === "-") count["—"]++;
    else if (first in count) count[first]++;
  }
  return Object.entries(count).sort((a, b) => b[1] - a[1])[0][0];
}

/** Cuts a paragraph into [text, spoken] pieces. */
export function speech(para, style) {
  if (style === "—") return [[para, /^[_\s]*[—–-]/.test(para)]];
  const open = { "“": /“/, '"': /"/, "‘": /(?<![\p{L}\p{N}])‘(?=\S)/u, "'": /(?<![\p{L}\p{N}])'(?=\S)/u, "«": /«/ }[style];
  const close = { "“": /”/, '"': /"/, "‘": /’(?![\p{L}\p{N}])/u, "'": /'(?![\p{L}\p{N}])/u, "«": /»/ }[style];
  const pieces = [];
  let rest = para, spoken = false;
  while (rest) {
    const at = rest.slice(spoken ? 1 : 0).search(spoken ? close : open);
    // A paragraph that opens a speech and never closes it goes on in the next one: all of it is spoken.
    if (at < 0) { pieces.push([rest, spoken]); break; }
    const cut = spoken ? at + 2 : at;
    if (cut) pieces.push([rest.slice(0, cut), spoken]);
    rest = rest.slice(cut);
    spoken = !spoken;
  }
  return pieces;
}

function smooth(values, weights, width) {
  const reach = Math.ceil(width * 3);
  return values.map((_, i) => {
    let sum = 0, weight = 0;
    for (let j = Math.max(0, i - reach); j <= Math.min(values.length - 1, i + reach); j++) {
      const w = Math.exp(-((j - i) ** 2) / (2 * width * width)) * weights[j];
      sum += w * values[j];
      weight += w;
    }
    return weight ? sum / weight : 0;
  });
}

/** Distance from the middle of the book in units of its usual spread; extreme slices are held in. */
function spread(values) {
  const sorted = [...values].sort((a, b) => a - b), at = (q) => sorted[Math.floor(q * (sorted.length - 1))];
  const middle = at(0.5), width = Math.max((at(0.84) - at(0.16)) / 2, 1e-6);
  return values.map((value) => Math.max(-2.5, Math.min(2.5, (value - middle) / width)));
}

/**
 * Measures a book slice by slice:
 *   speech    share of words that somebody says aloud
 *   sentence  words in a sentence
 *   people    he, she, I, you ... in a hundred words
 *   explains  share of "is, are, must" against "was, had, went" outside speech: explaining, not telling
 *   names     names never seen before, in a thousand words
 *   strange   words never used before, against what is usual at that point of a book
 *   height    all of it in one number, 0 to 1: high where the text carries by itself
 */
export function measure(book) {
  const paras = book.chapters.flatMap((chapter) => chapter.paras);
  const style = speechStyle(paras);
  const lower = new Set();
  for (const para of paras) for (const word of para.match(/(?<![\p{L}’'])\p{Ll}[\p{L}]+/gu) || []) lower.add(word);
  const slices = [], seen = new Set(), named = new Set();
  let total = 0;
  const slice = () => (slices[Math.floor(total / STEP)] ??= { n: 0, said: 0, ends: 0, people: 0, is: 0, was: 0, names: 0, fresh: 0, at: 0 });
  for (const para of paras) {
    for (const [text, spoken] of speech(para, style)) {
      for (const sentence of text.replace(SHORT, "$1").split(/(?<=[.!?…]["”’)_]*)\s+/)) {
        const list = words(sentence);
        if (!list.length) continue;
        slice().ends += 1;
        for (const name of sentence.match(/(?<=[\p{Ll},;] )\p{Lu}\p{Ll}[\p{L}]+/gu) || []) {
          if (!named.has(name) && !lower.has(name.toLowerCase())) { named.add(name); slice().names++; }
        }
        for (const word of list) {
          const s = slice();
          s.n++;
          s.at = total++;
          if (spoken) s.said++;
          else if (EXPLAINS.has(word)) s.is++;
          else if (TELLS.has(word) || (word.length > 4 && word.endsWith("ed"))) s.was++;
          if (PEOPLE.has(word)) s.people++;
          if (!seen.has(word)) { seen.add(word); s.fresh++; }
        }
      }
    }
  }
  // New words get rarer as a book goes on, along a power of its length; what counts is the excess over that.
  const logs = slices.map((s, i) => [Math.log(i + 1), Math.log((s.fresh + 1) / Math.max(s.n, 1))]);
  const mx = logs.reduce((a, l) => a + l[0], 0) / logs.length, my = logs.reduce((a, l) => a + l[1], 0) / logs.length;
  const slope = logs.reduce((a, l) => a + (l[0] - mx) * (l[1] - my), 0) / Math.max(logs.reduce((a, l) => a + (l[0] - mx) ** 2, 0), 1e-9);
  const weights = slices.map((s) => s.n), even = (values, by = weights) => smooth(values, by, SMOOTH);
  const lines = {
    speech: even(slices.map((s) => s.said / s.n)),
    sentence: even(slices.map((s) => s.n / Math.max(s.ends, 1)), slices.map((s) => Math.max(s.ends, 1))),
    people: even(slices.map((s) => (100 * s.people) / s.n)),
    explains: even(slices.map((s) => (s.is + 1) / (s.is + s.was + 2)), slices.map((s) => s.is + s.was + 0.5)),
    names: even(slices.map((s) => (1000 * s.names) / s.n)),
    strange: even(logs.map(([x, y]) => Math.exp(y - my - slope * (x - mx)))),
  };
  const z = Object.fromEntries(Object.entries(lines).map(([key, values]) => [key, spread(values)]));
  const sum = slices.map((_, i) => 0.3 * z.speech[i] + 0.3 * z.people[i] - 0.2 * z.explains[i] - 0.2 * z.sentence[i] - 0.15 * z.strange[i] - 0.05 * z.names[i]);
  // For the eye: a hill on the map is about a hundredth of the book wide, however long the book is.
  const drawn = smooth(sum, weights, Math.max(1, sum.length * 0.008));
  const low = Math.min(...drawn), high = Math.max(...drawn);
  const height = drawn.map((value) => (value - low) / Math.max(high - low, 1e-9));
  const share = (key) => slices.reduce((a, s) => a + s[key], 0) / total;
  return {
    total, step: STEP, style, ...lines, height, level: sum,
    whole: { speech: share("said"), sentence: 1 / share("ends"), people: 100 * share("people"), names: named.size, different: seen.size },
  };
}

/** Stretches where the measured ground lies clearly below the rest of the same book: [{from, to, why}]. */
export function measuredSoft(m) {
  const mean = m.level.reduce((a, b) => a + b, 0) / m.level.length;
  const sd = Math.sqrt(m.level.reduce((a, b) => a + (b - mean) ** 2, 0) / m.level.length);
  const inside = m.level.map((value) => value < mean - 0.9 * sd), found = [];
  for (let i = 0; i < inside.length; i++) {
    if (!inside[i]) continue;
    let end = i;
    // A dry spot of a slice or two does not end a marsh.
    while (inside[end + 1] || inside[end + 2] || inside[end + 3]) end++;
    while (!inside[end]) end--;
    if ((end - i + 1) * m.step >= SHORTEST) found.push({ from: i * m.step, to: Math.min((end + 1) * m.step, m.total), why: reasons(m, i, end) });
    i = end;
  }
  return found;
}

/** What sets a stretch apart from the rest of its book, strongest first, at most three. */
export function reasons(m, from, to) {
  const mean = (values, a, b) => values.slice(a, b + 1).reduce((x, y) => x + y, 0) / (b - a + 1);
  const away = { speech: -1, people: -1, explains: 1, sentence: 1, strange: 1, names: 1 };
  return Object.entries(away)
    .map(([key, sign]) => {
      const all = mean(m[key], 0, m[key].length - 1), here = mean(m[key], from, to);
      const sd = Math.sqrt(mean(m[key].map((v) => (v - all) ** 2), 0, m[key].length - 1)) || 1;
      return { key, here, all, by: (sign * (here - all)) / sd };
    })
    .filter((reason) => reason.by > 0.5).sort((a, b) => b.by - a.by).slice(0, 3);
}
