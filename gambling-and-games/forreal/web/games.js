import { LADDERS } from './ladders.js';

// The games. A step of a ladder has a short name for the door frame and a sentence for the table, where
// a is who gets the head start and b the strongest player. The worth of each step is in ladders.js.
const n = (k, one, many = one + 's') => `${k} ${k === 1 ? one : many}`;
const turns = 'Nobody gets a head start. Take turns at beginning, or draw lots.';
const none = { short: 'no start', say: () => turns };

const ALL = [
  { id: 'memory', name: 'Memory', about: 'pairs of cards, face down', max: 4,
    setup: 'Use 24 pairs.', pair: ['forgets 7 of 100 cards from one turn to the next', 'forgets 4 cards of 10 from one turn to the next'],
    steps: [none, ...Array.from({ length: 11 }, (_, i) => ({ short: n(i + 1, 'pair'),
      say: a => `Before you lay the cards out, take out ${n(i + 1, 'pair')} and put ${i ? 'them' : 'it'} in front of ${a}. ${i ? 'They count' : 'It counts'} as won.` }))] },
  { id: 'four', name: 'Four in a row', about: 'stones dropped into a standing grid', max: 2,
    pair: ['looks as far ahead, but plays 1 move in 10 blindly', 'looks one move ahead and plays 4 moves in 10 blindly'],
    steps: [none, { short: 'begins', say: a => `${a} begins.` },
      { short: '2 stones', say: (a, b) => `${a} first drops two stones, in the middle and in the second row from the left. Then ${b} begins.` },
      { short: '2 stones, no slants', say: (a, b) => `${a} first drops two stones, in the middle and in the second row from the left. Then ${b} begins, and slanting rows do not count for ${b}.` },
      { short: '3 stones, no slants', say: (a, b) => `${a} first drops three stones, in the middle and in the second row from either side. Then ${b} begins, and slanting rows do not count for ${b}.` }] },
  { id: 'draughts', name: 'Draughts', about: 'or checkers, on 8 by 8 squares', max: 2,
    pair: ['looks as far ahead, but plays 8 moves in 100 blindly', 'looks one move ahead and plays 4 moves in 10 blindly'],
    steps: [none, ...Array.from({ length: 6 }, (_, i) => ({ short: n(i + 1, 'man', 'men'),
      say: (a, b) => `${b} takes ${n(i + 1, 'man', 'men')} off the board before the start, from the back row${i > 3 ? ' and then from the middle one' : ''}.` }))] },
  { id: 'morris', name: 'Nine men’s morris', about: 'or mills, three in a line take a man', max: 2,
    pair: ['looks as far ahead, but plays 8 moves in 100 blindly', 'looks one move ahead and plays almost every second move blindly'],
    steps: [none, ...[8, 7, 6, 5].map(k => ({ short: `${k} against 9`, say: (a, b) => `${b} plays with ${k} men, ${a} with all nine.` }))] },
  { id: 'chess', name: 'Chess', about: 'pieces taken off before the start', max: 2,
    pair: ['looks as far ahead, but plays 8 moves in 100 blindly', 'looks one move ahead and plays every second move blindly'],
    steps: [none, ...[['a pawn', 'the pawn in front of the king’s bishop'], ['a knight', 'one knight'], ['a rook', 'one rook'],
      ['rook and knight', 'one rook and one knight'], ['the queen', 'the queen'], ['queen and rook', 'the queen and one rook'],
      ['queen and rooks', 'the queen and both rooks'], ['only bishops left', 'the queen, both rooks and both knights']]
      .map(([short, long]) => ({ short, say: (a, b) => `${b} plays without ${long}.` }))] },
  { id: 'ludo', name: 'Ludo', about: 'or Mensch ärgere dich nicht', max: 4,
    pair: ['moves any piece 3 times in 10', 'moves any piece, without thinking'],
    steps: [none, { short: '1 out', say: a => `One piece of ${a}’s already stands on its starting square.` },
      { short: '2 out', say: a => `Two pieces of ${a}’s are already on the track: one on its starting square, one ten squares on.` },
      ...[1, 2, 3].map(k => ({ short: `${k} home`, say: a => `${n(k, 'piece')} of ${a}’s ${k === 1 ? 'is' : 'are'} already home, at the far end.` }))] },
  { id: 'eights', name: 'Crazy eights', about: 'or Mau-Mau, and much like Uno', max: 4, setup: 'Seven cards each.',
    pair: ['plays any card that fits 3 times in 10', 'plays any card that fits, without thinking'],
    steps: [none, ...[6, 5, 4, 3].map(k => ({ short: `${k} cards`, say: a => `${a} is dealt only ${k} cards, everybody without a head start gets seven.` }))] },
  { id: 'rally', name: 'Table tennis', about: 'or badminton, to 11 points', max: 2,
    pair: ['wins 45 points of 100', 'wins 25 points of 100'],
    steps: [none, ...Array.from({ length: 8 }, (_, i) => ({ short: `${i + 1} : 0`, say: a => `Start the count at ${i + 1} to 0 for ${a}.` }))] },
];
// Only games whose head starts have been measured (tools/simulate.mjs) are offered.
export const GAMES = ALL.filter(g => LADDERS[g.id]).map(g => ({ ...g, value: LADDERS[g.id].value, alone: LADDERS[g.id].alone }));
const measured = id => GAMES.find(g => g.id === id);

// Games against the machine use the same ladders on smaller tables.
export const MACHINE_GAMES = {
  memory: { ...measured('memory'), id: 'machine-memory', value: LADDERS.memory12.value, steps: measured('memory').steps.slice(0, 7) },
  ...(measured('four') ? { four: { ...measured('four'), id: 'machine-four' } } : {}),
};

// A game of the family's own. With points, the start is points; without, the steps are their own words,
// and until games are played each is taken to be worth as much as the one before.
const EVEN_STEP = 0.7;
export function ownGame({ id, name, points, typical, fewest, steps }) {
  if (points) return { id, name, about: fewest ? 'fewest points win' : 'most points win', max: 8, points, typical, fewest, own: true };
  return { id, name, about: 'with head starts of your own', max: 8, own: true,
    value: [0, ...steps.map((_, i) => EVEN_STEP * (i + 1))],
    steps: [none, ...steps.map(text => ({ short: text, say: a => `${a} gets: ${text}.` }))] };
}

export const shortStart = (game, step) => game.points ? (step ? n(step, 'point') : 'no start') : game.steps[step].short;

export function sayStart(game, step, a, b) {
  if (!game.points) return game.steps[step].say(a, b);
  if (!step) return 'Nobody gets a head start.';
  return game.fewest ? `At the end, ${n(step, 'point is', 'points are')} taken off what ${a} has.`
    : `${a} starts with ${n(step, 'point')}.`;
}
