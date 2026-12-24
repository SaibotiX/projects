// What every page shares: the worker, playing sound, names in addresses, small helpers.
import { READERS, SPEAKERS } from './engine/readers.js';

export { READERS, SPEAKERS };

export const $ = (selector, root = document) => root.querySelector(selector);

/** An element: make('p', { class: 'x', onclick: f }, 'text', child, ...). Text is never read as HTML. */
export function make(tag, traits = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(traits)) {
    if (value === undefined || value === false || value === null) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? '' : value);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

let worker;
let last = 0;
const waiting = new Map();
export function ask(op, question = {}) {
  if (!worker) {
    worker = new Worker('/engine/worker.js', { type: 'module' });
    worker.onmessage = ({ data }) => {
      const { done, fail } = waiting.get(data.id);
      waiting.delete(data.id);
      if (data.error) fail(new Error(data.error)); else done(data.answer);
    };
    worker.onerror = () => {
      for (const { fail } of waiting.values()) fail(new Error('The voices did not start. Load the page again.'));
      waiting.clear();
    };
  }
  return new Promise((done, fail) => {
    waiting.set(++last, { done, fail });
    worker.postMessage({ id: last, op, ask: question });
  });
}

let speaker;
export async function play(question) {
  speaker ??= new AudioContext();
  speaker.resume();
  const { samples, rate } = await ask('say', question);
  if (!samples.length) return;
  const sound = speaker.createBuffer(1, samples.length, rate);
  sound.getChannelData(0).set(Float32Array.from(samples, (s) => s / 32768));
  const source = speaker.createBufferSource();
  source.buffer = sound;
  source.connect(speaker.destination);
  source.start();
}

export const hear = (label, question, name) => make('button', { type: 'button', class: 'hear', 'aria-label': name ?? label, onclick: () => play(question).catch(tell) }, '▸ ', label);

const encoder = new TextEncoder();
export const toText = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
export const toBytes = (text) => Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));

/** A name is { n: as written, s: the language it is said in, w: how it sounds, l: in Latin letters }. */
export function cleanName(raw) {
  const short = (value) => (typeof value === 'string' ? value.normalize('NFC').replace(/[\p{C}<>]/gu, '').trim().slice(0, 60) : '');
  const name = { n: short(raw?.n), s: Object.hasOwn(SPEAKERS, raw?.s) ? raw.s : 'en' };
  for (const key of ['w', 'l']) if (short(raw?.[key])) name[key] = short(raw[key]);
  return name.n ? name : null;
}
export const nameToHash = (name) => '#' + toText(encoder.encode(JSON.stringify(name)));
export function hashToName(hash) {
  try { return cleanName(JSON.parse(new TextDecoder().decode(toBytes(hash.slice(1))))); } catch { return null; }
}

/** The reader's language of this browser, if it is one we know. */
export function myReader() {
  const kept = keep.get('mine');
  if (kept && READERS[kept]) return kept;
  for (const tag of navigator.languages ?? [navigator.language]) {
    const code = tag.toLowerCase().split('-')[0];
    if (READERS[code]) return code;
  }
  return 'en';
}

export const keep = {
  get(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; } },
};

export function choice(list, chosen, traits = {}) {
  const sorted = Object.entries(list).sort((a, b) => a[1].name.localeCompare(b[1].name));
  return make('select', traits, sorted.map(([code, { name }]) => make('option', { value: code, selected: code === chosen }, name)));
}

/** The big word on a sign, with the stressed syllable marked. */
export function lettering({ text, parts, beat }, reader) {
  const node = make('span', { class: 'lettering', lang: reader });
  if (beat < 0 || READERS[reader].apart) { node.append(text); return node; }
  const letters = [...text];
  let at = 0;
  parts.forEach((part, i) => {
    const piece = letters.slice(at, at += [...part].length).join('');
    node.append(i === beat ? make('u', {}, piece) : piece);
  });
  return node;
}

/** The spelling as the machine is to say it: a hyphen keeps English syllables apart. */
export const aloud = (sign) => (/\S-\S/.test(sign.text) ? sign.parts.join('-') : sign.parts.join(''));

export function verdict(off) {
  if (off < 0.05) return ['right', 'comes out right'];
  if (off < 0.1) return ['near', 'very close'];
  if (off < 0.16) return ['near', 'close'];
  return ['far', 'as near as their letters get'];
}

const LETTERS = {
  θ: 'th in think', ð: 'th in this', ʃ: 'sh', ʒ: 's in measure', x: 'ch in loch', χ: 'ch in loch', h: 'h', ɦ: 'h',
  ħ: 'a deep h', ŋ: 'ng in sing', ɲ: 'ny in canyon', ʁ: 'the French r', ʀ: 'the French r', r: 'a rolled r', ɾ: 'a tapped r',
  ɽ: 'a tapped r', ɹ: 'the English r', ř: 'the Czech ř', w: 'w', v: 'v', ʋ: 'a soft v', β: 'a soft b', b: 'b', p: 'p', t: 't', d: 'd', k: 'k', ɡ: 'g',
  q: 'a deep k', f: 'f', ɸ: 'a soft f', s: 's', z: 'z', ts: 'ts', dz: 'dz', tʃ: 'ch in church', dʒ: 'j in jam', tɕ: 'a soft ch',
  dʑ: 'a soft j', ɕ: 'a soft sh', ʑ: 'a soft zh', ʂ: 'sh', ʐ: 's in measure', tʂ: 'ch in church', dʐ: 'j in jam', m: 'm', n: 'n', ɳ: 'n', l: 'l',
  ɫ: 'l', ɭ: 'l', ʎ: 'lli in million', ɬ: 'the Welsh ll', j: 'y in yes', ʝ: 'y in yes', c: 'ky', ɟ: 'gy', ç: 'h in huge', ɣ: 'a soft g', ɰ: 'a soft g',
  N: 'the nasal end of French “bon”', ɴ: 'n', y: 'the French u', ʏ: 'the French u', ø: 'the German ö', œ: 'the German ö', ɵ: 'the German ö',
  ɨ: 'the Polish y', ʉ: 'the Swedish u', ɯ: 'the Turkish ı', i: 'ee', ɪ: 'i in sit', u: 'oo', ʊ: 'u in put', e: 'é in café', ɛ: 'e in bed',
  æ: 'a in cat', a: 'a in father', A: 'a in father', ɑ: 'a in father', ɐ: 'u in cup', ʌ: 'u in cup', ɒ: 'o in hot', o: 'o in go',
  ɔ: 'aw in law', ə: 'a in about', ɜ: 'u in fur',
};
const called = (sound) => '“' + (LETTERS[sound] ?? sound) + '”';
/** In plain words what this reader will still not say. */
export function stillMissing(list) {
  return list.slice(0, 3).map(({ wanted, got }) => (!got ? called(wanted) + ' is left out'
    : !wanted ? called(got) + ' is added' : called(wanted) + ' becomes ' + called(got))).join('; ');
}

export function tell(message) {
  const text = message instanceof Error ? message.message : message;
  const box = $('#tell') ?? document.body.appendChild(make('div', { id: 'tell', role: 'status' }));
  box.textContent = text;
  box.classList.add('up');
  clearTimeout(box.timer);
  box.timer = setTimeout(() => box.classList.remove('up'), 6000);
}

export async function copy(text, button) {
  try {
    await navigator.clipboard.writeText(text);
    const before = button.textContent;
    button.textContent = 'Copied';
    setTimeout(() => { button.textContent = before; }, 1500);
  } catch { tell('This browser does not let the page copy. Mark the text and copy it by hand.'); }
}

/** The four fields that say what a name is and how it sounds; calls `changed(name)`. */
export function nameFields(start, changed) {
  const written = make('input', { id: 'written', maxlength: 60, autocomplete: 'off', spellcheck: 'false', value: start?.n ?? '' });
  const home = choice(SPEAKERS, start?.s ?? myReader(), { id: 'home' });
  const sounds = make('input', { id: 'sounds', maxlength: 60, autocomplete: 'off', spellcheck: 'false', value: start?.w ?? '', placeholder: 'e.g. shi-VAWN' });
  const latin = make('input', { id: 'latin', maxlength: 60, autocomplete: 'off', spellcheck: 'false', value: start?.l ?? '', placeholder: 'as in your passport' });
  const mend = make('details', { open: Boolean(start?.w) }, make('summary', {}, 'It does not sound right'),
    make('p', {}, 'Write it the way it sounds, by the spelling rules of the language chosen above, and listen again, until it is you. Hyphens cut it into syllables; CAPITALS carry the weight.'),
    make('label', { for: 'sounds' }, 'It sounds like'), sounds);
  const passport = make('p', { class: 'field' }, make('label', { for: 'latin' }, 'In Latin letters'), latin);
  let timer;
  const now = () => cleanName({ n: written.value, s: home.value, w: sounds.value, l: latin.value });
  const update = () => {
    passport.hidden = !written.value || /^[\p{Script=Latin}\p{M}\s'’.-]*$/u.test(written.value);
    clearTimeout(timer);
    timer = setTimeout(() => changed(now()), 350);
  };
  for (const field of [written, home, sounds, latin]) field.addEventListener('input', update);
  passport.hidden = !start?.l;
  const node = make('div', { class: 'namefields' },
    make('p', { class: 'field wide' }, make('label', { for: 'written' }, 'My name is'), written),
    make('p', { class: 'field' }, make('label', { for: 'home' }, 'said as in'), home), passport,
    make('p', { class: 'listen' }, make('button', { type: 'button', class: 'hear', onclick: () => { const name = now(); if (name) play({ name }).catch(tell); } }, '▸ Hear it'),
      make('span', {}, ' a machine reads it: it should sound like you')), mend);
  return { node, now, set(name) {
    written.value = name.n; home.value = name.s; sounds.value = name.w ?? ''; latin.value = name.l ?? '';
    mend.open = Boolean(name.w); passport.hidden = !name.l; clearTimeout(timer); changed(now());
  } };
}
