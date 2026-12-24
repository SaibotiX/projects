// The pages: which one is open, what is remembered, and the way to the engine.
import { showAbout } from './about.js';
import { showAsk } from './ask.js';
import { showNotebook } from './notebook.js';
import { showSwallowed } from './swallowed.js';
import { showVoices } from './voices.js';

const pages = { ask: showAsk, voices: showVoices, swallowed: showSwallowed, notebook: showNotebook, about: showAbout };

function open() {
  const name = location.hash.slice(1) || 'ask';
  const page = pages[name] ?? showAsk;
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === '#' + name) link.setAttribute('aria-current', 'page'); else link.removeAttribute('aria-current');
  }
  const main = document.getElementById('main');
  main.replaceChildren();
  page(main);
  scrollTo(0, 0);
}

addEventListener('hashchange', open);
open();
