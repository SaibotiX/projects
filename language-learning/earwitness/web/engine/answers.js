// Everything the pages ask of the engine, as plain data. Runs in the worker and in the tests.
import { ears } from './ears.js';
import { hear, learn, trace } from './hear.js';
import { isVowel, sign, simple } from './sounds.js';
import { join, tokens } from './words.js';

const READERS = ['en', 'de', 'fr', 'it', 'es']; // the order of translations in the data

/** `tongue` from openTongue; `voice` from openVoice. */
export function answers(tongue, voice) {
  const { code, words, number } = tongue;
  const own = new Map();
  const reader = (ear) => (word) => {
    const key = ear + word;
    if (!own.has(key)) own.set(key, word.length > 1 ? simple(voice.read(ears[ear].voice, word), ear) : '');
    return own.get(key);
  };

  // The sentences with translations, cut into words the first time they are wanted.
  let known;
  const sentences = () => (known ??= tongue.sentences.map((line) => {
    const [id, text, ...translated] = line.split('\t');
    const list = tokens(text, code).map((t) => number.get(t.key) ?? -1);
    return { id, text, translated, list, plain: list.join(' ') };
  }));
  const weight = (w) => (w > 0 ? Math.min(9, tongue.surprise(-1, -1, w)) : 0);

  /** The exact sentence if it is known, and others that share the most with it. */
  const near = (list, ear, count = 3) => {
    // In the listener's language if there is a translation, else in English.
    const meaning = (s) => s.translated[READERS.indexOf(ear)] || s.translated[0];
    const plain = list.join(' ');
    const wanted = new Set(list);
    const pairs = new Set(list.slice(1).map((w, i) => list[i] + ' ' + w));
    const whole = list.reduce((sum, w) => sum + weight(w), 0);
    let exact = null;
    const scored = [];
    for (const s of sentences()) {
      if (s.plain === plain) { exact ??= s; continue; }
      let score = 0;
      let size = 0;
      const met = new Set();
      s.list.forEach((w, i) => {
        size += weight(w);
        if (wanted.has(w) && !met.has(w)) { met.add(w); score += weight(w); }
        if (i && pairs.has(s.list[i - 1] + ' ' + w)) score += 3;
      });
      if (score > 0.4 * whole && meaning(s)) scored.push([score / Math.sqrt(size * whole), s]);
    }
    scored.sort((a, b) => b[0] - a[0]);
    const show = (s) => ({ id: s.id, text: s.text, meaning: meaning(s) });
    return { exact: exact && show(exact), like: scored.slice(0, count).map(([, s]) => show(s)) };
  };

  const gloss = (w, ear) => {
    if (code !== 'en') return words[w].gloss;
    return words[w].gloss.split(';').find((g) => g.startsWith(ear + ':'))?.slice(3) ?? '';
  };
  /** One reading as the page shows it: a column for each word or run of words said as one. */
  const describe = (graph, reading, learnt, ear) => {
    const lines = trace(graph, reading, tongue, learnt);
    const list = reading.words.map((w) => (w === -2 ? -2 : w < -2 ? -w - 3 : w));
    const columns = reading.ways.map((w, i) => {
      if (w === -2) return { text: '…', heard: '…', words: [] };
      const dropped = w < -2;
      const way = dropped ? { words: [-w - 3], sounds: '', note: '' } : tongue.ways[w];
      const heard = lines.filter((l) => l.way === i);
      return {
        text: join(way.words.map((n) => words[n].shape)), words: way.words, dropped, note: way.note, sounds: way.sounds,
        heard: '', from: Math.min(...heard.filter((l) => l.at >= 0).map((l) => l.at)),
        meaning: way.words.map((n) => ({ word: words[n].shape, gloss: gloss(n, ear) })),
      };
    });
    // Each letter goes to the word in whose stretch it lies.
    let current = 0;
    [...graph.written].forEach((letter, at) => {
      columns.forEach((c, i) => { if (Number.isFinite(c.from) && c.from <= at) current = i; });
      if (letter !== '…' && columns[current]) columns[current].heard += letter;
    });
    columns.forEach((c) => { c.heard = c.heard.trim(); delete c.from; });
    return {
      text: join(list.map((w) => (w < 0 ? '…' : words[w].shape))), list: list.filter((w) => w > 0), columns, cost: reading.cost,
      same: reading.others.map((o) => join(o.words.map((w) => (w === -2 ? '…' : words[w < -2 ? -w - 3 : w].shape)))),
    };
  };

  const listOf = (text) => tokens(text, code).map((t) => ({ key: t.key, w: number.get(t.key) }));

  /** The reading of a sentence that is known to be right, in the way it fits the writing best. */
  const fit = (heard, ear, text, learnt) => {
    const list = listOf(text);
    const unknown = list.filter((t) => !t.w).map((t) => t.key);
    if (!list.length || unknown.length) return { unknown };
    const wanted = list.map((t) => t.w);
    const { graph, readings } = hear(heard, ear, tongue, { learnt, readWord: reader(ear), only: new Set(wanted), count: 40 });
    const plain = wanted.join(' ');
    const flat = (r) => r.words.map((w) => (w < -2 ? -w - 3 : w)).join(' ');
    const right = readings.flatMap((r) => [r, ...r.others]).find((r) => flat(r) === plain)
      ?? { words: wanted, ways: wanted.map((w) => tongue.ways.findIndex((x) => x.words.length === 1 && x.words[0] === w)), cost: 0, others: [] };
    return { graph, right };
  };

  return {
    hear(text, ear, learnt, without = []) {
      const { graph, readings } = hear(text, ear, tongue, { learnt, readWord: reader(ear), without: new Set(without) });
      const letters = graph.written.replace(/[ …?*]/g, '').length || 1;
      const shown = readings.map((r) => describe(graph, r, learnt, ear));
      if (!shown.length) return { readings: [] };
      const lead = shown[1] ? shown[1].cost - shown[0].cost : 9;
      const each = shown[0].cost / letters;
      const sure = lead > 1.5 && each < 1.7 ? 'sure' : each > 2.3 || (letters < 5 && lead < 1) ? 'wild' : 'maybe';
      return { readings: shown, sure };
    },
    near: (list, ear) => near(list, ear),
    /** What a confirmed or corrected sentence teaches: the new table, and what was heard differently. */
    teach(heard, ear, text, learnt = {}) {
      const { graph, right, unknown } = fit(heard, ear, text, learnt);
      if (!graph) return { unknown };
      const lines = trace(graph, right, tongue, learnt);
      // Something else altogether, or a slip: that would only spoil what is known.
      const far = lines.cost > 1.9 * Math.max(3, lines.filter((l) => l.sound).length);
      const table = structuredClone(learnt);
      if (!far) learn(table, lines);
      const reading = describe(graph, right, learnt, ear);
      return { learnt: table, reading, far };
    },
    /** What the table says about these ears: letters that serve two sounds, and sounds never written. */
    portrait(learnt) {
      const example = (sound) => words.slice(1, 1500).find((w) => w.sounds.includes(sound) && w.sounds.length <= 4 && w.sounds.length > 1 && !/['-]/.test(w.shape))?.shape ?? '';
      const bySounds = new Map(words.slice(1, 9000).filter((w) => w.sounds.length > 1 && !/['-]/.test(w.shape)).reverse().map((w) => [w.sounds, w.shape]));
      const pairs = (a, b) => {
        const out = [];
        for (const w of words.slice(1, 4000)) {
          if (out.length === 3) break;
          if (!w.sounds.includes(a) || w.sounds.length < 2 || w.sounds.length > 4 || /['-]/.test(w.shape)) continue;
          const other = bySounds.get(w.sounds.replace(a, b));
          if (other && other !== w.shape && !out.some((p) => p.includes(other) || p.includes(w.shape))) out.push([w.shape, other]);
        }
        return out;
      };
      const mixed = new Map();
      for (const [letters, row] of Object.entries(learnt)) {
        if (!letters || letters.startsWith('=')) continue;
        const heard = Object.entries(row).filter(([s]) => s !== '-').sort((a, b) => b[1] - a[1]);
        for (let i = 0; i < heard.length; i++) for (let j = i + 1; j < heard.length; j++) {
          const [a, b] = [heard[i][0], heard[j][0]].sort();
          if (isVowel(a) !== isVowel(b)) continue;
          const key = a + b;
          const have = mixed.get(key) ?? { a, b, letters: [], times: 0 };
          have.letters.push(letters);
          have.times += Math.min(heard[i][1], heard[j][1]);
          mixed.set(key, have);
        }
      }
      return {
        mixed: [...mixed.values()].sort((x, y) => y.times - x.times).slice(0, 8)
          .map((m) => ({ ...m, wordA: example(m.a), wordB: example(m.b), pairs: pairs(m.a, m.b) })),
        lost: Object.entries(learnt[''] ?? {}).sort((x, y) => y[1] - x[1]).slice(0, 6).map(([sound, times]) => ({ sound: sign(sound), times, word: example(sound) })),
      };
    },
    swallowed: () => tongue.tongue.run.filter((r) => r.note).map((r) => ({ words: join(r.words), note: r.note })),
    say: (text, slow) => voice.say(tongue.tongue.voice, text, slow ? 85 : 145),
  };
}
