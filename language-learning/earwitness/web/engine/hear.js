// Finds what was most likely said, given what somebody wrote down by ear. A search over all ways to read
// the writing, all words of the language and all places where a word may end, best guesses first.
import { lattice } from './ears.js';
import { isVowel, SOUNDS, TAILS, unlike } from './sounds.js';

// PART: nats for two sounds that have nothing in common. LANGUAGE: how much the usual order of words
// counts against the sounds. BREAK: a word ends where no space was written.
export const WEIGHTS = { PART: 6.5, LANGUAGE: 0.5, BREAK: 0.5 };
const BEAM = 700;
const WIDE = 11;
const GAP = -2;
const HISTORY = 2 ** 20;

// What it costs to say that a written sound was never there, in nats.
const lost = (sound) => ({ '': 0, h: 0.8, ə: 2.2, r: 1.9, ʌ: 2.9, ɚ: 2.9, ɐ: 2.4, n: 2.8, ŋ: 2.6, m: 3.4, e: 3.4, j: 3, w: 2.6, t: 3.2, d: 3.2, ɡ: 3.4 })[sound] ?? 4.2;

const apart = new Map(SOUNDS.map((a) => [a, new Map(SOUNDS.map((b) => [b, unlike(a, b)]))]));
const distance = (a, b) => WEIGHTS.PART * apart.get(a).get(b);

/** What experience with this person's ears does to a cost. `learnt` is { letters: { sound: times } }. */
function known(learnt, letters, sound, cost) {
  const row = letters && learnt?.[letters];
  if (!row) return cost;
  let n = 0;
  for (const times of Object.values(row)) n += times;
  return -Math.log((3 * Math.exp(-cost) + (row[sound] ?? 0)) / (3 + n));
}

const missing = (tongue, sound) => tongue.tongue.unwritten[sound] ?? (sound === 'h' ? 1 : isVowel(sound) ? 3 : 2.8);

/**
 * The readings, best first: [{ words, ways, cost, others }]. `others` are readings that sound the same.
 * `without` and `only` are sets of word numbers that must not, or alone may, occur.
 * Word -2 is a stretch that was not heard; a negative word below that was dropped by the speaker.
 */
export function hear(text, ear, tongue, { learnt, readWord, count = 6, without, only } = {}) {
  const graph = lattice(text, ear, readWord);
  if (!graph.written) return { graph, readings: [] };
  const spaced = graph.written.includes(' ');
  const steps = new Map();
  for (const s of graph.steps) steps.set(s.from, [...(steps.get(s.from) ?? []), s]);
  const points = graph.order.map((_, i) => i).sort((a, b) => graph.order[a] - graph.order[b]);
  const at = graph.order.map(() => new Map());

  // What was said so far, as a chain; the same chain has the same number.
  const chain = [{ way: -1, before: -1, last: 0, last2: -1 }];
  const chained = new Map();
  const extend = (from, way) => {
    const key = from * 2 ** 20 + way + 5000;
    let n = chained.get(key);
    if (n === undefined) {
      const { last, last2 } = chain[from];
      let next;
      if (way === GAP) next = { last: -1, last2: -1 };
      else if (way < GAP) next = { last: -way - 3, last2: last };
      else {
        const list = tongue.ways[way].words;
        next = { last: list[list.length - 1], last2: list.length > 1 ? list[list.length - 2] : last };
      }
      n = chain.push({ way, before: from, ...next }) - 1;
      chained.set(key, n);
    }
    return n;
  };
  const wordCost = (from, list) => {
    let { last, last2 } = chain[from];
    let cost = 0;
    for (const w of list) { cost += tongue.surprise(last2, last, w) + (tongue.misfit(last, w) ? 6 : 0); last2 = last; last = w; }
    return WEIGHTS.LANGUAGE * cost;
  };

  // A guess: where in the tree, what was said before, the sound just heard, what it costs so far.
  const put = (point, node, said, sound, cost) => {
    const all = at[point];
    if (cost > (all.least ?? 1e9) + WIDE) return null;
    if (cost < (all.least ?? 1e9)) all.least = cost;
    const key = (said * HISTORY + node) * 2 + (TAILS[sound] ? 1 : 0);
    const have = all.get(key);
    if (have && have.cost <= cost) return null;
    const guess = { node, said, sound, cost };
    all.set(key, guess);
    return guess;
  };
  const hint = (node) => WEIGHTS.LANGUAGE * tongue.hint[node];

  // For each step, what it costs to take it as each sound of the language.
  for (const step of graph.steps) {
    const { sound: s } = step;
    if (s === '' || s === ' ' || s === '…') continue;
    step.as = new Float32Array(SOUNDS.length);
    SOUNDS.forEach((sound, i) => { step.as[i] = s === '?' ? 1.5 : known(learnt, step.letters, sound, step.cost + distance(s, sound)); });
    step.none = s === '?' ? 1.5 : known(learnt, step.letters, '-', step.cost + lost(s));
    step.tail = s === '?' ? 1.5 : Math.min(step.none, step.cost + 0.1);
  }
  const absent = SOUNDS.map((sound) => missing(tongue, sound));

  put(0, 0, 0, '', 0);
  for (const point of points) {
    let guesses = [...at[point].values()].sort((a, b) => a.cost - b.cost);
    const least = guesses[0]?.cost ?? 0;
    guesses = guesses.filter((g, i) => i < BEAM && g.cost <= least + WIDE);
    // Moves that use up no letters: a word ends, a sound was not written, a word was swallowed.
    for (let i = 0; i < guesses.length && i < 3 * BEAM; i++) {
      const g = guesses[i];
      const push = (...rest) => { const made = put(point, ...rest); if (made) guesses.push(made); };
      if (g.node > 3 || g.node === 0) {
        for (const w of tongue.ends[g.node]) {
          const way = tongue.ways[w];
          if (without && way.words.some((n) => without.has(n))) continue;
          if (only && !way.words.every((n) => only.has(n))) continue;
          push(0, extend(g.said, w), g.sound, g.cost - hint(g.node) + way.cost + wordCost(g.said, way.words) + WEIGHTS.BREAK);
        }
      }
      if (point !== graph.end || g.node) {
        const { sounds, nodes } = tongue.branches[g.node];
        for (let c = 0; c < sounds.length; c++) {
          const cost = absent[sounds[c]];
          const next = nodes[c];
          if (g.cost + cost <= least + WIDE) push(next, g.said, '', g.cost + cost + hint(next) - (g.node > 3 ? hint(g.node) : 0));
        }
      }
      if (g.node === 0 && g.said && tongue.dropped.length && chain[g.said].way >= GAP) {
        for (const w of tongue.dropped) push(0, extend(g.said, -w - 3), g.sound, g.cost + 1.2 + wordCost(g.said, [w]));
      }
    }
    if (point === graph.end) { at[point].done = guesses; break; }
    for (const step of steps.get(point) ?? []) {
      for (const g of guesses) {
        if (g.cost > least + WIDE) continue;
        const { sound: s } = step;
        if (s === ' ') { put(step.to, g.node, g.said, g.sound, g.cost + (g.node > 3 ? 1.1 : g.node ? 0.3 : -WEIGHTS.BREAK)); continue; }
        if (s === '…') {
          if (g.node === 0) put(step.to, 0, extend(g.said, GAP), '', g.cost + 1);
          else if (g.node > 3 && tongue.best[g.node] >= 0) {
            const w = tongue.best[g.node];
            put(step.to, 0, extend(extend(g.said, w), GAP), '', g.cost - hint(g.node) + 2 + wordCost(g.said, tongue.ways[w].words));
          }
          continue;
        }
        if (s === '') { put(step.to, g.node, g.said, g.sound, g.cost + step.cost); continue; }
        put(step.to, g.node, g.said, '', g.cost + (TAILS[g.sound]?.includes(s) ? step.tail : step.none));
        const { sounds, nodes } = tongue.branches[g.node];
        const base = g.cost - (g.node > 3 ? hint(g.node) : 0);
        const limit = (at[step.to].least ?? 1e9) + WIDE - base;
        for (let c = 0; c < sounds.length; c++) {
          const cost = step.as[sounds[c]];
          if (cost < 6 && cost < limit) put(step.to, nodes[c], g.said, SOUNDS[sounds[c]], base + cost + hint(nodes[c]));
        }
        const link = g.node === 0 && tongue.link[Math.max(0, chain[g.said].last)];
        if (link) put(step.to, link, g.said, '', g.cost + 0.1 + step.as[SOUNDS.indexOf(tongue.links[link - 1])]);
      }
    }
    if (!spaced) at[point] = null;
  }

  const ended = (at[graph.end].done ?? []).filter((g) => g.node === 0 && g.said)
    .map((g) => (tongue.cut[chain[g.said].last] ? { ...g, cost: g.cost + 6 } : g)).sort((a, b) => a.cost - b.cost);
  const readings = [];
  const bySound = new Map();
  for (const g of ended) {
    const list = [];
    for (let n = g.said; n > 0; n = chain[n].before) list.unshift(chain[n].way);
    const words = list.flatMap((w) => (w === GAP ? [GAP] : w < GAP ? [w] : tongue.ways[w].words));
    const plain = words.map((w) => (w < GAP ? '' : w)).filter((w) => w !== '').join(' ');
    const reading = { words, ways: list, cost: g.cost, others: [], plain, sounds: list.map((w) => (w >= 0 ? tongue.ways[w].sounds : '')).join('') };
    const same = bySound.get(reading.sounds) ?? readings.find((r) => r.plain === plain);
    if (same) {
      if (same.plain !== plain && same.others.length < 3 && g.cost < same.cost + 4 && !same.others.some((o) => o.plain === plain)) same.others.push(reading);
      continue;
    }
    if (readings.length === count) continue;
    readings.push(reading);
    bySound.set(reading.sounds, reading);
  }
  return { graph, readings };
}

/**
 * Lays the letters beside the sounds of one reading: [{ letters, sound, way }] in order. `sound` is '' for
 * letters that stand for nothing, `letters` is '' for sounds that were not written. The list has a `cost`.
 */
export function trace(graph, reading, tongue, learnt) {
  const said = [];
  reading.ways.forEach((w, i) => {
    if (w === GAP) said.push({ sound: '…', way: i });
    else if (w >= 0) for (const sound of tongue.ways[w].sounds) said.push({ sound, way: i });
  });
  const width = said.length + 1;
  const cost = graph.order.map(() => new Float64Array(width).fill(1e9));
  const from = graph.order.map(() => new Array(width));
  const steps = [...graph.steps].sort((a, b) => graph.order[a.from] - graph.order[b.from]);
  cost[0][0] = 0;
  const points = graph.order.map((_, i) => i).sort((a, b) => graph.order[a] - graph.order[b]);
  const out = new Map();
  for (const s of steps) out.set(s.from, [...(out.get(s.from) ?? []), s]);
  for (const p of points) {
    for (let j = 0; j < width; j++) {
      if (cost[p][j] >= 1e9) continue;
      const better = (q, k, c, step, sound) => { if (cost[p][j] + c < cost[q][k]) { cost[q][k] = cost[p][j] + c; from[q][k] = { p, j, step, sound }; } };
      if (j + 1 < width) better(p, j + 1, said[j].sound === '…' ? 9 : missing(tongue, said[j].sound), null, said[j]);
      for (const step of out.get(p) ?? []) {
        const { sound: s } = step;
        if (s === ' ') { better(step.to, j, 0, step, null); continue; }
        if (s === '…') { if (said[j]?.sound === '…') better(step.to, j + 1, 0, step, said[j]); continue; }
        if (s === '') { better(step.to, j, step.cost, step, null); continue; }
        const tail = j && TAILS[said[j - 1].sound]?.includes(s);
        better(step.to, j, s === '?' ? 1.5 : tail ? step.cost + 0.1 : known(learnt, step.letters, '-', step.cost + lost(s)), step, null);
        if (j < said.length && said[j].sound !== '…') better(step.to, j + 1, s === '?' ? 1.5 : known(learnt, step.letters, said[j].sound, step.cost + distance(s, said[j].sound)), step, said[j]);
      }
    }
  }
  const lines = [];
  lines.cost = cost[graph.end][said.length];
  let p = graph.end;
  let j = said.length;
  while (p !== 0 || j !== 0) {
    const back = from[p][j];
    if (!back) return [];
    lines.unshift({ letters: back.step?.letters ?? '', heard: back.step?.sound ?? '', sound: back.sound?.sound ?? '', way: back.sound?.way ?? -1, at: back.step ? graph.order[back.p] : -1 });
    p = back.p;
    j = back.j;
  }
  return lines;
}

/**
 * Counts a confirmed reading into what is known about these ears. Changes `learnt`. Sounds for which
 * nothing was written are kept under ''.
 */
export function learn(learnt, lines) {
  for (const { letters, heard, sound } of lines) {
    if (/[ …?*]/.test(heard) || sound === '…' || (!letters && !sound)) continue;
    const row = (learnt[letters] ??= {});
    const key = sound || '-';
    row[key] = (row[key] ?? 0) + 1;
  }
}
