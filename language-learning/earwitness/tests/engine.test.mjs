// What the engine promises, tried on the shipped data. Run: node --test tests/engine.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { gunzipSync } from 'node:zlib';
import { answers } from '../web/engine/answers.js';
import { ears } from '../web/engine/ears.js';
import { SOUNDS } from '../web/engine/sounds.js';
import { openTongue } from '../web/engine/tongue.js';
import { tongues } from '../web/engine/tongues.js';
import { join, tokens } from '../web/engine/words.js';
import { openVoice } from '../web/voice.js';

const web = new URL('../web/', import.meta.url);
const voice = await openVoice(JSON.parse(readFileSync(new URL('voice/index.json', web))), async (name) => new Uint8Array(readFileSync(new URL('voice/' + name, web))));
const open = new Map();
const engine = (code) => {
  if (!open.has(code)) open.set(code, answers(openTongue(code, new Uint8Array(gunzipSync(readFileSync(new URL('data/' + code + '.bin.gz', web))))), voice));
  return open.get(code);
};
const all = (found) => found.readings.flatMap((r) => [r.text, ...r.same]);

test('every rule uses only sounds that exist', () => {
  for (const { rules } of Object.values(ears)) for (const ways of rules.values()) for (const { sounds } of ways) for (const s of sounds) assert.ok(SOUNDS.includes(s), s);
  for (const { run, fixed } of Object.values(tongues)) for (const s of [...run.flatMap((r) => r.sounds), ...Object.values(fixed)].join('')) assert.ok(SOUNDS.includes(s), s);
});

test('text comes back from its words', () => {
  for (const [code, text] of [['fr', "qu'est-ce qu'il y a"], ['fr', 'y a-t-il du pain'], ['it', "dov'è l'uscita"], ['it', "un po' di pane"], ['en', "I don't know"]]) assert.equal(join(tokens(text, code).map((t) => t.shape)), text);
});

test('a sentence is found without its spelling and its word breaks', () => {
  assert.ok(all(engine('fr').hear('kess keel ya', 'en', {})).includes("qu'est-ce qu'il y a"));
  assert.ok(all(engine('fr').hear('voovoolayuhsack', 'en', {})).includes('vous voulez un sac'));
  assert.equal(engine('de').hear('hust doo hoonger', 'en', {}).readings[0].text, 'hast du Hunger');
});

test('the same writing fits a word better from ears that spell it so', () => {
  const [spanish, german] = ['es', 'de'].map((ear) => engine('it').hear('chao', ear, {}).readings.find((r) => /^ciao$/i.test(r.text)).cost);
  assert.ok(spanish < german);
});

test('a missed stretch stays open', () => {
  const [first] = engine('fr').hear('voo voolay … sack', 'en', {}).readings;
  assert.match(first.text, /^vous voulez …/);
});

test('a word that is ruled out does not return', () => {
  const [first] = engine('fr').hear('voo voolay', 'en', {}).readings;
  const without = engine('fr').hear('voo voolay', 'en', {}, first.columns[0].words);
  assert.ok(without.readings.length);
  for (const r of without.readings) assert.ok(!r.columns.some((c) => c.words.includes(first.columns[0].words[0])));
});

test('it learns how one person writes a sound', () => {
  // Somebody who writes "g" for the French r.
  let learnt = {};
  const lead = () => {
    const [first, second] = engine('fr').hear('gouge', 'fr', learnt).readings;
    return first.text === 'rouge' ? second.cost - first.cost : 0;
  };
  const before = lead();
  for (const [heard, said] of [['geste', 'reste'], ['gue', 'rue'], ['guérien', 'rien'], ['gouler', 'rouler']]) learnt = engine('fr').teach(heard, 'fr', said, learnt).learnt;
  assert.ok(lead() > before + 1);
});

test('a word it does not know is named, and nothing is learnt', () => {
  assert.deepEqual(engine('fr').teach('blah', 'en', 'xyzzyq', {}), { unknown: ['xyzzyq'] });
});

test('a known sentence comes with its meaning in the language of the listener', () => {
  const [first] = engine('fr').hear('shwee fatigay', 'en', {}).readings;
  assert.equal(first.text, 'je suis fatigué');
  assert.match(engine('fr').near(first.list, 'en').exact.meaning, /tired/i);
  assert.match(engine('fr').near(first.list, 'de').exact.meaning, /müde/i);
});

test('a noun that is also a form of a verb is explained as the noun first', () => {
  const meaning = (word) => engine('fr').teach(word, 'en', word, {}).reading.columns[0].meaning[0].gloss;
  assert.match(meaning('gare'), /^railway station.*; or garer: to park/);
  assert.match(meaning('porte'), /^door.*; or porter: to carry/);
  assert.match(meaning('livre'), /^book.*; or livrer: to deliver/);
});
