import { h, say } from './dom.js';
import { load, merge, fromLink } from './store.js';
import { tablePage } from './table.js';
import { luckPage } from './luck.js';
import { keepPage } from './keep.js';
import { machinePage } from './machine.js';

const page = document.getElementById('page');
const PAGES = { '': tablePage, machine: machinePage, luck: luckPage, keep: keepPage };

function draw() {
  const name = location.hash.slice(1);
  if (name.startsWith('take=')) return void offer(name.slice(5));
  const make = PAGES[name] ?? tablePage;
  page.replaceChildren(make(draw));
  for (const a of document.querySelectorAll('nav a')) {
    if (a.getAttribute('href').slice(1) === name) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
}

async function offer(code) {
  const home = () => { history.replaceState(null, '', location.pathname); draw(); };
  try {
    const other = await fromLink(code);
    page.replaceChildren(h('div.single', h('h1', 'Somebody sent you their door frame'),
      h('p.lead', `${other.players.map(p => p.name).join(', ')}: ${other.records.length} games. Nothing you have written down yourself is lost.`),
      h('div.row', h('button', { type: 'button', onclick: () => { const n = merge(other); home(); say(`${n} games added.`); } }, 'Add them to mine'),
        h('button.quiet', { type: 'button', onclick: home }, 'No, thank you'))));
  } catch {
    home(); say('The link is damaged or was cut off on the way. Ask for it again, or for the file.');
  }
}

try { load(); draw(); } catch (e) {
  page.replaceChildren(h('div.single', h('h1', 'The saved games cannot be read'), h('p', e.message + ' Nothing was changed. If you have a copy, clear this site’s data in your browser and bring the copy back.')));
}
addEventListener('hashchange', () => { say(''); draw(); page.focus({ preventScroll: true }); scrollTo(0, 0); });
