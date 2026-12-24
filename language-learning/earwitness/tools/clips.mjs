// Fetches recordings for "Real voices" from Tatoeba: only free licences, only short sentences whose
// words and translation are known. Run it again after
// an interruption; what is there is not fetched twice. Usage: node tools/clips.mjs <folder with downloads>
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createInterface } from 'node:readline';
import { gunzipSync } from 'node:zlib';
import { tokens, unpack } from '../web/engine/words.js';

const [, , folder] = process.argv;
const MOST = 30;
const web = new URL('../web/', import.meta.url);
mkdirSync(new URL('clips/', web), { recursive: true });
const all = {};
for (const [code, three] of Object.entries({ fr: 'fra', de: 'deu', it: 'ita', es: 'spa', en: 'eng' })) {
  const { sentences } = unpack(new Uint8Array(gunzipSync(readFileSync(new URL('data/' + code + '.bin.gz', web)))));
  const known = new Map(sentences.split('\n').map((line) => { const [id, text, en, de, fr, it, es] = line.split('\t'); return [id, { id, text, en, de, fr, it, es }]; }));
  const child = spawn('bzcat', [folder + '/' + three + '_sentences_with_audio.tsv.bz2']);
  const found = new Map();
  for await (const line of createInterface({ input: child.stdout })) {
    const [id, audio, by, licence] = line.split('\t');
    const s = known.get(id);
    if (!s || !/^CC (BY|BY-SA) 4\.0$/.test(licence) || (!s.en && !s.de)) continue; // no meaning to show
    const size = tokens(s.text, code).length;
    if (size >= 3 && size <= 8) found.set(id, { ...s, audio, by, licence });
  }
  // Evenly from the common to the rarer, no more than two with the same first word.
  const starts = new Map();
  const varied = [...known.keys()].filter((id) => found.has(id)).map((id) => found.get(id)).filter((s) => {
    const start = tokens(s.text, code)[0].key;
    starts.set(start, (starts.get(start) ?? 0) + 1);
    return starts.get(start) <= 2;
  });
  const step = Math.max(1, varied.length / MOST);
  all[code] = [];
  for (let i = 0; i < varied.length && all[code].length < MOST; i += step) {
    const s = varied[Math.floor(i)];
    const file = code + '-' + s.audio + '.mp3';
    const target = new URL('clips/' + file, web);
    if (!existsSync(target)) {
      const response = await fetch('https://tatoeba.org/audio/download/' + s.audio);
      if (!response.ok) { console.log('missing', code, s.id, response.status); continue; }
      writeFileSync(target, new Uint8Array(await response.arrayBuffer()));
      await new Promise((resolve) => { setTimeout(resolve, 2000); });
    }
    all[code].push({ ...s, audio: undefined, file });
  }
  console.log(code, found.size, 'free recordings,', all[code].length, 'taken');
}
writeFileSync(new URL('clips/clips.json', web), JSON.stringify(all, null, 1));
