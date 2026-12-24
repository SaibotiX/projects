// Shared by the game engines. A random source is a function returning [0,1).
export function randomFrom(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const pick = (list, random) => list[Math.floor(random() * list.length)];

export function shuffled(list, random) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

// A computer player for board games: looks `depth` moves ahead, and with chance `slip` plays any
// legal move instead, as a beginner overlooks things. `game` supplies moves, play and judge; judge
// gives the value for the side to move.
export function chooseMove(game, state, { depth, slip }, random) {
  const moves = game.moves(state);
  if (moves.length < 2 || random() < slip) return pick(moves, random);
  let best = -Infinity, found = moves[0];
  for (const move of shuffled(moves, random)) {
    const value = -search(game, game.play(state, move), depth - 1, -Infinity, -best);
    if (value > best) { best = value; found = move; }
  }
  return found;
}

function search(game, state, depth, alpha, beta) {
  const over = game.over(state);
  if (over !== null) return over === 0 ? 0 : over * (10000 + depth);
  if (depth <= 0 && !(game.restless?.(state) && depth > -4)) return game.judge(state);
  for (const move of game.moves(state)) {
    const value = -search(game, game.play(state, move), depth - 1, -beta, -alpha);
    if (value >= beta) return value;
    if (value > alpha) alpha = value;
  }
  return alpha;
}

// Plays one game to the end. sides[0] and sides[1] are computer players. Returns the share of the win
// that side 0 gets: 1, 0 or 0.5.
export function playOut(game, state, sides, random, limit) {
  for (let ply = 0; ply < limit; ply++) {
    const over = game.over(state);
    if (over !== null) return over === 0 ? 0.5 : (over > 0) === (state.turn === 0) ? 1 : 0;
    state = game.play(state, chooseMove(game, state, sides[state.turn], random));
  }
  return game.call ? game.call(state) : 0.5;
}
