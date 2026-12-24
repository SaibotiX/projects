// What the spelling must do, seen from outside: known names, known readers.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { READERS, SPEAKERS } from '../web/engine/readers.js';
import { apart, sounds } from '../web/engine/sounds.js';
import { speller } from '../web/engine/spell.js';
import { openVoice } from '../web/engine/voice.js';

const web = new URL('../web/', import.meta.url).pathname;
const voice = await openVoice(JSON.parse(readFileSync(web + 'voice/index.json')), async (name) => new Uint8Array(readFileSync(web + 'voice/' + name)));
await voice.knowRussian();
const { spell, naive, spoken } = speller(voice, JSON.parse(readFileSync(web + 'engine/pairs.json')));

test('Natasha gets the spelling each country gave her long ago', () => {
  const natasha = spoken('ru', 'Наташа');
  const wanted = { ru: 'Наташа', fr: 'Natacha', it: 'Natascia', nl: 'Natasja', pl: 'Natasza', cs: 'Nataša', tr: 'Nataşa', sw: 'Natasha', ja: 'ナタシャ' };
  for (const [reader, text] of Object.entries(wanted)) assert.equal(spell(reader, natasha).text, text);
});

test('a name needs no new letters at home', () => {
  assert.equal(spell('pl', spoken('pl', 'Wojciech')).text, 'Wojciech');
  assert.equal(spell('de', spoken('de', 'Jürgen')).text, 'Jürgen');
});

test('with the sign every reader comes at least as close as without it', () => {
  for (const [speaker, name] of [['en', 'Siobhán'], ['es', 'Joaquín'], ['pl', 'Katarzyna'], ['fr', 'Guillaume']]) {
    const wanted = spoken(speaker, name);
    for (const reader of Object.keys(READERS).filter((code) => !READERS[code].foreign)) {
      const { text, off } = spell(reader, wanted, name);
      assert.ok(off <= apart(naive(reader, name), wanted) + 0.005, reader + ' reads ' + text + ' for ' + name);
    }
  }
});

test('a correction by ear is heard, with its stress', () => {
  const heard = spoken('en', 'shi-VAWN');
  assert.equal(heard.filter((s) => s.stress === 2).length, 1);
  assert.ok(apart(heard, spoken('en', 'Siobhán')) < 0.05);
});

test('ears hear v near w, and far from k', () => {
  const [v, w, k] = ['v_ˈa', 'w_ˈa', 'k_ˈa'].map(sounds);
  assert.ok(apart(v, w) < apart(v, k));
  assert.equal(apart(v, v), 0);
});

test('every language on offer can be read', () => {
  for (const code of Object.keys(SPEAKERS)) if (!['ja', 'ko', 'hi', 'ka', 'hy', 'el', 'bg', 'ru', 'uk'].includes(code)) assert.ok(spoken(code, 'ana').length >= 2, code);
});
