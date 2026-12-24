// What each word means, in a few English words, from the English Wiktionary as extracted by kaikki.org.
import { createReadStream } from 'node:fs';
import { createInterface } from 'node:readline';
import { createGunzip } from 'node:zlib';
import { meanings, verbs } from './meanings.mjs';

const NAMES = { fr: 'French', de: 'German', it: 'Italian', es: 'Spanish', en: 'English' };
const list = (text) => new Set(text.split(' '));
// Words that announce a verb, and words that announce a noun or an adjective. What stands before a word tells whether
// "porte" is mostly the door or mostly "carries".
const BEFORE_VERB = {
  fr: list("je j' tu il elle on nous vous ils elles qui ne n' me m' te t' se s' y en ça a ai as avons avez ont avait avais avaient"),
  de: list('ich du er sie es wir ihr man'),
  it: list('io tu lui lei noi voi loro chi non mi ti si ci vi ne lo che ho hai ha abbiamo avete hanno aveva avevo'),
  es: list('yo tú él ella usted nosotros ustedes ellos ellas quien no me te se nos lo le he has ha hemos han había'),
};
const BEFORE_OTHER = {
  fr: list("le la l' les un une des du de d' au aux ce cet cette ces mon ma mes ton ta tes son sa ses notre votre leur nos vos leurs quel quelle en à par sur sans chaque aucun aucune petite grande bonne belle première dernière suis es est sommes êtes sont était très trop si bien plus"),
  de: list('der die das den dem des ein eine einen einem einer eines kein keine keinen mein meine meinen meiner dein deine sein seine seinen ihr ihre ihren unser unsere im am zum zur vom ins beim mit ohne bin bist ist sind war sehr so zu'),
  it: list("il lo la l' i gli le un uno una un' di del dello della dell' dei degli delle al allo alla all' ai agli alle dal dalla dall' nel nella nell' nelle sul sulla sull' questo questa quel quella mio mia tuo tua suo sua nostra vostra a in con per da ogni nessuna nessun sono sei è siamo siete era molto così troppo più"),
  es: list('el la los las un una unos unas del al mi mis tu tus su sus este esta estos estas ese esa aquel aquella de en a con por para sin cada ningún ninguna nuestra nuestro mucha mucho soy eres es somos son está estoy estás están era muy tan más'),
};

const VERB = { fr: /(er|ir|re)$/, de: /n$/, it: /(r|re|rsi)$/, es: /(r|rse)$/ };

function short(s) {
  let bare = s;
  for (let last = ''; last !== bare;) { last = bare; bare = bare.replace(/\([^()]*\)/g, ''); }
  const t = bare.replace(/[()]/g, '').replace(/\s+/g, ' ').replace(/ (?=[;,.])/g, '').trim().replace(/[.;:,]$/, '');
  return t.length > 60 ? t.slice(0, 58).replace(/\s\S*$/, '') + '…' : t;
}

async function* entries(folder, code) {
  const file = createReadStream(folder + '/kaikki.org-dictionary-' + NAMES[code] + '.jsonl.gz').pipe(createGunzip());
  for await (const line of createInterface({ input: file })) {
    const entry = JSON.parse(line);
    const key = entry.word.toLowerCase();
    // CE the abbreviation says nothing about ce the word. German nouns are written large and stay.
    if (entry.word !== key && (code !== 'de' || entry.pos !== 'noun') && entry.pos !== 'name') continue;
    if (/^(abbrev|initialism|letter|prefix|suffix|combining_form|character|symbol)$/.test(entry.pos)) continue;
    yield { key, entry };
  }
}

/** English words get meanings for each reader: "de:Haus;fr:maison". */
async function fromEnglish(folder, vocabulary, readers) {
  const wanted = new Set(vocabulary);
  const abroad = new Map();
  const base = new Map();
  for await (const { key, entry } of entries(folder, 'en')) {
    if (!wanted.has(key)) continue;
    const own = abroad.get(key) ?? abroad.set(key, {}).get(key);
    for (const t of [...(entry.translations ?? []), ...(entry.senses ?? []).flatMap((s) => s.translations ?? [])]) {
      const reader = t.lang_code ?? t.code;
      if (!t.word || reader === 'en' || !readers.includes(reader)) continue;
      own[reader] ??= [];
      if (own[reader].length < 3 && !own[reader].includes(t.word)) own[reader].push(t.word);
    }
    for (const sense of entry.senses ?? []) {
      const form = sense.form_of?.[0]?.word ?? sense.alt_of?.[0]?.word;
      if (form && !base.has(key)) base.set(key, form.toLowerCase());
    }
  }
  const of = (w) => Object.entries(abroad.get(w) ?? {}).map(([reader, words]) => [reader, words.join(', ')]);
  return (plain) => {
    const found = of(plain).length ? of(plain) : of(base.get(plain)).map(([reader, text]) => [reader, base.get(plain) + ': ' + text]);
    return found.map(([reader, text]) => reader + ':' + text.replace(/;/g, ',')).join(';');
  };
}

/**
 * Resolves to a function from a word to its meaning. `before(word)` gives the words that stand before it
 * in the sentences, as [[word, times]].
 */
export async function openDictionary(folder, code, vocabulary, readers, before) {
  const byHand = meanings[code];
  const plainly = (word) => word.replace(/^-/, '');
  if (code === 'en') {
    const abroad = await fromEnglish(folder, vocabulary, readers);
    return (word) => byHand[plainly(word)] ?? abroad(plainly(word));
  }
  const wanted = new Set(vocabulary.map(plainly));
  const senses = new Map(); // word: [{ pos, text }]
  const forms = new Map(); // word: [{ pos, root }]
  for await (const { key, entry: { pos, senses: all } } of entries(folder, code)) {
    const own = senses.get(key) ?? senses.set(key, []).get(key);
    if (pos === 'name' && own.length) continue;
    for (const sense of all ?? []) {
      const shown = sense.form_of?.[0]?.word ?? sense.alt_of?.[0]?.word;
      const form = shown?.toLowerCase();
      if (form) {
        if (form === key) continue;
        const known = forms.get(key) ?? forms.set(key, []).get(key);
        // "attendre" was once a spelling of entendre. That is told only if nothing better is known.
        if (!known.some((f) => f.pos === pos && f.root === form)) known.push({ pos, root: form, shown, plural: Boolean(sense.tags?.includes('plural')), other: !sense.form_of });
        continue;
      }
      const text = short(sense.glosses?.[sense.glosses.length - 1] ?? '');
      if (!text || /^(misspelling|obsolete|abbreviation|ungrammatical|the name of the|as an expression)|spelling of |-person |indicative of|subjunctive of/i.test(text)) continue;
      const odd = Boolean(sense.tags?.some((t) => /^(vulgar|slang|obsolete|archaic)$/.test(t)));
      if (own.filter((s) => s.pos === pos && s.odd === odd).length < 2 && !own.some((s) => s.text === text)) own.push({ pos, text, odd });
    }
  }
  // An old or coarse meaning is told only where there is no other.
  for (const [word, own] of senses) if (own.some((s) => s.odd) && own.some((s) => !s.odd)) senses.set(word, own.filter((s) => !s.odd));
  const rank = new Map(vocabulary.map((w, i) => [plainly(w), i]));
  const often = (w) => rank.get(w) ?? vocabulary.length;
  const texts = (found) => found.slice(0, 2).map((s) => s.text).join('; ');
  const ofRoot = ({ pos, root }) => {
    if (pos === 'verb' && verbs[code][root]) return verbs[code][root];
    const all = senses.get(root) ?? [];
    const same = all.filter((s) => s.pos === pos);
    return texts(same.length ? same : all);
  };
  const mostlyVerb = (plain) => {
    // "stellen" is a verb itself before it is "would stand".
    if (VERB[code].test(plain) && senses.get(plain).some((s) => s.pos === 'verb')) return false;
    // Small words, such as French "entre" and "puis", are far more frequent than the verb behind them.
    if (senses.get(plain).some((s) => /^(adv|prep|conj|pron|det|num)$/.test(s.pos))) return false;
    let verb = 0;
    let noun = 0;
    for (const [w, times] of before(plain)) {
      if (BEFORE_VERB[code].has(w)) verb += times;
      if (BEFORE_OTHER[code].has(w)) noun += times;
    }
    return verb > noun;
  };
  /** The likeliest root: podemos is poder, not podar. "vue" leads through "vu" to voir. */
  const rootOf = (known, pos) => {
    const [best] = known.filter((f) => (f.pos === 'verb') === (pos === 'verb')).map((f) => {
      const further = pos === 'verb' && !VERB[code].test(f.root) && (forms.get(f.root) ?? []).find((g) => g.pos === 'verb' && g.root !== f.root);
      const root = further ? { ...f, ...further } : f;
      return { ...root, text: ofRoot(root) };
    }).filter((f) => f.text).sort((a, b) => often(a.root) - often(b.root));
    return best;
  };
  const look = (plain) => {
    const all = senses.get(plain) ?? [];
    const every = forms.get(plain) ?? [];
    const known = every.filter((f) => !f.other || (!all.length && every.every((g) => g.other)));
    const verb = rootOf(known, 'verb');
    const verbFirst = Boolean(verb) && mostlyVerb(plain);
    // "vado" is "I go"; that it could be a rare form of guado, a ford, helps nobody.
    const form = rootOf(verbFirst ? known.filter((f) => often(f.root) < 3000) : known, 'other');
    const own = verbs[code][plain] ?? texts(all.filter((s) => s.pos !== 'name' || (!verb && !form) || (!verbFirst && !/surname|given name/.test(s.text))));
    const tell = (f) => f && f.shown + ': ' + f.text;
    // Tage are days and bonne is good, before either is the rarer thing with an entry of its own. But
    // Reise is a journey, not grains of rice: the more frequent of the two spellings decides.
    const rest = form && (form.plural || form.pos === 'adj') && often(form.root) < often(plain) ? [tell(form), own] : [own, tell(form)];
    const parts = (verbFirst ? [tell(verb), ...rest] : [...rest, tell(verb)]).filter(Boolean);
    return { text: parts.join('; or '), both: Boolean(verb) && parts.length > 1 };
  };
  const meaning = (word) => byHand[plainly(word)] ?? look(plainly(word)).text;
  /** The words that are both a word of their own and a form of a verb, for checking by eye. */
  meaning.double = () => vocabulary.filter((w) => !byHand[plainly(w)] && look(plainly(w)).both);
  return meaning;
}
