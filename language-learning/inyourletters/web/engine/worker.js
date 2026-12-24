// Spelling and speaking happen here, beside the page, so that the page stays quick.
import { openVoice } from './voice.js';
import { READERS, SPEAKERS } from './readers.js';
import { lost, speller, tidy } from './spell.js';
import { apart, compare, sounds } from './sounds.js';

const file = async (name) => {
  const answer = await fetch('/voice/' + name);
  if (!answer.ok) throw new Error('The voices could not be fetched.');
  return new Uint8Array(await answer.arrayBuffer());
};
const json = async (path) => (await fetch(path)).json();

const ready = (async () => {
  const [index, pairs] = await Promise.all([json('/voice/index.json'), json('/engine/pairs.json')]);
  const voice = await openVoice(index, file);
  return { voice, ...speller(voice, pairs) };
})();
let travellers;

const target = async (engine, name) => {
  if (name.s === 'ru') await engine.voice.knowRussian();
  return engine.spoken(name.s, name.w || name.n);
};
// The spelling that people abroad see: as written, if it is in Latin letters.
const seen = (name) => [name.l, name.n].find((text) => text && /^[\p{Script=Latin}\p{M}\s'’.-]+$/u.test(text));

const work = {
  async ready() { return true; },
  /** What each reader makes of the name when left alone: { code: distance }, none for other scripts. */
  async damage(engine, { name }) {
    const wanted = await target(engine, name);
    const text = seen(name);
    return Object.fromEntries(Object.keys(READERS).filter((code) => text && !READERS[code].foreign)
      .map((code) => [code, apart(engine.naive(code, text), wanted)]));
  },
  /** The name for one reader, and what they would have said, in the letters of `mine`. */
  async sign(engine, { name, reader, mine }) {
    const wanted = await target(engine, name);
    if (!wanted.length) return null;
    const { text, parts, beat, heard, off } = engine.spell(reader, wanted, seen(name));
    const alone = mine && !READERS[reader].foreign && seen(name) ? engine.naive(reader, seen(name)) : null;
    return { text, parts, beat, off, lost: lost(wanted, heard),
      alone: alone && { text: engine.spell(mine, alone).text, off: apart(alone, wanted) } };
  },
  async say(engine, { name, reader, text }) {
    if (name) {
      await target(engine, name);
      const spoken = (name.w || name.n).split('-').join(name.w ? '' : ' ');
      return { samples: engine.voice.say(SPEAKERS[name.s].voice, tidy(spoken)), rate: engine.voice.rate };
    }
    return { samples: engine.voice.say(READERS[reader].voice, tidy(text)), rate: engine.voice.rate };
  },
  /** Names by how much the chosen readers agree on them: [[name, gender, where from, distance], ...]. */
  async travel(engine, { readers, gender }) {
    travellers ??= json('/names.json').then((book) => ({
      column: Object.fromEntries(book.readers.map((code, i) => [code, i])),
      names: book.names.map(([name, kind, from, said]) => [name, kind, from, said.split(' ').map(sounds)]),
    }));
    const { column, names } = await travellers;
    return names.filter((n) => n[1] & gender)
      .map(([name, kind, from, said]) => [name, kind, from, widest(readers.map((code) => said[column[code]]))])
      .sort((a, b) => a[3] - b[3]);
  },
  /** One name as each chosen reader says it, in the letters of `mine`. */
  async said(engine, { text, readers, mine }) {
    const heard = readers.map((code) => engine.naive(code, text));
    return { off: widest(heard), said: heard.map((list) => engine.spell(mine, list).text) };
  },
};

function widest(all) {
  let most = 0;
  for (let i = 0; i < all.length; i++) {
    for (let k = i + 1; k < all.length; k++) {
      most = Math.max(most, compare(all[i], all[k]) / Math.max(all[i].length, all[k].length, 1));
    }
  }
  return most;
}

onmessage = async ({ data: { id, op, ask } }) => {
  try {
    postMessage({ id, answer: await work[op](await ready, ask) });
  } catch (error) {
    postMessage({ id, error: error.message });
  }
};
