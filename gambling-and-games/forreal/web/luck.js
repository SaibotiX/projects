import { h } from './dom.js';
import { GAMES } from './games.js';

const inHundred = p => p < 0.005 ? 'less than 1' : String(Math.round(p * 100));
const bar = (label, p) => h('div.bar', h('span', label), h('i', { style: `--p:${p * 200}%` }), h('b', `${inHundred(p)} of 100`));

export function luckPage() {
  const games = [...GAMES].sort((a, b) => b.alone.at(-1) - a.alone.at(-1) || b.alone[0] - a.alone[0]);
  return h('div.single', h('h1', 'Luck or skill?'),
    h('p.lead', 'How often does the weaker player win when nobody gets a head start? At the top, anybody can win tonight. At the bottom, a beginner never does, and needs a head start most.'),
    h('div.luck',
      h('article', h('h2', 'Snakes and ladders'), bar('anybody', 0.5), h('p', 'Nobody decides anything, so nobody can be better at it. A head start would only be a present.')),
      games.map(g => h('article', h('h2', g.name), bar('a bit weaker', g.alone[0]), bar('a beginner', g.alone.at(-1)),
        h('p', `A bit weaker: ${g.pair[0]}. The beginner ${g.pair[1]}.`)))),
    h('h2', 'Where the numbers come from'),
    h('p', 'Computer players of different strength played each game against a stronger one, up to thousands of times with every head start, and the wins were counted; table tennis was calculated exactly. A full bar is 50 of 100, an even game. What “a beginner” does was decided by us and differs from game to game, so compare the games roughly, not to the last digit. Chess was played without castling, and very long games were given to whoever had clearly more pieces.'),
    h('p', 'People are not computer players. That is why these numbers only say how much one head start is worth compared with another. How big yours must be is learnt from your own games.'));
}
