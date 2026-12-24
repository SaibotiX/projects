// Names sorted by how much readers of several languages agree on their sound.
import { $, READERS, SPEAKERS, ask, choice, hear, keep, make, myReader, tell } from './common.js';

const PAGE = 24;
const able = Object.keys(READERS).filter((code) => !READERS[code].foreign).sort((a, b) => READERS[a].name.localeCompare(READERS[b].name));
let chosen = new Set(keep.get('family') ?? ['de', 'es', 'en']);
let mine = myReader();
let names = [];
let shown = 0;
let round = 0;

for (const code of able) {
  $('#readers').append(make('label', {}, make('input', { type: 'checkbox', value: code, checked: chosen.has(code), onchange: change }), READERS[code].name));
}
$('#mine-place').append(choice(READERS, mine, { id: 'mine', onchange: (e) => { mine = e.target.value; keep.set('mine', mine); sort(); } }));
$('#gender').onchange = sort;
$('#order').onchange = sort;
$('#more').onclick = () => fill(round);
let timer;
$('#own').oninput = () => { clearTimeout(timer); timer = setTimeout(test, 300); };
sort();

function change(event) {
  const code = event.target.value;
  if (event.target.checked) chosen.add(code); else chosen.delete(code);
  if (chosen.size < 2) { event.target.checked = true; chosen.add(code); return tell('Two languages are the least: one name, two mouths.'); }
  if (chosen.size > 5) { event.target.checked = false; chosen.delete(code); return tell('Five languages are the most. Take one away first.'); }
  keep.set('family', [...chosen]);
  sort();
}

function words(off) {
  if (off < 0.03) return ['right', 'the same everywhere'];
  if (off < 0.1) return ['right', 'nearly the same'];
  if (off < 0.2) return ['near', 'the same name, two accents'];
  if (off < 0.35) return ['far', 'the ear hesitates'];
  return ['far', 'different names'];
}

async function sort() {
  const turn = ++round;
  try {
    const list = await ask('travel', { readers: [...chosen], gender: Number($('#gender').value) });
    if (turn !== round) return;
    names = $('#order').value === 'worst' ? list.reverse() : list;
    shown = 0;
    $('#count').textContent = names.length + ' names, ' + ($('#order').value === 'worst' ? 'the worst travellers' : 'the best travellers') + ' first';
    $('#list').replaceChildren();
    await Promise.all([fill(turn), test()]);
  } catch (error) { tell(error); }
}

async function fill(turn) {
  const readers = [...chosen];
  $('#more').hidden = true;
  const page = names.slice(shown, shown += PAGE);
  for (const [name, , from, off] of page) {
    const { said } = await ask('said', { text: name, readers, mine });
    if (turn !== round) return;
    $('#list').append(traveller(name, readers, said, off, from));
  }
  $('#more').hidden = shown >= names.length;
}

function traveller(name, readers, said, off, from) {
  const [grade, verdict] = words(off);
  return make('article', { class: 'traveller' }, make('h3', {}, name), make('p', {}, make('span', { class: 'grade ' + grade }, verdict)),
    make('ul', {}, readers.map((code, i) => make('li', {}, make('span', {}, READERS[code].name), make('b', { lang: mine }, said[i]), hear('hear', { reader: code, text: name }, name + ' in ' + READERS[code].name)))),
    from && make('p', { class: 'from' }, 'used in ' + from.split(' ').map((code) => SPEAKERS[code].name.replace(/ \(.*/, '')).slice(0, 5).join(', ') + (from.split(' ').length > 5 ? ' and more' : '')));
}

async function test() {
  const text = $('#own').value.trim().replace(/[^\p{Script=Latin}\p{M}'’ -]/gu, '');
  if (!text) { $('#verdict').replaceChildren(); return; }
  try {
    const readers = [...chosen];
    const { said, off } = await ask('said', { text, readers, mine });
    if (text !== $('#own').value.trim()) return;
    $('#verdict').replaceChildren(traveller(text, readers, said, off));
  } catch (error) { tell(error); }
}
