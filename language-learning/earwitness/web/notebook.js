// "My notebook": the lines somebody kept, and what they show about their ears.
import { ask, chooser, failed, forget, h, learnt, lessons, memory, remember, say, speaker, tongues } from './common.js';

const times = (n) => (n === 1 ? 'once' : n === 2 ? 'twice' : n + ' times');

export async function showNotebook(main) {
  const again = () => { main.replaceChildren(); showNotebook(main); };
  const language = tongues[memory.tongue].name;
  const choice = chooser(again);
  choice.className = 'row';
  const kept = memory.kept.map((line, i) => ({ line, i })).filter(({ line }) => line.tongue === memory.tongue);
  const portrait = h('div');
  main.append(h('h1', {}, 'My notebook'), choice,
    h('h2', {}, 'What people said to me'),
    kept.length ? h('ul', { class: 'list' }, kept.map(({ line, i }) => h('li', {}, h('div', {}, h('span', { class: 'hand quiet' }, line.heard), h('br'), h('b', { lang: line.tongue }, line.text),
      line.meaning ? [h('br'), line.meaning] : '', h('br'), h('small', {}, [line.when, line.note].filter(Boolean).join(', '))),
    h('span', {}, speaker(line.text), ' ', h('button', { type: 'button', class: 'plain', 'aria-label': 'Remove ' + line.text, onclick: () => { remember({ kept: memory.kept.filter((_, k) => k !== i) }); again(); } }, 'remove')))))
      : h('p', {}, 'Nothing yet. Press “Yes, that was it” under an answer, and the line is kept here with what you had heard.'),
    h('h2', {}, 'How your ears take ' + language), portrait,
    h('h2', {}, 'Yours alone'),
    h('p', {}, 'The notebook lies in this browser and nowhere else. Clearing the browser’s data deletes it, so save it if it matters to you.'),
    h('div', { class: 'row' }, h('button', { type: 'button', onclick: save }, 'Save the notebook as a text file'),
      h('button', { type: 'button', onclick: (event) => {
        if (event.target.dataset.sure) { forget(); again(); } else { event.target.dataset.sure = 'yes'; event.target.textContent = 'Really delete all lines and all it has learnt?'; }
      } }, 'Delete everything')));
  if (!lessons()) {
    portrait.append(h('p', {}, 'After a few lines you can see here which sounds you hear as one, and which you do not hear at all. The quickest way is ', h('a', { href: '#voices' }, 'a few real voices'), '.'));
    return;
  }
  try {
    const { mixed, lost } = await ask('portrait', learnt());
    if (!portrait.isConnected) return;
    portrait.append(h('p', { class: 'quiet' }, `From ${lessons()} ${lessons() === 1 ? 'line' : 'lines'}. The more lines, the truer it gets.`),
      mixed.length ? h('ul', { class: 'list' }, mixed.map((m) => h('li', {}, h('div', {},
        'You wrote ', h('b', { class: 'hand' }, [...new Set(m.letters)].slice(0, 3).join(', ')), ' both for the sound in ', h('b', { lang: memory.tongue }, m.wordA), ' and for the one in ', h('b', { lang: memory.tongue }, m.wordB), '.',
        m.pairs.length ? [h('br'), h('small', {}, 'Only this sound tells them apart: '), m.pairs.map(([a, b]) => h('button', { type: 'button', class: 'plain', onclick: () => say(a + ', ' + b) }, a + ' / ' + b))] : '')))) : h('p', {}, 'No two sounds have been mixed up so far.'),
      lost.length ? h('p', {}, 'Written down least: ', lost.filter((l) => l.word).map((l, i) => [i ? ', ' : '', 'the [' + l.sound + '] in ', h('b', { lang: memory.tongue }, l.word), ' (missing ' + times(l.times) + ')']).flat(), '.') : '');
  } catch (error) { portrait.append(failed(error)); }
}

function save() {
  const text = memory.kept.map((l) => [l.when, tongues[l.tongue].name, 'heard: ' + l.heard, 'said: ' + l.text, l.meaning && 'means: ' + l.meaning, l.note].filter(Boolean).join('\n')).join('\n\n');
  const link = h('a', { href: URL.createObjectURL(new Blob([text + '\n'], { type: 'text/plain' })), download: 'what-people-said.txt' });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
