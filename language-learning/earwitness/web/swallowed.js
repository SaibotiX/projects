// "Swallowed sounds": what everyday speech leaves out.
import { ask, chooser, failed, h, memory, speaker, tongues } from './common.js';

export async function showSwallowed(main) {
  const choice = chooser(() => { main.replaceChildren(); showSwallowed(main); });
  choice.className = 'row';
  const list = h('ul', { class: 'list' });
  main.append(h('h1', {}, 'Swallowed sounds'),
    h('p', {}, 'Nobody speaks the way it is written. These are the places where ' + tongues[memory.tongue].name + ' loses the most, and where a beginner hears one strange word in place of three known ones. Earwitness expects all of them.'), choice, list);
  try {
    const all = await ask('swallowed');
    if (list.isConnected) list.append(...all.map((r) => h('li', {}, h('div', {}, h('b', { lang: memory.tongue }, r.words), h('br'), r.note), speaker(r.words, '▶ In full'))));
  } catch (error) { list.replaceWith(failed(error)); }
}
