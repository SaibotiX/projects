// One language, ready to be heard: its words as a tree of sounds, and which word follows which.
import { tongues } from './tongues.js';
import { isCut, join, unpack } from './words.js';
import { isVowel, SOUNDS } from './sounds.js';

const LINKS = ['z', 't', 'n'];

/** `bytes` is the unpacked content of web/data/<code>.bin.gz. */
export function openTongue(code, bytes) {
  const tongue = tongues[code];
  const { words: wordText, sentences: sentenceText, arrays } = unpack(bytes);
  const [first, pairStart, pairNext, pairTimes, tripleStart, tripleNext, tripleTimes] = arrays;
  const words = [{ shape: '', sounds: '', gloss: '' }, ...wordText.split('\n').map((line) => {
    const [shape, sounds, gloss] = line.split('\t');
    return { shape, sounds, gloss };
  })];
  const number = new Map(words.map((w, i) => [w.shape.toLowerCase(), i]));
  const total = first.reduce((a, b) => a + b, 0);

  const within = (start, next, owner, wanted) => {
    let low = start[owner];
    let high = start[owner + 1] - 1;
    while (low <= high) {
      const middle = (low + high) >> 1;
      if (next[middle] === wanted) return middle;
      if (next[middle] < wanted) low = middle + 1; else high = middle - 1;
    }
    return -1;
  };
  const alone = (w) => (first[w] + 0.5) / total;
  /** How surprising a word is after two others, in nats. -1 stands for "not known". */
  const surprise = (before2, before, w) => {
    let p = 0.12 * alone(w) + 1e-8;
    const pair = before < 0 ? -1 : within(pairStart, pairNext, before, w);
    if (before < 0) p += 0.88 * alone(w);
    else if (pair >= 0) p += 0.45 * pairTimes[pair] / first[before];
    if (before >= 0 && before2 >= 0) {
      const from = within(pairStart, pairNext, before2, before);
      const triple = from < 0 ? -1 : within(tripleStart, tripleNext, from, w);
      if (triple >= 0) p += 0.43 * tripleTimes[triple] / pairTimes[from];
    }
    return -Math.log(p);
  };

  // Every way to say one word or a run of words. `cost` is what a less usual way costs.
  const ways = [];
  const waysOf = new Map();
  const say = (list, sounds, cost, note = '') => {
    const key = list.join(' ') + '|' + sounds;
    if (!sounds || waysOf.has(key)) return;
    waysOf.set(key, ways.length);
    ways.push({ words: list, sounds, cost, note });
  };
  words.forEach((word, i) => { if (i) say([i], word.sounds, 0); });
  for (const { words: run, sounds, note } of tongue.run) {
    const list = run.map((w) => number.get(w));
    sounds.forEach((s, i) => { if (s) say(list, s, 0.2 + 0.2 * i, note); });
  }
  for (const [test, change, cost] of tongue.also) {
    for (const way of ways.slice()) if (way.words.length === 1 && test.test(way.sounds)) say(way.words, change(way.sounds), way.cost + cost);
  }

  // The tree. Points 0 is the root; 1 to 3 are the root after a linking z, t or n.
  const children = [new Map(), new Map(), new Map(), new Map()];
  const ends = [[], [], [], []];
  ways.forEach((way, w) => {
    let node = 0;
    for (const s of way.sounds) {
      let next = children[node].get(s);
      if (next === undefined) {
        next = children.push(new Map()) - 1;
        ends.push([]);
        children[node].set(s, next);
      }
      node = next;
    }
    ends[node].push(w);
  });
  for (const [s, node] of children[0]) if (isVowel(s)) for (let i = 1; i <= LINKS.length; i++) children[i].set(s, node);
  // What the likeliest word below a point costs: a hint that keeps rare branches from crowding.
  const hint = new Float32Array(children.length).fill(99);
  const best = new Int32Array(children.length).fill(-1);
  for (let node = children.length - 1; node >= 0; node--) {
    for (const w of ends[node]) {
      const cost = 0.5 * -Math.log(alone(ways[w].words[0])) + ways[w].cost;
      if (cost < hint[node]) { hint[node] = cost; best[node] = w; }
    }
    for (const child of children[node].values()) if (hint[child] < hint[node]) { hint[node] = hint[child]; best[node] = best[child]; }
  }
  // The same tree in the shape the search reads fastest.
  const branches = children.map((all) => ({ sounds: Uint8Array.from(all.keys(), (s) => SOUNDS.indexOf(s)), nodes: Int32Array.from(all.values()) }));
  // A word cut short, such as l', stands only before a vowel.
  const cut = words.map((w) => (code === 'fr' || code === 'it') && isCut(w.shape));
  const misfit = (before, w) => before > 0 && cut[before] && !/^[jwɥh]/.test(words[w].sounds) && !isVowel(words[w].sounds[0] ?? 'a');
  const link = words.map((w) => 1 + LINKS.indexOf(tongue.linking[w.shape.slice(-1)]));

  return {
    code, tongue, words, number, ways, branches, ends, hint, best, cut, misfit, link, links: LINKS, surprise,
    dropped: tongue.dropped.map((w) => number.get(w)).filter(Boolean),
    phrase: (list) => join(list.map((w) => words[w].shape)),
    sentences: sentenceText.split('\n'),
  };
}
