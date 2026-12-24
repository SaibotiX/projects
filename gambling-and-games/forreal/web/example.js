import { randomFrom } from './engines/common.js';
import { advise, chances } from './model.js';
import { GAMES } from './games.js';

// The family on the first screen is made up: a child who really gets better, game by game, plays
// against Dad with whatever head start the program advises.
export function exampleFamily(now = Date.now()) {
  const game = GAMES[0], random = randomFrom(7), guesses = { mia: 'never', dad: 'best' }, records = [];
  const GAMES_PLAYED = 34;
  for (let i = 0; i < GAMES_PLAYED; i++) {
    const starts = advise(game, guesses, records, ['mia', 'dad']);
    const real = [-3.3 + 2.7 * (i / GAMES_PLAYED), 0];
    const p = chances(starts.map((x, k) => real[k] + game.value[x.step]));
    records.push({ id: 'e' + i, game: 'memory', at: now - (GAMES_PLAYED - i) * 8 * 86400000,
      players: starts.map(x => ({ ...x, advised: x.step })), won: [random() < p[0] ? 'mia' : 'dad'] });
  }
  return { game, guesses, records, line: 'dad',
    players: [{ id: 'mia', name: 'Mia', colour: '#b3372f' }, { id: 'dad', name: 'Dad', colour: '#2b5fa8' }] };
}
