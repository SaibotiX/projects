// How strong each player is at one game, learnt from who won with which head start.
//
// Every player has a strength in log-odds, and every head start is worth something on the same scale
// (ladders.js). The chance to win is each player's share of e^(strength + head start). After a game each
// strength moves towards what happened, more while little is known; time adds doubt, as children grow.
// Games decided by points use the points themselves: strength is then the usual lead in points.

const DAY = 86400000;
const PRIOR = { best: [0, 0.3], even: [-0.2, 0.5], sometimes: [-1.5, 1.2], never: [-3, 3] };
const POINT_PRIOR = { best: [0, 0.05], even: [-0.02, 0.08], sometimes: [-0.15, 0.15], never: [-0.35, 0.25] };

export function chances(totals) {
  const top = Math.max(...totals), e = totals.map(t => Math.exp(t - top));
  const sum = e.reduce((a, b) => a + b, 0);
  return e.map(x => x / sum);
}

const mean = list => list.reduce((a, b) => a + b, 0) / list.length;
const worth = (game, step) => step < 0 ? 0 : game.value[Math.min(step, game.value.length - 1)];

// Points as they count for strength: more is better, also where the fewest points win.
export const counted = (game, score) => game.fewest ? -score : score;

export function winners(game, record) {
  if (!game.points) return record.won;
  const totals = record.players.map(p => counted(game, p.score) + p.step);
  const top = Math.max(...totals);
  return record.players.filter((p, i) => totals[i] === top).map(p => p.id);
}

// Replays the records of one game, oldest first, and calls `after` with the strengths behind each.
export function learn(game, guesses, records, after = () => {}) {
  const know = new Map();
  let last = null, noise = game.points ? { sum: 4 * (0.2 * game.typical) ** 2, n: 4 } : null;
  const get = id => {
    if (!know.has(id)) {
      const [m, v] = (game.points ? POINT_PRIOR : PRIOR)[guesses[id] ?? 'even'];
      const unit = game.points ? game.typical : 1;
      know.set(id, { m: m * unit, v: game.points ? (v * unit) ** 2 : v, games: 0 });
    }
    return know.get(id);
  };
  for (const id of Object.keys(guesses)) get(id);
  for (const record of records) {
    const days = last === null ? 0 : Math.max(0, Math.min(90, (record.at - last) / DAY));
    last = record.at;
    const drift = (0.01 + 0.006 * days) * (game.points ? (0.1 * game.typical) ** 2 : 1);
    for (const k of know.values()) k.v += drift;
    const at = record.players.map(p => get(p.id));
    if (game.points) {
      const scores = record.players.map(p => counted(game, p.score));
      const level = mean(at.map((k, i) => scores[i] - k.m)), s2 = noise.sum / noise.n;
      at.forEach((k, i) => {
        const off = scores[i] - level - k.m;
        noise.sum += off * off; noise.n += 1;
        const gain = k.v / (k.v + s2);
        k.m += gain * off; k.v *= 1 - gain; k.games++;
      });
    } else {
      const p = chances(at.map((k, i) => k.m + worth(game, record.players[i].step)));
      at.forEach((k, i) => {
        const share = record.won.includes(record.players[i].id) ? 1 / record.won.length : 0;
        k.v = 1 / (1 / k.v + p[i] * (1 - p[i]));
        k.m += k.v * (share - p[i]); k.games++;
      });
    }
    after(record, know);
  }
  return { know, get, spread: noise ? Math.sqrt(noise.sum / noise.n) : null };
}

const nearest = (game, gap) => game.value.reduce((best, v, i) =>
  Math.abs(v - gap) < Math.abs(game.value[best] - gap) ? i : best, 0);

export const roundTo = game => game.typical >= 400 ? 10 : game.typical >= 100 ? 5 : 1;

// The head start that closes a gap. A start used before stays until another is clearly better.
export function stepFor(game, gap, before = null) {
  if (game.points) return Math.max(0, Math.round(gap / roundTo(game)) * roundTo(game));
  if (gap <= 0) return 0;
  const step = nearest(game, gap);
  if (before !== null && before < game.value.length
    && Math.abs(game.value[before] - gap) <= Math.abs(game.value[step] - gap) + 0.12) return before;
  return step;
}

// Tonight's head starts for the players at the table: the strongest gets none.
export function advise(game, guesses, records, ids) {
  const { get } = learn(game, guesses, records);
  const m = ids.map(id => get(id).m), top = Math.max(...m);
  const lastSame = [...records].reverse().find(r => r.players.length === ids.length && r.players.every(p => ids.includes(p.id)));
  return ids.map((id, i) => ({ id,
    step: m[i] === top ? 0 : stepFor(game, top - m[i], lastSame?.players.find(p => p.id === id).step ?? null) }));
}

// Each player's chance to win with these head starts.
export function outlook(game, guesses, records, starts) {
  const { get, spread } = learn(game, guesses, records);
  // For points: the usual logistic stand-in for the difference of two normal results.
  const scale = game.points ? 1.7 / (spread * Math.SQRT2) : 1;
  return chances(starts.map(({ id, step }) => (get(id).m + (game.points ? step : worth(game, step))) * scale));
}

export const MEASURED = 3;

// Pencil marks for the door frame: how far each player is from the one whose line it is. A mark goes up
// after three games, and again whenever the head start that would be fair has changed.
export function marks(game, guesses, records, lineId) {
  const out = [], before = new Map();
  learn(game, guesses, records, (record, know) => {
    for (const { id, step, advised } of record.players) {
      const me = know.get(id), line = know.get(lineId);
      if (id === lineId || !line || me.games < MEASURED) continue;
      const gap = line.m - me.m, size = stepFor(game, Math.abs(gap), before.has(id) ? Math.abs(before.get(id)) : null);
      const signed = gap < 0 ? -size : size;
      const dared = step < advised && winners(game, record).includes(id);
      if (!before.has(id) || signed !== before.get(id) || dared)
        out.push({ id, at: record.at, gap, step: signed, dared });
      before.set(id, signed);
    }
  });
  return out;
}
