// The first page: one name, and a sign for every reader, the worst mangled first.
import { aloud, $, READERS, ask, cleanName, choice, hashToName, hear, keep, lettering, make, myReader, nameFields, nameToHash, tell, verdict } from './common.js';

const EXAMPLES = [
  { n: 'Siobhán', s: 'en' }, { n: 'Joaquín', s: 'es' }, { n: 'Wojciech', s: 'pl' }, { n: 'Nguyễn', s: 'vi' },
  { n: 'Guillaume', s: 'fr' }, { n: 'Наташа', s: 'ru', l: 'Natasha' }, { n: 'Heather', s: 'en' }, { n: 'Jürgen', s: 'de' },
];
const forWhom = (code) => 'For ' + (/^[AEIU]/.test(READERS[code].name) ? 'an ' : 'a ') + READERS[code].name + ' reader';
let round = 0;
let mine = myReader();

const fields = nameFields(hashToName(location.hash) ?? keep.get('name') ?? EXAMPLES[0], (name) => {
  if (name) { keep.set('name', name); show(name); }
});
$('#fields').append(fields.node);
for (const example of EXAMPLES) {
  $('#examples').append(make('button', { type: 'button', onclick: () => fields.set(example) }, example.n));
}
$('#mine-place').append(choice(READERS, mine, { id: 'mine', onchange: (event) => {
  mine = event.target.value;
  keep.set('mine', mine);
  const name = fields.now();
  if (name) show(name);
} }));
show(fields.now());

async function show(name) {
  const turn = ++round;
  try {
    const damage = await ask('damage', { name });
    if (turn !== round) return;
    $('#heading').textContent = 'Who has to say ' + name.n + '?';
    const home = Object.keys(READERS).filter((code) => !READERS[code].foreign);
    const order = Object.keys(damage).length ? home.sort((a, b) => damage[b] - damage[a]) : home;
    const places = new Map();
    const fill = (box, codes) => {
      box.replaceChildren(...codes.map((code) => {
        const place = make('article', { class: 'sign waiting' }, make('p', { class: 'who' }, forWhom(code)));
        places.set(code, place);
        return place;
      }));
    };
    fill($('#signs'), order);
    fill($('#foreign'), Object.keys(READERS).filter((code) => READERS[code].foreign));
    $('#foreign-heading').hidden = false;
    $('#state').textContent = Object.keys(damage).length ? 'The worst mangled first. The red line is where the weight falls.'
      : 'Write the name in Latin letters too, and you also see what readers make of it when left alone.';
    for (const [code, place] of places) {
      const sign = await ask('sign', { name, reader: code, mine });
      if (turn !== round) return;
      if (!sign) { $('#state').textContent = 'The machine cannot read this name. Is the language right?'; return; }
      place.replaceWith(card(name, code, sign));
    }
  } catch (error) {
    if (turn === round) { $('#state').textContent = 'Something went wrong: ' + error.message; tell(error); }
  }
}

function card(name, code, sign) {
  const reader = READERS[code];
  const [grade, words] = verdict(sign.off);
  const fine = sign.alone && sign.alone.off <= sign.off + 0.005;
  return make('article', { class: 'sign' },
    make('p', { class: 'who' }, forWhom(code)),
    sign.alone && make('p', { class: 'alone' }, fine ? 'needs no help with ' : 'left alone, they say ',
      fine ? name.n : make('q', {}, sign.alone.text), ' ', !fine && hear('hear', { reader: code, text: name.l ?? name.n }, 'Hear how it goes wrong in ' + reader.name)),
    make('a', { class: 'board', href: '/name.html?for=' + code + nameToHash(name), title: 'Open this sign' },
      make('small', { lang: code }, reader.greet), lettering(sign, code)),
    make('p', { class: 'after' }, make('span', { class: 'grade ' + grade }, words), ' ', hear('hear', { reader: code, text: aloud(sign) }, 'Hear the ' + reader.name + ' spelling')));
}
