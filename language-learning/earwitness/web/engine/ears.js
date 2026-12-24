// How people of five languages write down a sound they cannot spell. Each entry: letters, then what
// they may stand for, with a cost when it is not the first thing one thinks of. "-" is no sound.

const COMMON = `
b b | p p | t t | d d | k k | ck k | f f | v v | l l | m m | n n | r r | s s z:.4 | z z | w w v:.5 | h h -:.3 | q k | x ks ɡz:.8
g ɡ | c k s:.5 | j j ʒ:.5 J:.5 | y i j | a a | e e ɛ | i i | o o ɔ | u u | é e | è ɛ | ê ɛ | ë ə:.5 ɛ | à a | á a | â a | å o
í i | ì i | î i | ï i | ó o | ò ɔ | ô o | ú u | ù u | û u | ä ɛ | ö ø | ü y | ñ ɲ | ç s | ß s | ã 1 | õ 3 | œ œ
sh ʃ ʒ:.6 | zh ʒ | kh x | ph f | ts T | tz T | ng ŋ`;

const EARS = {
  en: { name: 'English', voice: 'en-us', rules: `
a æ ɑ ə:.5 E:.6 | ah ɑ | aa ɑ | ar ɑ ɑr:.2 | ay E ɛ:.3 I:.8 | ai E ɛ:.2 I:.4 | ae E ɛ I:.4 | ei E:.1 I:.3 i:.6 | ey E:.1 i:.4
e ɛ e:.2 i:.5 ə:.3 -:.7 | eh ɛ e:.2 | ee i | ea i ɛ:.5 | i ɪ i:.1 I:.6 | ih ɪ | ie i I:.4 | igh I | eye I | y j i:.1 I:.6 | iy i
o ɑ:.2 ɔ O | oh O ɔ:.2 | oe O:.2 ə:.8 | oa O | ow W:.2 O:.2 | ou u:.1 W:.3 | oo u ʊ:.1 | ooh u | u ʌ u:.2 ʊ:.1 ju:.6 ə:.3 | uh ə ʌ | ue u:.2
ew u:.1 ju:.3 | eu ø ju:.5 u:.6 | er ɚ ɚr:.1 E:.8 | ur ɚ ɚr:.1 ʌr:.4 | ir ɚ ɚr:.1 ɪr:.4 | eur ɚ ɚr:.1 | aw ɔ | au ɔ:.1 W:.3 O:.4 | or ɔ ɔr:.2 | ore ɔ ɔr:.2 | air ɛ ɛr:.1
oi Y wa:.7 | oy Y waj:.6 | wah wɑ | wa wɑ wæ | oir war | eau O | un ʌn 2:.5 | an æn 1:.5 | on ɔn 3:.4 | en ɛn 1:.6 | in ɪn 2:.6 | om ɔm 3:.4 | am æm 1:.6
c k s:.4 | ch C ʃ:.4 k:.7 x:.4 | j J ʒ:.1 j:.6 | g ɡ J:.8 ʒ:.9 | ge ʒ:.2 J ɡe:.7 | dge J | gh ɡ:.2 -:.6 | th θ ð t:.6 | wh w | ll l j:.9 | qu kw k:.4
ny ɲ | gn ɲ:.2 | ni nɪ ɲ:.7 | ly ʎ:.2 li | s s z:.3 | se s:.1 z:.3 sə:.5 | r r | rr r | tch C | si sɪ ʒ:1 | ti tɪ ʃ:1 | kn n:.4 | ts T:.1 | ds D | z z` },
  de: { name: 'German', voice: 'de', rules: `
a a | ah a | aa a | ä ɛ e:.2 | ae ɛ | äh ɛ | e e ɛ ə | eh e | ee e i:.6 | é e | i ɪ i | ie i | ih i | o o ɔ | oh o | oo o u:.4 | ö ø œ ə:.2 | öh ø | oe ø | u ʊ u | uh u | ou u:.2 O:.2
ü y ʏ | üh y | ue y | y y:.2 j i:.1 | ei I e:.8 | ai I ɛ:.6 | ay I E:.4 | ey I E:.3 | au W o:.7 | eu Y ø:.4 | äu Y | oi Y wa:.6 | oa wa oa | oah wa | ui ui wi ɥi
er ɐ er ɛr:.1 | ör œ œr | ar ar a:.2 | j j ʒ:.4 J:.4 | sch ʃ ʒ:.2 | sh ʃ ʒ:.3 | ch ç x ʃ:.5 k:.8 | tsch C J:.2 | dsch J | dj J | s z s | ss s | ß s | z T z:.4 s:.8 | tz T | ts T
c k T:.5 s:.5 | v f v:.1 | w v w:.1 | ph f | f f v:.6 | qu kv k:.6 | th t θ:.2 ð:.3 | dh ð | h h -:.2 | ng ŋ | nj ɲ | gn ɲ:.3 ɡn | lj ʎ | st st ʃt:.2 | sp sp ʃp:.2 | r r
ong 3 ɔŋ | on ɔn 3:.3 | an an 1:.5 | ang 1 aŋ | en en ən ɛn 1:.7 | ön œn 2:.5 | äng 2 ɛŋ | än ɛn 2:.4 | öng 2 | ju ju | g ɡ ʒ:.8 J:.8` },
  fr: { name: 'French', voice: 'fr', rules: `
a a | e ə ɛ:.2 e:.3 -:.6 | é e | ai ɛ e:.1 I:.4 | aï I | ay E I:.3 | ei ɛ E:.2 | er e ɚ:.4 er:.3 | ez e | et e:.2 ɛ | i i | ille ij i:.5 | il il ij:.6 | o o ɔ | au o W:.5 | eau o | ao W | aou W | u y ʌ:.7 u:.5 | ou u ʊ
eu ø œ | eur œr ɚ:.1 | oe ø | oi wa Y:.5 | oï Y | oy Y waj | ui ɥi | y i j | w w | an 1 an | am 1 am | en 1 ɛn | em 1 ɛm | on 3 ɔn | om 3 ɔm | in 2 in:.1 | ain 2 | ein 2 | un 2 yn | ine in | ane an | one ɔn
ch ʃ x:.7 k:.8 | sh ʃ | tch C | j ʒ J:.2 | ge ʒ ɡe:.6 | g ɡ ʒ:.6 | gu ɡ ɡy | dj J | gn ɲ | qu k kw:.5 | c k s:.4 | s s z:.2 | ss s | z z ð:.3 | th t θ:.2 | h - h | x ks ɡz | ll l j:.6 | t t -:.8 | dz D` },
  es: { name: 'Spanish', voice: 'es', rules: `
a a | e e ɛ | i i ɪ | o o ɔ | u u ʊ | ai I | ay I | ei E | ey E | oi Y | oy Y | au W | ou O | eu eu ø:.3 | ue we | ua wa | ui wi | ie je | ia ja | hu w | gu ɡ ɡw:.4 | gü ɡw
b b v:.1 | v b v:.1 | c k θ:.4 s:.3 | ch C ʃ:.2 J:.3 | sh ʃ ʒ:.2 | j x h:.1 ʒ:.6 J:.5 | g ɡ x:.6 | h - h:.4 | ll ʎ j ʒ:.3 J:.3 | y j i J:.3 ʒ:.3 | qu k | s s z:.2 ʃ:.7 | z θ s:.2 z:.3 | x ks s:.6 | w w | d d ð | t t θ:.7 | n n ŋ:.3 | un 2:.3 un | on on 3:.4 | an an 1:.4 | en en 2:.5 1:.6` },
  it: { name: 'Italian', voice: 'it', rules: `
a a | e e ɛ | i i ɪ | o o ɔ | u u ʊ | ai I | ei E | oi Y | au W | ou O | eu eu ø:.2 | ua wa | ui wi | uo wo | ia ja | ie je | iu ju
c k C:.4 | ci C Ci | ce Ce | cia Ca | cio Co | ciu Cu | ch k ʃ:.8 | cch k | g ɡ J:.4 | gi J Ji | ge Je | gia Ja | gio Jo | giu Ju | gh ɡ | gn ɲ | gli ʎ ʎi | gl ɡl ʎ:.5 | sc sk ʃ:.4 | sci ʃ ʃi | sce ʃe | scia ʃa | scio ʃo | sciu ʃu | sch sk | s s z | z T D | zz T D | h - h:.4 | j j ʒ:.3 J:.3 | qu kw | f f θ:.7 | t t θ:.4 | d d ð:.2 | w w v:.4 | un 2:.3 un | on on 3:.4 | an an 1:.4 | en en 1:.6 2:.5` },
};

const strip = (s) => s.normalize('NFD').replace(/\p{M}/gu, '');

function parse(text, into = new Map()) {
  for (const entry of text.split(/[|\n]/)) {
    const [letters, ...ways] = entry.trim().split(/ +/);
    if (!letters) continue;
    into.set(letters, ways.map((way) => {
      const [sounds, cost] = way.split(':');
      return { sounds: sounds === '-' ? '' : sounds, cost: 3 * (cost ? +cost : 0) };
    }));
  }
  return into;
}

export const ears = Object.fromEntries(Object.entries(EARS).map(([code, { name, voice, rules }]) => [code,
  { name, voice, rules: parse(rules, parse(COMMON)) }]));

/**
 * All ways to read what was written, as a graph. Points are numbers, 0 is the start; every step goes
 * to a point of higher `order`. A step has one sound, or '' for none, '?' for one unclear sound, ' '
 * for a space, '…' for a stretch that was not heard. `letters` is the spelling it comes from.
 * `readWord(word)` may give the sounds of a word of the listener's own language, or ''.
 */
export function lattice(text, ear, readWord = () => '') {
  const { rules } = ears[ear];
  const written = text.toLowerCase().normalize('NFC').replace(/\.{2,}|_+/g, '…').replace(/[’'´`"„“”.,;:!()\d]/g, '')
    .replace(/[-\s]+/g, ' ').replace(/ ?…[… ]*/g, '…').trim();
  const order = Array.from(written, (_, i) => i).concat(written.length);
  const steps = [];
  const add = (from, to, sounds, cost, letters) => {
    let at = from;
    const list = sounds.length ? [...sounds] : [''];
    list.forEach((sound, i) => {
      const next = i === list.length - 1 ? to : order.push(order[from] + (order[to] - order[from]) * (i + 1) / list.length) - 1;
      steps.push({ from: at, to: next, sound, cost: i ? 0 : cost, letters });
      at = next;
    });
  };
  for (let i = 0; i < written.length; i++) {
    const c = written[i];
    if (c === ' ' || c === '…' || c === '?' || c === '*') {
      steps.push({ from: i, to: i + 1, sound: c === '*' ? '?' : c, cost: 0, letters: c });
      continue;
    }
    for (let n = 1; n <= 5 && i + n <= written.length; n++) {
      const piece = written.slice(i, i + n);
      for (const { sounds, cost } of rules.get(piece) ?? []) add(i, i + n, sounds, cost, piece);
    }
    if (!rules.has(c)) {
      for (const { sounds, cost } of rules.get(strip(c)) ?? [{ sounds: '', cost: 0 }]) add(i, i + 1, sounds, cost, strip(c));
    }
    // A doubled letter is one sound.
    if (c === written[i + 1]) steps.push({ from: i, to: i + 1, sound: '', cost: 0, letters: '' });
  }
  for (const { 0: word, index } of written.matchAll(/\p{L}+/gu)) {
    // A word of the listener's own language is learnt sound by sound, not by its letters.
    const before = steps.length;
    const sounds = readWord(word);
    if (sounds) add(index, index + word.length, sounds, 0.8, '');
    for (let k = before; k < steps.length; k++) steps[k].letters = '=' + steps[k].sound;
  }
  return { written, order, steps, end: written.length };
}
