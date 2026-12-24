// The engine beside the page, so that typing never waits for it. Nothing here leaves the browser.
import { openVoice } from '../voice.js';
import { answers } from './answers.js';
import { openTongue } from './tongue.js';

const get = async (path) => {
  const response = await fetch(new URL(path, import.meta.url));
  if (!response.ok) throw new Error('could not load ' + path);
  return response;
};
const voice = get('../voice/index.json').then((r) => r.json())
  .then((index) => openVoice(index, async (name) => new Uint8Array(await (await get('../voice/' + name)).arrayBuffer())));
const open = new Map();
const engine = (code) => {
  if (!open.has(code)) {
    open.set(code, Promise.all([voice, get('../data/' + code + '.bin.gz').then((r) => r.arrayBuffer())])
      .then(([v, bytes]) => answers(openTongue(code, new Uint8Array(bytes)), v)));
    open.get(code).catch(() => open.delete(code));
  }
  return open.get(code);
};

// While somebody types, only the newest question is worth an answer.
let newest = 0;
onmessage = async ({ data: { id, code, ask, args } }) => {
  if (ask === 'hear') newest = id;
  try {
    const e = await engine(code);
    await new Promise((resolve) => { setTimeout(resolve); });
    if (ask === 'hear' && id !== newest) { postMessage({ id, old: true }); return; }
    postMessage({ id, answer: ask === 'open' ? true : e[ask](...args) });
  } catch (error) {
    postMessage({ id, error: error.message });
  }
};
