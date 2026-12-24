// The sounds all five languages and all five ears share, one character each, and how far apart two of
// them are to a listener. The weights are a judgement tuned on written-down examples, not a
// measurement. After an idea in inyourletters/web/engine/sounds.js.

// symbol: [height 0 close .. 3 open, 0 front .. 2 back, rounded]
const VOWELS = {
  i: [0, 0, 0], y: [0, 0, 1], u: [0, 2, 1], ɪ: [0.4, 0.2, 0], ʏ: [0.4, 0.3, 1], ʊ: [0.4, 1.8, 1],
  e: [1, 0, 0], ø: [1, 0.4, 1], o: [1, 2, 1], ə: [1.5, 1, 0], ɛ: [2, 0, 0], œ: [2, 0.4, 1],
  ʌ: [2.3, 1.3, 0], ɔ: [2, 2, 1], æ: [2.6, 0, 0], ɐ: [2.4, 1, 0], a: [3, 0.9, 0], ɑ: [3, 1.8, 0],
  ɚ: [1.6, 1, 0.3],
  // One symbol for a sound that moves: the vowels of day, my, go, now, boy.
  E: [1, 0, 0], I: [2.7, 0.8, 0], O: [1.1, 1.8, 1], W: [2.7, 1.2, 0.3], Y: [2, 1.8, 1],
  // Vowels said partly through the nose: French an, in, on.
  1: [2.7, 1.7, 0.4], 2: [2.3, 0.3, 0], 3: [1.4, 2, 1],
};
// symbol: [place 0 lips .. 7 throat, manner, voiced]. C J T D are ch, j, ts, dz.
const CONSONANTS = {
  p: [0, 'stop', 0], b: [0, 'stop', 1], m: [0, 'nasal', 1], f: [0.5, 'fric', 0], v: [0.5, 'fric', 1],
  w: [0.8, 'glide', 1], ɥ: [1.5, 'glide', 1], θ: [1.5, 'fric', 0], ð: [1.5, 'fric', 1], t: [2, 'stop', 0],
  d: [2, 'stop', 1], ɾ: [2, 'stop', 0.6], s: [2, 'fric', 0], z: [2, 'fric', 1], n: [2, 'nasal', 1],
  l: [2, 'side', 1], r: [4, 'r', 1], ʃ: [3, 'fric', 0], ʒ: [3, 'fric', 1], ç: [4, 'fric', 0],
  j: [4, 'glide', 1], ɲ: [4, 'nasal', 1], ʎ: [4, 'side', 1], k: [5, 'stop', 0], ɡ: [5, 'stop', 1],
  x: [5, 'fric', 0], ŋ: [5, 'nasal', 1], h: [7, 'fric', 0],
  C: [3, 'affr', 0], J: [3, 'affr', 1], T: [2, 'affr', 0], D: [2, 'affr', 1],
};
const MANNER = {
  'affr fric': 0.25, 'affr stop': 0.3, 'fric stop': 0.35, 'fric glide': 0.35, 'glide side': 0.35,
  'glide r': 0.35, 'r side': 0.35, 'fric r': 0.35, 'nasal stop': 0.45, 'glide stop': 0.5,
};
// Pairs that ears treat as closer than their place in the mouth says.
const PAIRS = `v w .15 | b v .2 | h x .15 | h ç .25 | h r .3 | x r .2 | ɡ r .35 | w r .35 | ç x .12 | ç ʃ .15
  ç k .4 | x k .3 | d ð .2 | z ð .25 | s θ .2 | t θ .3 | f θ .25 | v ð .3 | n ɲ .2 | n ŋ .15 | m n .25
  ɲ j .4 | ŋ ɲ .3 | l ʎ .2 | j ʎ .15 | J ʎ .3 | ʒ ʎ .3 | s ʃ .3 | z ʒ .3 | s T .25 | z D .15 | ʒ J .08 | ʃ C .2
  T C .3 | D J .25 | ʃ ʒ .15 | ʃ J .25 | s z .12 | t d .2 | p b .2 | k ɡ .2 | f v .2 | C J .2 | T D .15 | T z .3
  t ɾ .05 | d ɾ .05 | r ɾ .25 | l ɾ .4 | ɥ w .1 | ɥ j .25 | ɥ y .1 | ɥ u .15 | ɥ i .35 | w u .08 | w ʊ .1 | w o .2
  w ɔ .3 | j i .08 | j ɪ .12 | j e .25 | j y .25 | j J .25 | j ʒ .35
  y u .18 | y i .28 | y ʊ .25 | y ø .25 | y ʏ .03 | ʏ ɪ .2 | ʏ ʊ .2 | i ɪ .07 | u ʊ .06 | e ɪ .18 | e i .3
  ø ə .08 | œ ə .08 | ø ɚ .08 | œ ɚ .06 | ø œ .05 | ʌ ə .06 | ʌ œ .12 | ʌ ø .15 | ʌ a .1 | ʌ ɔ .25 | ʌ u .4
  ə ɚ .1 | ə ɐ .06 | ɐ ɚ .05 | ɐ a .06 | ə e .2 | ə ɛ .2 | ə a .25 | ə o .3 | ə ɔ .3 | ə ʊ .25 | ə ɪ .25 | ə i .4 | ə u .35
  ø u .28 | ø o .3 | ø e .3 | ø ʊ .25 | œ ɔ .28 | œ ɛ .25 | œ ʊ .3 | œ a .35
  æ a .06 | æ ɛ .15 | æ ɑ .12 | a ɑ .03 | ɑ ɔ .14 | a ɔ .3 | a ɛ .32 | ɔ o .07 | o u .25 | o ʊ .22 | ɔ ʊ .3 | e ɛ .08
  E e .02 | E ɛ .12 | E ɪ .25 | E i .35 | I a .25 | I ɑ .25 | I e .5 | O o .02 | O ɔ .1 | O ə .25 | O œ .2 | O u .3
  W a .22 | W ɑ .22 | W æ .25 | W o .35 | W O .3 | Y ɔ .2 | Y o .2 | E I .35 | Y I .35
  1 ɑ .12 | 1 a .15 | 1 ɔ .14 | 1 o .2 | 1 ʌ .2 | 1 æ .2 | 2 æ .1 | 2 ɛ .15 | 2 a .18 | 2 ʌ .15 | 2 ɑ .22 | 2 ə .25 | 2 e .28
  2 ɪ .28 | 3 o .1 | 3 ɔ .1 | 3 ʊ .22 | 3 u .28 | 3 ɑ .25 | 1 3 .15 | 1 2 .2`;
const near = new Map(PAIRS.split(/[|\n]/).filter((x) => x.trim()).flatMap((line) => {
  const [a, b, d] = line.trim().split(/ +/);
  return [[a + b, +d], [b + a, +d]];
}));

export const isVowel = (s) => s in VOWELS;
export const SOUNDS = [...Object.keys(VOWELS), ...Object.keys(CONSONANTS)];
const HISSING = 'szʃʒçCJTD';

/** 0 is the same sound, 1 has nothing in common. */
export function unlike(a, b) {
  if (a === b) return 0;
  if (near.has(a + b)) return near.get(a + b);
  if (isVowel(a) !== isVowel(b)) return 1;
  if (isVowel(a)) {
    const [h1, b1, r1] = VOWELS[a];
    const [h2, b2, r2] = VOWELS[b];
    return Math.min(0.8, 0.2 * Math.abs(h1 - h2) + 0.18 * Math.abs(b1 - b2) + 0.12 * Math.abs(r1 - r2));
  }
  const [p1, m1, v1] = CONSONANTS[a];
  const [p2, m2, v2] = CONSONANTS[b];
  return Math.min(0.95, 0.17 * Math.min(3, Math.abs(p1 - p2)) + (m1 === m2 ? 0 : MANNER[[m1, m2].sort().join(' ')] ?? 0.6)
    + 0.2 * Math.abs(v1 - v2) + (HISSING.includes(a) === HISSING.includes(b) ? 0 : 0.25));
}

// What people write after the main part of a sound because it moves or ends in the nose:
// "on" for French on, "ay-ee" for the vowel of day.
export const TAILS = { 1: 'nmŋɡ', 2: 'nmŋɡ', 3: 'nmŋɡ', E: 'iɪj', I: 'iɪj', Y: 'iɪj', O: 'uʊw', W: 'uʊw', ɚ: 'r', ɲ: 'j', ʎ: 'jl' };

const JOINED = [[/tʃ/g, 'C'], [/dʒ/g, 'J'], [/ts/g, 'T'], [/dz/g, 'D'], [/eɪ/g, 'E'], [/aɪ/g, 'I'],
  [/oʊ|əʊ/g, 'O'], [/aʊ/g, 'W'], [/ɔɪ|ɔø|ɔʏ/g, 'Y'], [/[ɑa]\p{M}/gu, '1'], [/[ɛœ]\p{M}/gu, '2'], [/ɔ\p{M}/gu, '3']];
const SAME = { ʁ: 'r', ʀ: 'r', ɹ: 'r', ɜ: 'ɚ', ᵻ: 'ɪ', ɒ: 'ɑ', β: 'b', ɣ: 'ɡ', ʝ: 'j', g: 'ɡ', ɨ: 'ɪ', ʋ: 'v', ɫ: 'l' };

/** A sound in the signs that dictionaries use. */
export const sign = (s) => ({ C: 'tʃ', J: 'dʒ', T: 'ts', D: 'dz', E: 'eɪ', I: 'aɪ', O: 'oʊ', W: 'aʊ', Y: 'ɔɪ', 1: 'ɑ̃', 2: 'ɛ̃', 3: 'ɔ̃' })[s] ?? s;

/** The machine's IPA as a string with one character for each sound. */
export function simple(ipa, code) {
  let s = ipa.replace(/\([\w-]+\)/g, '').normalize('NFD').replace(/c\p{M}/gu, 'ç').replace(/[_ˈˌːʲʰ -]/g, '');
  if (code === 'de') s = s.replace(/ɜ/g, 'ɐ');
  for (const [from, to] of JOINED) s = s.replace(from, to);
  if (code !== 'en') s = s.replace(/ɾ/g, 'r');
  if (code === 'es') s = s.replace(/ð/g, 'd');
  if (code === 'fr') s = s.replace(/y(?=[ieɛ])/g, 'ɥ').replace(/ɑ/g, 'a');
  return [...s].map((c) => SAME[c] ?? c).filter((c) => c in VOWELS || c in CONSONANTS)
    .filter((c, i, all) => c !== all[i - 1]).join('');
}
