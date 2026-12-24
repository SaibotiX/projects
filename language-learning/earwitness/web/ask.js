// "What did they say?": the first page.
import { ask, chooser, failed, h, learnt, learntMore, lessons, memory, remember, say, tongues, wordColumns } from './common.js';
import { examples } from './examples.js';
import { scene } from './scene.js';

const SURE = { sure: 'Fairly sure.', maybe: 'One of these, most likely.', wild: 'Only a guess. More of the sentence would help.' };
let written = '';

/** Puts a scribble into the first page and opens it. */
export function askAbout(text) { written = text; location.hash = '#ask'; }

export function showAsk(main) {
  const samples = examples[memory.tongue]?.[memory.ear] ?? [];
  const text = written || samples[0] || '';
  const isExample = !written && Boolean(text);
  let without = [];
  let timer;

  const input = h('input', { id: 'heard', value: text, maxlength: 90, autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', enterkeyhint: 'search', placeholder: 'write the sound' });
  const HELP = 'Where words begin does not matter. Write … for a stretch you missed, ? for a sound you are unsure of.';
  const hint = h('p', { class: 'hint' }, isExample ? 'This is an example. Write over it.' : HELP);
  const subtitle = h('div', { class: 'subtitle', role: 'status' });
  const below = h('div');
  const film = h('div', { class: 'film' }, chooser(() => { written = ''; main.replaceChildren(); showAsk(main); }),
    h('div', { class: 'scribble' },
      h('label', { for: 'heard' }, 'Somebody said something. Write what you heard, in your own spelling.'), input,
      hint),
    subtitle);
  film.prepend(scene(memory.tongue));
  main.append(film, h('div', { class: 'row chips' }, h('span', { class: 'quiet' }, 'Made-up examples:'),
    samples.map((s) => h('button', { type: 'button', class: 'small', onclick: () => { input.value = s; written = s; without = []; look(); } }, s))), below);

  const look = async () => {
    const heard = input.value.trim();
    if (!heard) { subtitle.replaceChildren(h('span', {}, 'The answer appears here, as in a film.')); below.replaceChildren(); return; }
    subtitle.replaceChildren(h('span', {}, 'listening…'));
    try {
      const found = await ask('hear', heard, memory.ear, learnt(), without);
      if (!found || !film.isConnected) return;
      if (!found.readings.length) {
        subtitle.replaceChildren(h('strong', {}, '…'), h('span', {}, 'Nothing fits. Write a little more, or try another way to spell it.'));
        below.replaceChildren();
        return;
      }
      show(heard, found, found.readings[0]);
    } catch (error) { subtitle.replaceChildren(h('span', {}, 'No answer.')); below.replaceChildren(failed(error)); }
  };

  const show = async (heard, found, reading) => {
    const { exact, like } = reading.list.length ? await ask('near', reading.list, memory.ear) : { like: [] };
    if (!film.isConnected || input.value.trim() !== heard) return;
    const phrase = exact?.text ?? reading.text[0].toUpperCase() + reading.text.slice(1);
    const meaning = exact?.meaning;
    subtitle.replaceChildren(h('strong', { lang: memory.tongue }, phrase), meaning ? h('span', {}, meaning) : '',
      h('span', { class: 'sure' }, reading === found.readings[0] ? SURE[found.sure] : 'Your choice.'));
    const notes = [...new Set(reading.columns.map((c) => c.note).filter(Boolean))];
    const keep = h('div');
    const others = found.readings.filter((r) => r !== reading);
    below.replaceChildren(h('div', {},
      h('div', { class: 'row' },
        h('button', { type: 'button', class: 'main', onclick: () => confirm(keep, heard, phrase, meaning) }, 'Yes, that was it'),
        h('button', { type: 'button', onclick: () => say(phrase) }, '▶ Hear it'),
        h('button', { type: 'button', onclick: () => say(phrase, true) }, '▶ Slowly'),
        h('button', { type: 'button', onclick: () => showThem(phrase, others) }, 'Show it to them')),
      keep,
      h('h2', {}, 'What you wrote, and what it was'),
      wordColumns(reading, (column) => { without = [...without, ...column.words]; look(); }),
      without.length ? h('p', {}, 'Some words are ruled out. ', h('button', { type: 'button', class: 'plain', onclick: () => { without = []; look(); } }, 'Allow them again')) : '',
      reading.same.length ? h('p', { class: 'same' }, 'Sounds the same: ', reading.same.join(' · ')) : '',
      notes.map((n) => h('p', { class: 'note' }, n)),
      h('div', { class: 'columns' },
        h('section', {}, h('h2', {}, 'It could also have been'), others.length
          ? h('ul', { class: 'list' }, others.map((r) => h('li', {}, h('div', { lang: memory.tongue }, h('b', {}, r.text)),
            h('span', {}, h('button', { type: 'button', class: 'plain', 'aria-label': 'Hear ' + r.text, onclick: () => say(r.text) }, 'hear'), ' ',
              h('button', { type: 'button', class: 'plain', 'aria-label': 'Take ' + r.text, onclick: () => { show(heard, found, r); film.scrollIntoView(); } }, 'take this')))))
          : h('p', {}, 'Nothing else comes close.')),
        h('section', {}, h('h2', {}, 'Sentences like it'), like.length
          ? h('ul', { class: 'list' }, like.map((s) => h('li', {}, h('div', {}, h('b', { lang: memory.tongue }, s.text), h('br'), h('small', {}, s.meaning)))))
          : h('p', {}, 'None in the collection.'))),
      truth(heard)));
  };

  // Somebody told them later what it had been: the best lesson there is.
  const truth = (heard) => {
    const field = h('input', { class: 'text', id: 'truth', maxlength: 120, autocomplete: 'off', lang: memory.tongue });
    const reply = h('div', { role: 'status' });
    return h('form', { onsubmit: async (event) => {
      event.preventDefault();
      if (!field.value.trim()) return;
      const was = field.value.trim();
      const taught = await ask('teach', heard, memory.ear, was, learnt());
      if (!taught.learnt) { reply.replaceChildren(h('p', { class: 'note' }, taught.unknown?.length ? 'These words are not in the word list, so nothing could be learnt: ' + taught.unknown.join(', ') + '. Check the spelling.' : 'Write the sentence in ' + tongues[memory.tongue].name + '.')); return; }
      if (!taught.far) learntMore(taught.learnt);
      keepLine(heard, was, '', '');
      reply.replaceChildren(h('p', { class: 'told' }, taught.far ? 'Kept in the notebook. It is so far from what you wrote that nothing was learnt from it.' : 'Learnt, and kept in the notebook. This is how it sits on what you wrote:'), wordColumns(taught.reading));
    } }, h('h2', {}, 'None of these, and you know by now what it was?'),
    h('label', { for: 'truth' }, 'Write it here, and the next answer will know your ears better.'),
    h('div', { class: 'row' }, field, h('button', {}, 'Teach it')), reply);
  };

  input.addEventListener('input', () => { written = input.value; hint.textContent = HELP; without = []; clearTimeout(timer); timer = setTimeout(look, 400); });
  input.addEventListener('focus', () => { if (isExample && !written) input.select(); });
  look();
}

function keepLine(heard, text, meaning, note) {
  return remember({ kept: [{ tongue: memory.tongue, ear: memory.ear, heard, text, meaning: meaning ?? '', note, when: new Date().toISOString().slice(0, 10) }, ...memory.kept] });
}

async function confirm(place, heard, phrase, meaning) {
  const note = h('input', { class: 'text', id: 'note', maxlength: 120, autocomplete: 'off', placeholder: 'the neighbour, on the stairs' });
  place.replaceChildren(h('form', { class: 'keep', onsubmit: async (event) => {
    event.preventDefault();
    const taught = await ask('teach', heard, memory.ear, phrase, learnt());
    if (taught.learnt && !taught.far) learntMore(taught.learnt);
    const kept = keepLine(heard, phrase, meaning, note.value.trim());
    place.replaceChildren(h('p', { class: 'told', role: 'status' }, kept ? `Kept in your notebook. Your ears have taught it ${lessons()} ${lessons() === 1 ? 'line' : 'lines'} of ${tongues[memory.tongue].name} so far.`
      : 'This browser does not allow anything to be stored, so the line is gone when you close the page.'));
  } }, h('label', { for: 'note' }, 'Who said it, and where? (optional)'), h('div', { class: 'row' }, note, h('button', { class: 'main' }, 'Keep it'))));
  note.focus();
}

/** The whole screen, to hold out to the one who said it. */
function showThem(phrase, others) {
  const { ask: question, yes, no } = tongues[memory.tongue];
  const box = h('dialog', { lang: memory.tongue, onclose: () => box.remove() });
  const close = h('button', { type: 'button', lang: 'en', onclick: () => box.close() }, 'Back');
  const first = () => box.replaceChildren(h('div', {}, h('p', {}, question), h('p', { class: 'asked' }, phrase),
    h('div', { class: 'row' }, h('button', { type: 'button', class: 'main', onclick: () => box.close() }, yes), h('button', { type: 'button', onclick: second }, no)), close));
  const second = () => box.replaceChildren(h('div', {}, h('p', {}, question),
    others.slice(0, 5).map((r) => h('button', { type: 'button', onclick: () => { box.replaceChildren(h('div', {}, h('p', { class: 'asked' }, r.text), close)); } }, r.text)), close));
  first();
  document.body.append(box);
  box.showModal();
}
