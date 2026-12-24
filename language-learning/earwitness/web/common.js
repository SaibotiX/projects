// Shared by all pages: building elements, what the browser remembers, the engine, and sound.
import { ears } from './engine/ears.js';
import { tongues } from './engine/tongues.js';

export { ears, tongues };

/** h('p', { class: 'x', onclick }, 'text', child, …) */
export function h(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === undefined || value === false) continue;
    if (name.startsWith('on')) element.addEventListener(name.slice(2), value);
    else element.setAttribute(name, value === true ? '' : value);
  }
  element.append(...children.flat(9).filter((c) => c !== null && c !== undefined && c !== false && c !== ''));
  return element;
}

const KEY = 'earwitness';
const fresh = { tongue: 'fr', ear: 'en', kept: [], learnt: {}, lessons: {} };
export const memory = { ...fresh };
try { Object.assign(memory, JSON.parse(localStorage.getItem(KEY) ?? '{}')); } catch { /* A damaged notebook cannot be read; start a new one. */ }

/** Keeps what changed. False when the browser has no room or forbids it. */
export function remember(change) {
  Object.assign(memory, change);
  try { localStorage.setItem(KEY, JSON.stringify(memory)); return true; } catch { return false; }
}
export function forget() {
  localStorage.removeItem(KEY);
  Object.assign(memory, structuredClone(fresh));
}

export const pairName = () => memory.ear + '>' + memory.tongue;
export const learnt = () => memory.learnt[pairName()] ?? {};
export const lessons = () => memory.lessons[pairName()] ?? 0;
export function learntMore(table) {
  return remember({ learnt: { ...memory.learnt, [pairName()]: table }, lessons: { ...memory.lessons, [pairName()]: lessons() + 1 } });
}

const worker = new Worker(new URL('engine/worker.js', import.meta.url), { type: 'module' });
const waiting = new Map();
let last = 0;
worker.onmessage = ({ data }) => {
  const { resolve, reject } = waiting.get(data.id);
  waiting.delete(data.id);
  if (data.error) reject(new Error(data.error)); else resolve(data.old ? null : data.answer);
};
worker.onerror = () => { for (const { reject } of waiting.values()) reject(new Error('the engine did not start')); };
/** Asks the engine about the chosen language. Null when a newer question has overtaken this one. */
export function ask(what, ...args) {
  last += 1;
  const id = last;
  return new Promise((resolve, reject) => {
    waiting.set(id, { resolve, reject });
    worker.postMessage({ id, code: memory.tongue, ask: what, args });
  });
}

let context;
let playing;
export async function say(text, slow = false) {
  context ??= new AudioContext();
  const samples = await ask('say', text, slow);
  playing?.stop();
  const buffer = context.createBuffer(1, samples.length, 22050);
  buffer.getChannelData(0).set(Float32Array.from(samples, (s) => s / 32768));
  playing = context.createBufferSource();
  playing.buffer = buffer;
  playing.connect(context.destination);
  playing.start();
}

export const speaker = (text, label = '▶ Hear it', attributes = {}) => h('button', { type: 'button', class: 'small', 'aria-label': label + ': ' + text, ...attributes, onclick: () => say(text) }, label);

/** "They spoke French. I grew up with English." `changed` runs after a new choice. */
export function chooser(changed) {
  const pick = (label, options, field, other) => {
    const select = h('select', { 'aria-label': label, onchange: () => {
      const change = { [field]: select.value };
      if (memory[other] === select.value) change[other] = memory[field];
      remember(change);
      changed();
    } }, Object.entries(options).map(([code, { name }]) => h('option', { value: code, selected: code === memory[field] }, name)));
    return select;
  };
  return h('div', { class: 'who' }, 'They spoke', pick('The language they spoke', tongues, 'tongue', 'ear'),
    'and I grew up with', pick('The language I grew up with', ears, 'ear', 'tongue'));
}

export const failed = (error) => h('p', { class: 'note', role: 'alert' }, 'That did not work: ' + error.message + '. Load the page again; if it stays like this, start the program again.');

/** One column for each word: what was written, what it was, what it means. */
export function wordColumns(reading, wrong) {
  return h('ul', { class: 'words' }, reading.columns.map((c) => h('li', {},
    h('span', { class: 'mine' }, c.heard),
    h('span', { class: 'said' + (c.dropped ? ' dropped' : ''), lang: memory.tongue }, c.dropped ? '(' + c.text + ')' : c.text),
    c.dropped ? h('p', { class: 'gloss' }, 'Usually left out when speaking.')
      : c.meaning?.map((m) => h('p', { class: 'gloss' }, c.meaning.length > 1 ? h('b', {}, m.word + ' ') : '', m.gloss || (c.meaning.length > 1 ? '' : 'no entry'))),
    c.words.length && !c.dropped ? h('div', { class: 'acts' }, h('button', { type: 'button', class: 'plain', 'aria-label': 'Hear ' + c.text, onclick: () => say(c.text) }, 'hear'),
      wrong && h('button', { type: 'button', class: 'plain', 'aria-label': 'Not ' + c.text, onclick: () => wrong(c) }, 'not this')) : '')));
}
