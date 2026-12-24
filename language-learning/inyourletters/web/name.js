// One sign, for whoever opens the link: the name stands behind the # and is never sent.
import { aloud, $, READERS, ask, choice, copy, hashToName, hear, lettering, make, myReader, nameToHash, play, stillMissing, tell, verdict } from './common.js';
import { square } from './square.js';

const name = hashToName(location.hash);
const asked = new URLSearchParams(location.search).get('for');
let reader = READERS[asked] ? asked : myReader();

if (name) show(); else $('#sign').append(make('p', { class: 'note' }, 'This link carries no name. ', make('a', { href: '/' }, 'Make a sign for yours'), '.'));

async function show() {
  const box = $('#sign');
  try {
    const sign = await ask('sign', { name, reader, mine: reader });
    document.title = name.n + ', in your letters';
    const link = new URL('/name.html' + nameToHash(name), location.href).href;
    const missing = stillMissing(sign.lost);
    const copied = make('button', { type: 'button', onclick: () => copy(link, copied) }, 'Copy the link');
    box.replaceChildren(
      make('p', { class: 'reads' }, make('label', { for: 'reader' }, 'You read '), choice(READERS, reader, { id: 'reader', onchange: (event) => { reader = event.target.value; show(); } })),
      make('div', { class: 'held' }, make('div', { class: 'board' },
        make('small', { lang: reader }, READERS[reader].greet), lettering(sign, reader), make('span', { class: 'proper' }, name.n)), make('i', { 'aria-hidden': 'true' })),
      make('p', { class: 'listen' }, hear('hear the name at home', { name }), ' ', hear('hear this spelling', { reader, text: aloud(sign) })),
      make('p', { class: 'note' }, 'Read the big word aloud as if it were an ordinary ' + READERS[reader].name + ' word. ' + verdict(sign.off)[1].replace(/^./, (c) => c.toUpperCase()) + '.'
        + (missing ? ' What your letters cannot do: ' + missing + '.' : '')),
      make('section', { class: 'share noprint' }, make('h2', {}, 'Is this your name?'),
        make('p', {}, 'The link and the square show it to everybody in their own letters: under an e-mail, on a door, on a badge. The name is inside the link itself; no server keeps it.'),
        make('p', { class: 'chips' }, copied, make('button', { type: 'button', onclick: () => print() }, 'Print this sign'), make('a', { class: 'button', href: '/' + nameToHash(name) }, 'Change it')),
        make('div', { class: 'square' }, square(link, 'A square code that opens this name'))));
  } catch (error) { tell(error); box.replaceChildren(make('p', { class: 'note' }, 'The sign could not be written: ' + error.message)); }
}
