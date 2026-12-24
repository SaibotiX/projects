import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { findLinks, fromPunycode, impostors, readLink, readSuffixes } from '../web/link.js';

const rules = readSuffixes(readFileSync(new URL('../web/public_suffix_list.dat', import.meta.url), 'utf8'));

test('the house is the last name before the first slash, with its ending', () => {
  for (const [link, owner] of [
    ['https://bluebank.example.sign-in-now.example/account', 'sign-in-now.example'],
    ['https://parcel-desk.example/yellowpost.example/pay', 'parcel-desk.example'],
    ['https://bluebank.example@door-seven.example/check', 'door-seven.example'],
    ['https://bluebank.example:pw@door-seven.example', 'door-seven.example'],
    ['bluebank.example', 'bluebank.example'],
    ['www.shop.co.uk/a', 'shop.co.uk'],
    ['HTTPS://WWW.Shop.CO.UK', 'shop.co.uk'],
    ['a.b.c.kobe.jp', 'b.c.kobe.jp'],
    ['x.city.kobe.jp', 'city.kobe.jp'],
    ['https://anna.github.io/x', 'anna.github.io'],
    ['https://door.example\\@bluebank.example/', 'door.example'],
    ['http://192.0.2.7/bluebank.example', '192.0.2.7'],
    ['name.example:8080/x', 'name.example'],
  ]) assert.equal(readLink(link, rules)?.house, owner, link);
});

test('every front says what it is, and together they are the link', () => {
  const { start, fronts } = readLink('https://a@www.name.example/b.c?d=1', rules);
  assert.deepEqual(fronts.map(f => f.text + ' ' + f.kind),
    ['a@ call', 'www. sign', 'name. house', 'example house', '/b. room', 'c room', '?d=1 room']);
  assert.equal(start + fronts.map(f => f.text).join(''), 'https://a@www.name.example/b.c?d=1');
});

test('what is no web address is refused', () => {
  for (const bad of ['', 'javascript:alert(1)', 'mailto:a@b.example', 'https://']) assert.equal(readLink(bad, rules), null);
});

test('letters that pretend are found, honest words of other alphabets are not', () => {
  assert.equal(fromPunycode('xn--mller-kva'), 'müller');
  assert.equal(fromPunycode('xn--e1afmkfd'), 'пример');
  assert.deepEqual(impostors('blueb\u{430}nk').map(l => [l.at, l.script, l.like]), [[5, 'Cyrillic', 'a']]);
  assert.equal(impostors('\u{430}\u{440}\u{440}\u{4cf}\u{435}').length, 5);
  assert.deepEqual([impostors('müller'), impostors('пример')], [[], []]);
});

test('rented doors, forwarding houses and second addresses are named', () => {
  assert.equal(readLink('https://anna.github.io', rules).landlord, 'github.io');
  assert.equal(readLink('https://github.io', rules).landlord, null);
  assert.equal(readLink('https://bit.ly/abc', rules).forwards, true);
  assert.equal(readLink('https://a.example/go?to=https%3A%2F%2Fb.example%2Fyes&x=1', rules).inside, 'https://b.example/yes');
  assert.equal(readLink('https://a.example/go', rules).inside, null);
});

test('links are found in a message, and the real target beats the shown text', () => {
  assert.deepEqual(findLinks('Hello. Pay here: https://a.example/x, or at shop.com. Thanks.Bye', [], rules),
    ['https://a.example/x', 'shop.com']);
  assert.deepEqual(findLinks('www.bluebank.example', ['https://door.example/x'], rules), ['https://door.example/x']);
  assert.deepEqual(findLinks('no link in here', [], rules), []);
  assert.deepEqual(findLinks('nothing', [], rules), []);
});
