import { findLinks, readLink, readSuffixes } from './link.js';
import { knockTwice } from './sound.js';
import { Street, Walker, pause } from './street.js';

const $ = id => document.getElementById(id);
const make = (name, text, className = '') => {
  const e = document.createElement(name);
  if (text !== undefined) e.textContent = text;
  e.className = className;
  return e;
};

// Every name in here is made up. Addresses ending in .example can belong to nobody (RFC 2606).
const BANK = ['Blue Bank', 'bluebank.example'], POST = ['Yellow Post', 'yellowpost.example'];
const MESSAGES = [
  [BANK, 'Your card is blocked. Sign in to free it.', 'https://bluebank.example.sign-in-now.example/account'],
  [POST, 'Your parcel is waiting. 1.99 is missing.', 'https://parcel-desk.example/yellowpost.example/pay'],
  [BANK, 'Your new card is on its way.', 'https://www.bluebank.example/cards/new'],
  [BANK, 'Somebody signed in from far away. Was it you?', 'https://bluebank.example@door-seven.example/check'],
  [BANK, 'Please confirm your telephone number.', 'https://blueb\u{430}nk.example/confirm'],
  [POST, 'You have won a bicycle.', 'https://news.yellowpost.example/go?to=https%3A%2F%2Fbicycle-prize.example%2Fyes'],
];

const WHY = {
  call: 'Everything before an @ is only called out in front of the door. Anybody can call out any name.',
  sign: 'Whoever owns the house may hang any word in front of it. Also the name of your bank.',
  room: 'After the first slash come the rooms inside the house. The owner names them as they like.',
};
const COUNT = ['', 'the first knock', 'the second knock', 'the third knock', 'the fourth knock'];

let number = 0, rules = null, round = null;

const ownLink = ['I have a link of my own', () => ask(), true];
const madeUp = ['Back to the made-up messages', () => example(), true];
const another = ['Another link', () => ask()];

function talk(title, text, buttons = []) {
  const doing = make('div', undefined, 'do');
  for (const [label, act, quiet] of buttons) {
    const b = make('button', label, quiet ? 'b o' : 'b');
    b.type = 'button';
    b.onclick = act;
    doing.append(b);
  }
  $('talk').replaceChildren(make('h2', title), ...text.map(t => make('p', t)), doing);
}

function show({ who, home, says, link, label = 'Your link' }) {
  const url = make('span', undefined, 'url');
  url.append(link.start);
  const parts = link.fronts.map(f => url.appendChild(make('span', f.text)));
  $('slip').replaceChildren(make('small', who ? `Message from “${who}”, made up` : label), says ? says + ' ' : '', url);
  $('slip').hidden = $('street').hidden = false;
  round = { who, home, link, parts, knocks: 0, busy: false, street: new Street($('street'), link, knock) };
}

function example() {
  const [[who, home], says, address] = MESSAGES[number % MESSAGES.length];
  show({ who, home, says, link: readLink(address) });
  talk(`Does ${who} live here?`, [], [ownLink]);
}

async function knock(front) {
  const now = round;
  if (now.busy) return;
  now.busy = true;
  now.knocks++;
  const strike = () => now.street.fronts.forEach((f, i) => { if (f.down) now.parts[i].className = 'gone'; });
  const solid = front.kind === 'house';
  knockTwice(solid);
  await now.street.shake(front);
  if (now !== round) return;
  if (!solid) {
    const falling = now.street.fall(front);
    strike();
    talk('Paint.', [WHY[front.kind]], [ownLink]);
    await falling;
    now.busy = false;
    if (now === round) now.street.fronts.find(f => !f.down).e.focus({ preventScroll: true });
    return;
  }
  talk('Somebody is in.', []);
  await now.street.open();
  const clearing = now.street.clear();
  strike();
  await clearing;
  await pause(150);
  await now.street.gather();
  found(now);
}

function found({ who, home, link, knocks }) {
  const text = [];
  if (who) text.push(`This door belongs to ${link.house}. You found it with ${COUNT[knocks] ?? 'patience'}.`);
  else if (link.number) text.push('This house has only a number and no name. Banks, shops and offices have names.');
  else text.push('Everything else in the link was paint. Is that who you expected?');
  if (link.crooked.length) {
    const letters = [...new Set(link.crooked.map(l => `This ${l.char} is ${l.script}${l.like ? `, not our ${l.like}` : ''}.`))];
    text.push(`Look at the sign. ${letters.join(' ')} Computers read this name as ${link.wire}.`);
  }
  if (link.landlord) text.push(`It is a rented door: ${link.landlord} gives names like this to its customers.`);
  if (link.forwards) text.push('Nobody stays in this house. It sends every visitor on, and from here one cannot see where to.');
  if (link.lodgers) text.push('Strangers can rent rooms in this house. Its owner did not write what you will read there.');
  if (link.inside) text.push('There is a second address inside this link. The house may send you on to it.');
  const [label, act] = who ? ['Next message', () => { number++; example(); }] : another;
  talk(!who ? `You would be at ${link.house}` : link.house === home ? `${link.inside ? 'For now,' : 'Yes,'} ${who}.` : `Not ${who}.`, text, [
    ...(link.inside ? [['Knock on the second one', () => put(link.inside)]] : []),
    [label, act, Boolean(link.inside)],
    who ? ownLink : madeUp,
  ]);
  $('talk').focus({ preventScroll: true });
  $('talk').scrollIntoView({ block: 'nearest' });
}

function put(address, label) {
  show({ link: readLink(address, rules ?? undefined), label });
  talk('Who lives here?', [], [[...another, true]]);
}

function ask() {
  round = null;
  $('slip').hidden = $('street').hidden = true;
  const label = make('label', 'Paste a link, or the whole message with it');
  const field = make('textarea'), problem = make('p');
  field.id = label.htmlFor = 'own';
  field.rows = 3; field.spellcheck = false; field.autocapitalize = 'off';
  let hrefs = [];
  field.oninput = event => { if (event.inputType !== 'insertFromPaste') hrefs = []; };
  field.onpaste = event => { // a message may show one address and link to another
    const page = new DOMParser().parseFromString(event.clipboardData?.getData('text/html') ?? '', 'text/html');
    hrefs = [...page.querySelectorAll('a[href]')].map(a => a.getAttribute('href'));
  };
  const go = async () => {
    try {
      if (!rules) {
        const answer = await fetch('public_suffix_list.dat');
        if (!answer.ok) throw new Error(answer.status);
        rules = readSuffixes(await answer.text());
      }
    } catch {
      problem.textContent = 'The list of endings did not arrive. Try once more, or load the page again.';
      return;
    }
    const links = findLinks(field.value, hrefs, rules);
    const label = l => field.value.includes(l) ? undefined : 'Where the message really leads';
    if (links.length === 1) put(links[0], label(links[0]));
    else if (links.length) talk('Which one?', ['There are several links in it.'],
      links.slice(0, 8).map(l => [l.length > 90 ? l.slice(0, 89) + '…' : l, () => put(l, label(l)), true]));
    else {
      problem.textContent = field.value.trim() ? 'There is no web address in it. One looks like this: name.example/page' : 'Paste something first.';
      field.focus();
    }
  };
  field.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); go(); } };
  talk('Whose door is it?', [], [['Put it up', go], madeUp]);
  $('talk').querySelector('.do').before(label, field, problem);
  field.focus();
}

const lesson = () => new Walker(new Street($('walk'), readLink(MESSAGES[0][2])));
let walker = lesson(), walked = false;
addEventListener('resize', () => { if (!walked) walker = lesson(); });
$('go').onclick = async () => {
  $('go').disabled = true;
  if (walked) walker = lesson();
  walked = true;
  await walker.walk();
  $('go').textContent = 'Once more';
  $('go').disabled = false;
};
example();
