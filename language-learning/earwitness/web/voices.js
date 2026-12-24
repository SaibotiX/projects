// "Real voices": recordings by real people. Write what you hear, then see what it was.
import { ask, chooser, failed, h, learnt, learntMore, lessons, memory, tongues, wordColumns } from './common.js';

let clips;
const place = {};

export async function showVoices(main) {
  main.append(h('p', { class: 'wait' }, 'Opening…'));
  try { clips ??= await (await fetch('clips/clips.json')).json(); } catch (error) { main.replaceChildren(failed(error)); return; }
  const own = clips[memory.tongue];
  const at = (place[memory.tongue] ?? 0) % own.length;
  const clip = own[at];
  const audio = h('audio', { src: 'clips/' + clip.file, controls: true, preload: 'auto', 'aria-label': 'Recording' });
  const input = h('input', { class: 'text hand', id: 'dictation', maxlength: 90, autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false' });
  const result = h('div', { role: 'status' });
  const next = () => { place[memory.tongue] = at + 1; main.replaceChildren(); showVoices(main); };
  const button = h('button', { class: 'main' }, 'Show me');
  const form = h('form', { onsubmit: async (event) => {
    event.preventDefault();
    const heard = input.value.trim();
    if (!heard) { input.focus(); return; }
    button.disabled = true;
    result.replaceChildren(h('p', {}, 'listening…'));
    try {
      const [found, taught] = [await ask('hear', heard, memory.ear, learnt()), await ask('teach', heard, memory.ear, clip.text, learnt())];
      const same = (a, b) => a.replace(/[^\p{L}]/gu, '').toLowerCase() === b.replace(/[^\p{L}]/gu, '').toLowerCase();
      const rank = found.readings.findIndex((r) => [r.text, ...r.same].some((t) => same(t, clip.text)));
      if (!taught.far) learntMore(taught.learnt);
      result.replaceChildren(h('h1', { lang: memory.tongue }, clip.text), h('p', {}, clip[memory.ear] || clip.en || clip.de),
        wordColumns(taught.reading),
        h('p', { class: 'note' }, rank === 0 ? 'What you wrote was enough: Earwitness would have found it at once.'
          : rank > 0 ? 'What you wrote was nearly enough: Earwitness would have offered it as number ' + (rank + 1) + '.'
            : taught.far ? 'That is so far from what was said that Earwitness has learnt nothing from it. Play it once more; writing one half is better than guessing the whole.'
            : 'From what you wrote Earwitness would have said: “' + (found.readings[0]?.text ?? '…') + '”. It has now learnt how your ears took it.'),
        h('div', { class: 'row' }, h('button', { type: 'button', class: 'main', onclick: next }, 'Next voice'), h('span', { class: 'quiet' }, `${lessons()} ${lessons() === 1 ? 'line' : 'lines'} learnt from you.`)));
    } catch (error) { result.replaceChildren(failed(error)); }
  } }, h('label', { for: 'dictation' }, 'Write what you hear, in your own spelling. Do not try to be right.'), h('div', { class: 'row' }, input, button, h('button', { type: 'button', onclick: next }, 'Another voice')));
  const choice = chooser(() => { main.replaceChildren(); showVoices(main); });
  choice.className = 'row';
  main.replaceChildren(h('h1', {}, 'Real voices'),
    h('p', {}, 'Recordings of people, not machines. Each one you write down teaches Earwitness how your ears take ' + tongues[memory.tongue].name + ', so that it finds more when it matters.'),
    choice, own.length < 20 ? h('p', { class: 'note' }, 'There are only ' + own.length + ' freely licensed recordings of ' + tongues[memory.tongue].name + ' that fit here.') : '', audio, form, result,
    h('p', { class: 'quiet' }, `Voice ${at + 1} of ${own.length}: ${clip.by}, `, h('a', { href: 'https://tatoeba.org/sentences/show/' + clip.id, rel: 'noreferrer', target: '_blank' }, 'Tatoeba'), `, ${clip.licence}.`));
}
