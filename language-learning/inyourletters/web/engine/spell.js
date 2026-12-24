// Writes a spoken name in the spelling of a reader: propose spellings from learnt pieces, let the
// machine read each one as that reader would, keep the one that comes out closest.
import { READERS, SPEAKERS } from './readers.js';
import { apart, compare, isVowel, missing, sounds, unlike } from './sounds.js';

const BEAM = 16;
const STEPS = 60;
const PROPOSED = 40;
const ROUNDS = 3;
const ODD = 0.01;

const fixes = new Map([...Object.values(READERS), ...Object.values(SPEAKERS)].filter((r) => r.fix).map((r) => [r.voice, r.fix]));

export function speller(voice, pairs) {
  // Letters that never meet in the names of a language look wrong to its readers.
  const usual = new Map(Object.entries(pairs).map(([code, text]) => [code, new Set(text.match(/../gsu))]));
  const odd = (code, text) => {
    const seen = usual.get(code);
    if (!seen) return 0;
    let count = 0;
    const whole = '^' + text + '$';
    for (let i = 0; i < whole.length - 1; i++) if (!seen.has(whole.slice(i, i + 2))) count += 1;
    return ODD * count;
  };
  const learnt = new Map();
  const readings = new Map();
  const neighbours = new Map();

  const read = (code, text) => {
    const key = code + ' ' + text;
    let known = readings.get(key);
    if (!known) {
      if (readings.size > 60000) readings.clear();
      known = sounds(fixes.get(code)?.(voice.read(code, text)) ?? voice.read(code, text));
      readings.set(key, known);
    }
    return known;
  };

  // An English syllable by itself. The machine takes "deh" for a word; people take it for "det"
  // without its t.
  const alone = (code, part) => {
    if (/^ny[aeo]/.test(part)) return [...sounds('ɲ'), ...alone(code, part.slice(2))];
    const open = part.match(/^(.*[ei])h$/);
    return open ? read(code, open[1] + 't').slice(0, -1) : read(code, part);
  };

  // What each piece sounds like, asked of the machine once per language.
  function pieces(code) {
    if (learnt.has(code)) return learnt.get(code);
    const reader = READERS[code];
    const units = [];
    const bySound = new Map();
    const add = (text, list) => {
      if (!list.length || list.length > 5) return;
      // Of pieces that sound the same the two shortest are enough.
      const key = list.map((s) => s.id + (s.stress === 2 ? '!' : '')).join();
      const same = bySound.get(key) ?? bySound.set(key, []).get(key);
      if (!same.some((u) => u.text === text)) same.push({ text, list });
    };
    if (reader.units) {
      for (const text of reader.units) add(text, read(reader.voice, text));
    } else {
      const lead = reader.lead ?? 't';
      const open = reader.open ?? 'a';
      const tail = read(reader.voice, lead + open).length;
      const first = (text) => (reader.apart ? alone(reader.voice, text) : read(reader.voice, text + lead + open).slice(0, -tail));
      for (const vowel of reader.vowels) {
        add(vowel, first(vowel));
        for (const onset of reader.onsets) add(onset + vowel, first(onset + vowel));
      }
      for (const coda of reader.codas) add(coda, read(reader.voice, lead + open + coda).slice(tail));
    }
    for (const same of bySound.values()) units.push(...same.sort((a, b) => a.text.length - b.text.length).slice(0, 2));
    learnt.set(code, units);
    return units;
  }

  function propose(units, target) {
    // Each beam entry points back to the one before it.
    const beams = Array.from({ length: target.length + 1 }, () => []);
    beams[0].push({ cost: 0, unit: null, before: null });
    for (let at = 0; at < target.length; at++) {
      beams[at].sort((a, b) => a.cost - b.cost).splice(BEAM);
      const next = [];
      for (const unit of units) {
        const size = unit.list.length;
        for (let take = Math.max(1, size - 1); take <= size + 1 && at + take <= target.length; take++) {
          const cost = take === size ? side(unit.list, target, at) : compare(unit.list, target.slice(at, at + take));
          if (cost < 0.4 * take + 0.15) next.push([cost + 0.008 * unit.text.length + 0.01, unit, at + take]);
        }
      }
      for (const [cost, unit, to] of next.sort((a, b) => a[0] - b[0]).slice(0, STEPS)) {
        for (const before of beams[at]) beams[to].push({ cost: before.cost + cost, unit, before });
      }
      // A sound the reader has no piece for can be left out.
      const skip = missing(target[at]) + 0.05;
      for (const from of beams[at]) beams[at + 1].push({ ...from, cost: from.cost + skip });
    }
    return beams[target.length].filter((b) => b.unit).sort((a, b) => a.cost - b.cost).slice(0, PROPOSED).map((end) => {
      const list = [];
      for (let b = end; b.unit; b = b.before) list.unshift(b.unit);
      return list;
    });
  }

  function near(units, unit) {
    if (!neighbours.has(unit)) {
      neighbours.set(unit, units.filter((u) => u.text !== unit.text).map((u) => [compare(u.list, unit.list), u])
        .sort((a, b) => a[0] - b[0]).slice(0, 14).map((pair) => pair[1]));
    }
    return neighbours.get(unit);
  }

  /** Spells the sounds `target` for a reader; `written` is the name as it stands, if they can read
   *  it. Returns { text, parts: its syllables,
   *  beat: the syllable to stress or -1, heard: what they will say, off: distance }. */
  function spell(code, target, written) {
    const reader = READERS[code];
    if (!target.length) return { text: '', parts: [], beat: -1, heard: [], off: 1 };
    const units = pieces(code);
    const seen = new Map();
    const judge = (list) => {
      const text = list.map((u) => u.text).join('');
      if (!seen.has(text)) {
        const parts = syllables(list);
        const heard = reader.apart ? parts.flatMap((part) => alone(reader.voice, part).map((s) => ({ ...s, stress: 0 })))
          : read(reader.voice, text);
        const off = apart(heard, target);
        const vague = reader.apart ? 0.05 * parts.filter((part) => /[ieo]$/.test(part) && !/(ee|oo|eye)$/.test(part)).length : 0;
        seen.set(text, { list, text, parts, heard, off, score: off + 0.004 * [...text].length + vague + clumsy(list, text, reader)
          + odd(code, text) });
      }
      return seen.get(text);
    };
    let best = propose(units, target).map(judge);
    // The name as it stands wins when it is read as well as any new spelling.
    if (written && !reader.foreign) {
      const heard = read(reader.voice, legible(code, written));
      const off = apart(heard, target);
      best.push({ list: [{ text: tidy(written), list: heard }], text: tidy(written), parts: [tidy(written)], heard, off, score: off - 0.02 });
    }
    for (let round = 0; round < ROUNDS; round++) {
      best = [...new Set(best)].sort((a, b) => a.score - b.score).slice(0, 4);
      for (const one of [...best]) {
        one.list.forEach((unit, i) => {
          for (const other of near(units, unit)) best.push(judge(one.list.map((u, k) => (k === i ? other : u))));
          if (one.list.length > 1) best.push(judge(one.list.filter((u, k) => k !== i)));
        });
        for (const list of accented(one.list, reader)) best.push(judge(list));
      }
    }
    best.sort((a, b) => a.score - b.score);
    return best[0] ? sign(best[0], target, reader) : { text: '', parts: [], beat: -1, heard: [], off: 1 };
  }

  return {
    spell,
    /** How a reader of `code` says `text` as it stands. */
    naive: (code, text) => read(READERS[code].voice, legible(code, text)),
    /** How the name is said at home. Hyphens cut it into syllables that are read one by one, and a
     *  syllable in capitals carries the stress: shi-VAWN. */
    spoken(speaker, text) {
      const { voice: code } = SPEAKERS[speaker];
      if (!/\S-\S/.test(text)) return read(code, tidy(text));
      const loud = /\p{Ll}/u.test(text);
      return text.trim().split('-').filter(Boolean).flatMap((part) => {
        const stress = loud && part.length > 1 && !/\p{Ll}/u.test(part);
        let first = true;
        return read(code, tidy(part)).map((sound) => {
          const beat = stress && first && isVowel(sound);
          if (beat) first = false;
          return { ...sound, stress: beat ? 2 : 0 };
        });
      });
    },
  };
}

// Letters a reader does not know lose their marks in the reader's eye: ễ is an e to a German.
const BARE = { ł: 'l', đ: 'd', ð: 'd', þ: 'th', ø: 'o', æ: 'ae', œ: 'oe', ß: 'ss', ı: 'i', ə: 'e' };
const OWN = new Map();
function legible(code, text) {
  if (!OWN.has(code)) OWN.set(code, new Set(READERS[code].onsets.concat(READERS[code].vowels).join('')));
  return [...tidy(text)].map((c) => {
    if (OWN.get(code).has(c) || /[a-z' -]/.test(c)) return c;
    const bare = BARE[c] ?? c.normalize('NFD')[0];
    return /[a-z]/.test(bare) ? bare : '';
  }).join('');
}

export const tidy = (text) => text.trim().normalize('NFC').toLowerCase();

function side(list, target, at) {
  let cost = 0;
  for (let i = 0; i < list.length; i++) cost += unlike(list[i], target[at + i]);
  return cost;
}

// The same letters with the accent on each vowel in turn, and with none.
function accented(list, { accent }) {
  if (!accent) return [];
  const bare = list.map((u) => ({ ...u, text: [...u.text].map((c) => (accent.includes(c) ? c.normalize('NFD')[0] : c)).join('') }));
  const plainOf = [...accent].map((c) => c.normalize('NFD')[0]);
  const all = [bare];
  bare.forEach((unit, i) => {
    const at = [...unit.text].findIndex((c) => plainOf.includes(c));
    if (at < 0) return;
    const text = [...unit.text];
    text[at] = accent[plainOf.indexOf(text[at])];
    all.push(bare.map((u, k) => (k === i ? { ...u, text: text.join('') } : u)));
  });
  return all;
}

// What the machine reads without blinking but a person stumbles over.
function clumsy(list, text, reader) {
  let cost = 0;
  const plainText = text.normalize('NFD');
  if (/(.)\1\1/u.test(text) || /^([a-z])\1/.test(text)) cost += 0.06;
  // "ah-keen", not "ahk-een": a consonant goes with the vowel after it.
  list.forEach((unit, i) => {
    const before = list[i - 1];
    if (i > 1 && isVowel(unit.list[0]) && !before.list.some(isVowel)) cost += reader.apart ? 0.02 : 0.004;
  });
  let row = 0;
  for (const unit of list) {
    row = unit.list.some(isVowel) ? 0 : row + 1;
    if (row > 2) cost += 0.04;
  }
  if (reader.accents) {
    const accents = (plainText.match(/[\u{300}-\u{302}]/gu) ?? []).length;
    cost += 0.01 * accents + (accents > reader.accents ? 0.1 : 0);
    // Greek writes the stress of every longer word.
    if (reader.dict === 'el' && !accents && list.filter((u) => u.list.some(isVowel)).length > 1) cost += 0.06;
  }
  // A Korean block does not end in a letter that the next block could begin with.
  if (reader.dict === 'ko') cost += 0.05 * [...text].filter((c, i, all) => ending(c) && first(all[i + 1]) === 11).length;
  return cost;
}

const ending = (c) => (c.charCodeAt(0) - 0xac00) % 28;
const first = (c) => (c ? Math.floor((c.charCodeAt(0) - 0xac00) / 588) : -1);

function syllables(list) {
  const parts = [];
  let open = true;
  for (const unit of list) {
    const vowel = unit.list.some(isVowel);
    if (!parts.length || (vowel && !open)) parts.push(unit.text);
    else parts[parts.length - 1] += unit.text;
    open = !vowel && parts.length === 1 && open;
  }
  return parts;
}

// The finished spelling. `beat` is found through the vowel that meets the stressed one.
function sign({ list, text, parts, heard, off }, target, reader) {
  let beat = -1;
  if (parts.length > 1 && target.filter(isVowel).length > 1) {
    const met = compare(target, heard, true).find(([a]) => a?.stress === 2)?.[1];
    const vowels = heard.filter(isVowel);
    const share = parts.map((part, i) => partVowels(list, parts, i));
    let left = vowels.indexOf(met);
    if (left >= 0) beat = share.findIndex((n) => (left -= n) < 0);
  }
  const written = reader.apart ? parts.map((p, i) => (i === beat ? p.toUpperCase() : p)).join('-') : text;
  return { text: capital(written, reader), parts, beat, heard, off };
}

function partVowels(list, parts, index) {
  let at = 0;
  let from = 0;
  for (let i = 0; i < index; i++) from += parts[i].length;
  let count = 0;
  for (const unit of list) {
    if (at >= from && at < from + parts[index].length) count += unit.list.filter(isVowel).length;
    at += unit.text.length;
  }
  return count;
}

const capital = (text, reader) => (reader.dict === 'ka' ? text
  : text.replace(/^./u, (c) => c.toLocaleUpperCase(reader.dict)));

/** The sounds this reader will still miss: [{ wanted, got }], null for a sound left out or added. */
export function lost(target, heard) {
  return compare(target, heard, true)
    .filter(([a, b]) => (a && b ? unlike(a, b) : missing(a ?? b)) > 0.24)
    .map(([a, b]) => ({ wanted: a?.s ?? null, got: b?.s ?? null }));
}
