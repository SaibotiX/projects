// Sounds as numbers: how far apart two sounds, or two spoken names, are to a listener.
// The weights are a judgement, not a measurement; tests pin the order they must give.

// symbol: [height 0 close .. 3 open, 0 front .. 2 back, rounded]
const VOWELS = {
  i: [0, 0, 0], y: [0, 0, 1], ɨ: [0, 1, 0], ᵻ: [0.5, 0.8, 0], ʉ: [0, 1, 1], ɯ: [0, 2, 0], u: [0, 2, 1],
  ɪ: [0.35, 0.2, 0], ʏ: [0.35, 0.3, 1], ʊ: [0.35, 1.8, 1],
  e: [1, 0, 0], ø: [1, 0, 1], ɵ: [1, 1, 1], ɤ: [1, 2, 0], o: [1, 2, 1],
  ə: [1.5, 1, 0], ɚ: [1.5, 1, 0], ɜ: [1.8, 1, 0],
  ɛ: [2, 0, 0], œ: [2, 0, 1], ʌ: [2.2, 1.6, 0], ɔ: [2, 2, 1],
  æ: [2.5, 0, 0], ɐ: [2.6, 1, 0], a: [3, 0.8, 0], A: [3, 1.4, 0], ɑ: [3, 1.8, 0], ɒ: [2.8, 2, 1],
};

// symbol: [place 0 lips .. 7 throat, manner, voiced]
const CONSONANTS = {
  p: [0, 'stop', 0], b: [0, 'stop', 1], ɓ: [0, 'stop', 1], m: [0, 'nasal', 1], ɸ: [0.2, 'fric', 0],
  β: [0.2, 'fric', 1], f: [0.5, 'fric', 0], v: [0.5, 'fric', 1], ʋ: [0.5, 'glide', 1], w: [0.8, 'glide', 1],
  θ: [1.5, 'fric', 0], ð: [1.5, 'fric', 1], t: [2, 'stop', 0], d: [2, 'stop', 1], ɗ: [2, 'stop', 1],
  s: [2, 'fric', 0], z: [2, 'fric', 1], n: [2, 'nasal', 1], l: [2, 'side', 1], ɫ: [2.2, 'side', 1],
  ɬ: [2, 'side', 0], ř: [2.6, 'rz', 1], r: [2, 'r', 1], ɾ: [2, 'r', 1], ɹ: [2.3, 'r', 1], ɽ: [2.5, 'r', 1], ɻ: [2.6, 'r', 1],
  ʁ: [5.6, 'r', 1], ʀ: [5.6, 'r', 1], ʃ: [3, 'fric', 0], ʒ: [3, 'fric', 1], ʂ: [3.1, 'fric', 0],
  ʐ: [3.1, 'fric', 1], ɕ: [3.4, 'fric', 0], ʑ: [3.4, 'fric', 1], ʈ: [2.6, 'stop', 0], ɖ: [2.6, 'stop', 1],
  ɳ: [2.6, 'nasal', 1], ɭ: [2.4, 'side', 1], c: [4, 'stop', 0], ɟ: [4, 'stop', 1], ç: [4, 'fric', 0],
  ʝ: [4, 'fric', 1], j: [4, 'glide', 1], ɲ: [4, 'nasal', 1], ʎ: [4, 'side', 1], k: [5, 'stop', 0],
  ɡ: [5, 'stop', 1], x: [5, 'fric', 0], ɣ: [5, 'fric', 1], ɰ: [5, 'glide', 1],
  ŋ: [5, 'nasal', 1], ɴ: [5.4, 'nasal', 1], q: [5.6, 'stop', 0], χ: [5.6, 'fric', 0],
  ħ: [6.3, 'fric', 0], ʕ: [6.3, 'fric', 1], h: [7, 'fric', 0], ɦ: [7, 'fric', 1],
  // The end of a nasal vowel, as in French "bon": some nose, no tongue.
  N: [4, 'nasal', 1],
};
const HISS = { s: 'ts', z: 'dz', ʃ: 'tʃ', ʒ: 'dʒ', ɕ: 'tɕ', ʑ: 'dʑ', ʂ: 'tʂ', ʐ: 'dʐ' };
for (const [hiss, whole] of Object.entries(HISS)) {
  const [place, , voiced] = CONSONANTS[hiss];
  CONSONANTS[whole] = [place, 'affr', voiced];
}

const MANNER = {
  'affr fric': 0.3, 'r rz': 0.3, 'fric rz': 0.1, 'affr stop': 0.3, 'fric stop': 0.35, 'fric glide': 0.3, 'glide side': 0.35,
  'glide r': 0.4, 'r side': 0.35, 'fric r': 0.4, 'nasal stop': 0.45, 'glide stop': 0.45,
};
// Pairs that ears treat as closer, or further, than their place in the mouth says.
const PAIRS = new Map(Object.entries({
  'v ʋ': 0.04, 'v w': 0.3, 'ʋ w': 0.2, 'b β': 0.1, 'v β': 0.12, 'x χ': 0.03, 'h x': 0.18, 'h χ': 0.2,
  'h ħ': 0.08, 'h ɦ': 0.04, 'x ħ': 0.15, 'ç x': 0.15, 'ç ʃ': 0.25, 'ç ɕ': 0.15, 'h ç': 0.25, 'ɡ ɣ': 0.12,
  'ɡ ɰ': 0.12, 'j ʝ': 0.06, 'dʒ ʝ': 0.25, 'd ð': 0.3, 'z ð': 0.35, 's θ': 0.35, 't θ': 0.35, 'f θ': 0.35, 'v ð': 0.3,
  'n ɲ': 0.3, 'n ŋ': 0.25, 'm n': 0.3, 'j ɲ': 0.4, 'ŋ ɲ': 0.4, 'l ɫ': 0.05, 'l ʎ': 0.2, 'j ʎ': 0.25, 'ʃ ʂ': 0.05,
  'ʃ ɕ': 0.07, 'ʂ ɕ': 0.1, 'ʒ ʐ': 0.05, 'ʒ ʑ': 0.07, 'tʃ tɕ': 0.07, 'tʃ tʂ': 0.05, 'dʒ dʑ': 0.07,
  'dʒ dʐ': 0.05, 'c k': 0.2, 'c tʃ': 0.25, 'c tɕ': 0.2, 'ɟ ɡ': 0.2, 'dʒ ɟ': 0.22, 'dʑ ɟ': 0.2, 's ʃ': 0.35,
  'z ʒ': 0.35, 's ts': 0.35, 'z dz': 0.2, 'ʒ dʒ': 0.15, 'ʃ tʃ': 0.3, 'ts tʃ': 0.35, 'k q': 0.1, 'ʁ ɣ': 0.12,
  'ʁ x': 0.25, 'ɾ d': 0.3, 'ɬ ʃ': 0.35, 'N n': 0.12, 'N ŋ': 0.06, 'N m': 0.15, 'l ɭ': 0.05, 't ʈ': 0.05,
  'd ɖ': 0.05, 'w β': 0.15, 'ʋ β': 0.08, 'b v': 0.2, 'n ɴ': 0.05, 'ŋ ɴ': 0.05, 'm ɴ': 0.1, 'N ɴ': 0.04,
}).flatMap(([pair, value]) => [[pair, value], [pair.split(' ').reverse().join(' '), value]]));

const HISSING = /[szʃʒɕʑʂʐ]/;
const TILDE = 0x303;
const TIE = 0x361;
const RAISED = 0x31d;

/** Splits the machine's IPA into sounds: [{ s, long, soft, stress }]. Unknown marks are dropped. */
export function sounds(ipa) {
  const out = [];
  let stress = 0;
  for (const token of ipa.replace(/\([\w-]+\)/g, '').split(/[_ ]+/)) {
    // Decomposed, so that a nasal vowel is a vowel and a tilde; ç alone stays one letter.
    const letters = [...token.normalize('NFD').replace(/c\u{327}/gu, 'ç').replace(/ř/gu, 'ř')].filter((c) => c.codePointAt(0) !== TIE);
    letters.forEach((c) => {
      const last = out[out.length - 1];
      if (c === 'ˈ') stress = 2;
      else if (c === 'ˌ') stress = 1;
      else if (c === 'ː' && last) last.long = true;
      else if (c === 'ʲ' && last) last.soft = true;
      else if (c.codePointAt(0) === RAISED && last?.s === 'r') last.s = 'ř';
      else if (c.codePointAt(0) === TILDE || c === '~') out.push({ s: 'N', stress: 0 });
      else if (HISS[c] && last && (last.s === 't' || last.s === 'd')) last.s = HISS[c];
      else if (VOWELS[c]) { out.push({ s: c, stress }); stress = 0; }
      else if (CONSONANTS[c]) out.push({ s: c, stress: 0 });
    });
  }
  // A doubled consonant or vowel is one sound held longer; after "sh" and its kin a y is not heard.
  const kept = out.filter((sound, i) => {
    const before = out[i - 1];
    if (before && sound.s === 'j' && /[ʃʒɕʑ]/.test(before.s)) return false;
    // "ny" and "ly" are how many languages write one sound: canyon, million.
    if (before && sound.s === 'j' && (before.s === 'n' || before.s === 'l')) { before.s = before.s === 'n' ? 'ɲ' : 'ʎ'; return false; }
    if (!before || before.s !== sound.s) return true;
    if (isVowel(sound)) { before.long = true; before.stress = Math.max(before.stress, sound.stress); }
    return false;
  });
  for (const sound of kept) sound.id = number(sound);
  return kept;
}

export const isVowel = (sound) => sound.s in VOWELS;

// A short vowel beside another is almost the glide next to it: "Kasia" is Ka-sya.
const GLIDES = {
  'i j': 1, 'ɪ j': 1, 'u w': 1, 'ʊ w': 1, 'y j': 1.5, 'o w': 2, 'ʉ w': 1.5, 'e j': 2, 'ɨ j': 1.5, 'u ʋ': 2, 'u v': 2.5,
};

function plain(a, b) {
  if (a === b) return 0;
  const key = a + ' ' + b;
  let cost;
  if (a in VOWELS && b in VOWELS) {
    const [h1, b1, r1] = VOWELS[a];
    const [h2, b2, r2] = VOWELS[b];
    cost = 0.15 * Math.abs(h1 - h2) + 0.13 * Math.abs(b1 - b2) + 0.12 * Math.abs(r1 - r2);
    if (a === 'ə' || b === 'ə') cost *= a === 'ʌ' || b === 'ʌ' ? 0.25 : 0.75;
    cost = Math.min(cost, 0.65);
  } else if (a in VOWELS || b in VOWELS) {
    const glide = GLIDES[key] ?? GLIDES[b + ' ' + a];
    cost = glide ? 0.12 * glide : 1;
  } else if (PAIRS.has(key)) {
    cost = PAIRS.get(key);
  } else {
    const [p1, m1, v1] = CONSONANTS[a];
    const [p2, m2, v2] = CONSONANTS[b];
    if (m1 === 'r' && m2 === 'r') cost = 0.08;
    else {
      const manner = m1 === m2 ? 0 : MANNER[[m1, m2].sort().join(' ')] ?? 0.6;
      cost = Math.min(0.9, 0.16 * Math.min(3, Math.abs(p1 - p2)) + manner + (v1 === v2 ? 0 : 0.22)
        + (HISSING.test(a) === HISSING.test(b) ? 0 : 0.25));
    }
  }
  return cost;
}

// Every distinct sound gets a number, so that a distance is worked out once and then looked up.
const known = [];
const numbers = new Map();
const LIMIT = 512;
const table = new Float64Array(LIMIT * LIMIT).fill(-1);

function number(sound) {
  const key = sound.s + (sound.long ? 'ː' : '') + (sound.soft ? 'ʲ' : '');
  if (!numbers.has(key)) numbers.set(key, known.push(sound) - 1);
  return numbers.get(key);
}

export function unlike(a, b) {
  const at = a.id * LIMIT + b.id;
  if (table[at] < 0) {
    table[at] = plain(a.s, b.s) + (!a.long !== !b.long && isVowel(a) ? 0.03 : 0) + (!a.soft !== !b.soft ? 0.05 : 0);
  }
  return table[at];
}

/** What it costs to leave a sound out, or to add one. */
export function missing(sound) {
  if (sound.s === 'ə' || sound.s === 'ɯ') return 0.25;
  if (isVowel(sound)) return 0.55;
  if (sound.s === 'N' || sound.s === 'h' || sound.s === 'ɦ') return 0.3;
  return sound.s === 'j' || sound.s === 'w' ? 0.35 : 0.6;
}

/** Total distance of two sound lists, or with `wantPairs` the pairs of the best alignment. */
export function compare(a, b, wantPairs = false) {
  const width = b.length + 1;
  const cost = new Float64Array((a.length + 1) * width);
  for (let j = 1; j < width; j++) cost[j] = cost[j - 1] + missing(b[j - 1]);
  for (let i = 1; i <= a.length; i++) {
    const row = i * width;
    const drop = missing(a[i - 1]);
    cost[row] = cost[row - width] + drop;
    for (let j = 1; j < width; j++) {
      cost[row + j] = Math.min(cost[row - width + j - 1] + unlike(a[i - 1], b[j - 1]),
        cost[row - width + j] + drop, cost[row + j - 1] + missing(b[j - 1]));
    }
  }
  if (!wantPairs) return cost[cost.length - 1];
  const pairs = [];
  let i = a.length;
  let j = b.length;
  while (i || j) {
    const here = cost[i * width + j];
    const from = (x) => Math.abs(here - x) < 1e-9;
    if (i && j && from(cost[(i - 1) * width + j - 1] + unlike(a[i - 1], b[j - 1]))) pairs.push([a[--i], b[--j]]);
    else if (i && from(cost[(i - 1) * width + j] + missing(a[i - 1]))) pairs.push([a[--i], null]);
    else pairs.push([null, b[--j]]);
  }
  return pairs.reverse();
}

/** Which vowel, counted from the end, carries the stress; 0 when none is marked. */
export function stressed(list) {
  const vowels = list.filter(isVowel);
  const at = vowels.findIndex((v) => v.stress === 2);
  return at < 0 ? 0 : vowels.length - at;
}

/** Distance per sound: 0 is the same; above 0.3 it is another name. */
export function apart(a, b) {
  const stress = stressed(a) && stressed(b) && stressed(a) !== stressed(b) ? 0.12 : 0;
  return (compare(a, b) + stress) / Math.max(a.length, b.length, 1);
}
