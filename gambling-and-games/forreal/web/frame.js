import { s, h, day } from './dom.js';
import { shortStart } from './games.js';
import { roundTo } from './model.js';

// The door frame: the line near the top is one player's own height in the game, and everybody else's
// marks stand as far below it as the head start they need. A mark above the line needs none any more.
const HEIGHT = 640, LINE = 120, FLOOR = 590, POST = 118, WIDTH = 330;

const wobble = (seed, k) => { const x = Math.sin(seed * 12.9898 + k * 78.233) * 43758.5453; return (x - Math.floor(x) - 0.5) * 2; };

function rungs(game, deepest) {
  if (!game.points) return game.value.map((v, step) => ({ gap: v, step })).slice(1);
  const unit = roundTo(game), size = Math.max(unit, Math.ceil(deepest / 6 / unit) * unit);
  return [1, 2, 3, 4, 5, 6].map(i => ({ gap: i * size, step: i * size }));
}

export function doorFrame({ game, marks, players, line }) {
  const deepest = Math.max(...marks.map(m => m.gap), game.points ? game.typical * 0.3 : game.value.at(-1));
  const y = gap => Math.max(46, LINE + (gap / deepest) * (FLOOR - LINE));
  const svg = s('svg', { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, class: 'frame', role: 'img',
    'aria-label': `Door frame for ${game.name}. The marks are also listed in words below it.` });
  svg.append(
    s('rect', { x: POST, y: 0, width: 160, height: HEIGHT, class: 'wood' }),
    s('rect', { x: POST, y: 0, width: 7, height: HEIGHT, class: 'edge' }),
    s('rect', { x: POST + 139, y: 0, width: 5, height: HEIGHT, class: 'edge' }),
    s('rect', { x: POST + 144, y: 0, width: 16, height: HEIGHT, class: 'inner' }),
    s('rect', { x: POST + 160, y: 0, width: WIDTH, height: HEIGHT, class: 'dark' }),
    s('rect', { x: 0, y: HEIGHT - 26, width: POST, height: 26, class: 'skirting' }));
  let last = LINE;
  for (const r of rungs(game, deepest)) {
    const at = y(r.gap);
    svg.append(s('path', { d: `M${POST - 7} ${at}h7`, class: 'rung' }));
    if (at - last < 15) continue;
    last = at;
    svg.append(s('text', { x: POST - 12, y: at + 4, class: 'rung-name' }, shortStart(game, r.step)));
  }
  const stroke = (at, colour, seed, faint, long) => s('path', { class: 'pencil', stroke: colour, opacity: faint ? 0.5 : 1,
    d: `M${POST + 9} ${at + wobble(seed, 1)}q${long / 2} ${wobble(seed, 2) * 2.5} ${long} ${wobble(seed, 3) * 1.6}` });
  const owner = players.find(p => p.id === line);
  svg.append(s('path', { class: 'pencil line', stroke: '#333', d: `M${POST + 9} ${LINE}h126` }),
    s('text', { x: POST + 12, y: LINE - 6, class: 'hand', fill: '#333' }, `${owner?.name ?? ''}’s line`));

  // Newest marks matter most: they get their words first, the others where there is room.
  const taken = [LINE - 10], newest = new Map(marks.map(m => [m.id, m]));
  const order = [...newest.values(), ...marks.filter(m => newest.get(m.id) !== m && m.dared).reverse(),
    ...marks.filter(m => newest.get(m.id) !== m && !m.dared).reverse()];
  for (const m of order) {
    const p = players.find(q => q.id === m.id), at = y(m.gap), now = newest.get(m.id) === m;
    svg.append(stroke(at, p.colour, m.at / 1e7 + m.gap, !now, now ? 60 : 34));
    if (taken.some(t => Math.abs(t - at) < 17)) continue;
    taken.push(at);
    svg.append(s('text', { x: POST + (now ? 72 : 47), y: at + 5, class: now ? 'hand now' : 'hand', fill: p.colour, opacity: now ? 1 : 0.75 },
      now ? `${p.name}${m.dared ? ' ★' : ''}` : `${m.dared ? '★ ' : ''}${day(m.at).slice(0, -3)}`));
  }
  return svg;
}

export function inWords({ game, marks, players, line }) {
  const owner = players.find(p => p.id === line).name;
  const need = (name, step) => step > 0 ? `needs ${shortStart(game, step)}` : step < 0
    ? `gives ${owner} ${shortStart(game, -step)}` : 'needs no head start';
  return h('ul.words', players.filter(p => p.id !== line && marks.some(m => m.id === p.id)).map(p => {
    const mine = marks.filter(m => m.id === p.id), first = mine[0], now = mine.at(-1), stars = mine.filter(m => m.dared).length;
    return h('li', h('b', { style: `color:${p.colour}` }, p.name), ` ${need(p.name, now.step)} against ${owner} now`,
      first.step !== now.step ? `; on ${day(first.at)} ${need('', first.step).replace('needs', 'it was').replace('gives', 'they gave').replace('it was no head start', 'it was none')}` : '', '.',
      stars ? ` ${stars === 1 ? 'One star' : stars + ' stars'}: won with less than was fair.` : '');
  }));
}
