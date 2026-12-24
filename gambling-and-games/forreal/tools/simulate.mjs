// Lets computer players of unequal strength play each game many times with every head start, and writes
// web/ladders.js: what each head start is worth. Usage: node tools/simulate.mjs [game ...]
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import { randomFrom, playOut } from '../web/engines/common.js';
import { four, start as fourStart, PRESET } from '../web/engines/four.js';
import { playMemory } from '../web/engines/memory.js';
import { draughts, start as draughtsStart } from './draughts.js';
import { morris, start as morrisStart } from './morris.js';
import { chess, start as chessStart } from './chess.js';
import { playLudo, playEights, rallyChance } from './lucky.js';

// Side 0 is the weaker player, who gets the head start. Levels go from nearly equal to beginner.
const slips = (depth, list) => [{ depth, slip: 0.02 }, list.map(([d, slip]) => ({ depth: d, slip }))];
const board = (game, begin, limit) => (step, weak, strong, turn, random) =>
  playOut(game, begin(step, turn), [weak, strong], random, limit);
const fourBegin = (step, turn) => {
  const stones = [0, 1, 2, 2, 3][step];
  const s = fourStart(stones ? 1 : turn, step >= 3 ? 1 : -1);
  PRESET.slice(0, stones).forEach(c => { s.cells[c] = 0; });
  return s;
};
const Q = [7, 3], R = [7, 0], R2 = [7, 7], N = [7, 1], N2 = [7, 6], F = [6, 5];
const PIECES = [[], [F], [N], [R], [R, N], [Q], [Q, R], [Q, R, R2], [Q, R, R2, N, N2]];
const LUDO = [[-1, -1, -1, -1], [0, -1, -1, -1], [0, 10, -1, -1], [43, -1, -1, -1], [43, 42, -1, -1], [43, 42, 41, -1]];

const GAMES = {
  memory: { steps: 12, games: 3000, levels: [0.96, [0.93, 0.88, 0.78, 0.6]],
    play: (k, weak, strong, turn, random) => playMemory({ pairs: 24, starts: [k, 0], keeps: [weak, strong], turn }, random) },
  memory12: { steps: 7, games: 4000, levels: [1, [0.95, 0.88, 0.78, 0.6]],
    play: (k, weak, strong, turn, random) => playMemory({ pairs: 12, starts: [k, 0], keeps: [weak, strong], turn }, random) },
  four: { steps: 5, games: 200, levels: slips(4, [[4, 0.1], [2, 0.12], [2, 0.3], [1, 0.4]]), play: board(four, fourBegin, 60) },
  draughts: { steps: 7, games: 200, levels: slips(3, [[3, 0.08], [2, 0.12], [2, 0.3], [1, 0.4]]), play: board(draughts, draughtsStart, 150) },
  morris: { steps: 5, games: 200, levels: slips(2, [[2, 0.08], [2, 0.2], [1, 0.25], [1, 0.45]]),
    play: board(morris, (k, turn) => morrisStart([9, 9 - k], turn), 120) },
  chess: { steps: 9, games: 100, levels: slips(2, [[2, 0.08], [1, 0.1], [1, 0.25], [1, 0.5]]), play: board(chess, (k, turn) => chessStart(PIECES[k], turn), 160) },
  ludo: { steps: 6, games: 3000, levels: [0, [0.3, 0.6, 1]],
    play: (k, weak, strong, turn, random) => playLudo({ pieces: [LUDO[k], LUDO[0]], slips: [weak, strong], turn }, random) },
  eights: { steps: 5, games: 4000, levels: [0, [0.3, 0.6, 1]],
    play: (k, weak, strong, turn, random) => playEights({ hands: [7 - k, 7], slips: [weak, strong], turn }, random) },
  rally: { steps: 9, levels: [0, [0.45, 0.4, 0.33, 0.25]], exact: (k, weak) => rallyChance(weak, k, 0) },
};

const logit = p => Math.log(p / (1 - p));

// Fits logit(chance) = value of the step - gap of the level, value of step 0 being 0. Cells near
// certainty carry little information and get little weight.
function fit(chances) {
  const levels = chances.length, steps = chances[0].length;
  const gap = Array(levels).fill(0), value = Array(steps).fill(0);
  for (let round = 0; round < 3000; round++) {
    for (let l = 0; l < levels; l++) {
      let a = 0, b = 0;
      chances[l].forEach((p, s) => { const w = p * (1 - p); a += w * (value[s] - logit(p)); b += w; });
      gap[l] = a / b;
    }
    for (let s = 1; s < steps; s++) {
      let a = 0, b = 0;
      chances.forEach((row, l) => { const p = row[s], w = p * (1 - p); a += w * (logit(p) + gap[l]); b += w; });
      value[s] = a / b;
    }
  }
  let off = 0;
  chances.forEach((row, l) => row.forEach((p, s) => {
    off = Math.max(off, Math.abs(p - 1 / (1 + Math.exp(gap[l] - value[s]))));
  }));
  return { value, off };
}

const path = new URL('../web/ladders.js', import.meta.url);
const round = (x, n = 1000) => Math.round(x * n) / n;
const saved = () => existsSync(path) ? JSON.parse(readFileSync(path, 'utf8').split('LADDERS = ')[1].replace(/;\s*$/, '')) : {};
for (const name of process.argv.length > 2 ? process.argv.slice(2) : Object.keys(GAMES)) {
  const g = GAMES[name], [strong, weaks] = g.levels, random = randomFrom(20261223), began = Date.now();
  const raw = [strong, ...weaks].map(weak => Array.from({ length: g.steps }, (_, k) => {
    if (g.exact) return g.exact(k, weak || 0.5);
    let won = 0;
    for (let n = 0; n < g.games; n++) won += g.play(k, weak, strong, n % 2, random);
    return won / g.games;
  }));
  const n = g.games ?? 1e6;
  const { value, off } = fit(raw.map(row => row.map(p => (p * n + 1) / (n + 2))));
  const old = saved();
  old[name] = { value: value.map(v => round(v, 100)), alone: raw.slice(1).map(row => round(row[0])), games: g.games ?? null };
  console.log(name, Math.round((Date.now() - began) / 1000) + 's', 'values', old[name].value.join(' '), 'worst misfit', round(off));
  raw.forEach(row => console.log('   ', row.map(p => p.toFixed(2)).join(' ')));
  writeFileSync(path, '// Made by tools/simulate.mjs; do not edit. value: what each head start is worth, in log-odds.\n'
    + '// alone: how often weaker computer players win with no head start, from nearly equal to beginner.\n'
    + '// games: played per cell, null where it was calculated exactly.\nexport const LADDERS = ' + JSON.stringify(old, null, 1) + ';\n');
}
