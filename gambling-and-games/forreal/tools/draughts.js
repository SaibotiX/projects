// Draughts on 8 by 8 with 12 men each: men move and capture forwards, kings one step any way, captures
// are compulsory. cells: 0 empty, +1/+2 man/king of side 0, -1/-2 of side 1. Side 0 moves up.
const on = (r, c) => r >= 0 && r < 8 && c >= 0 && c < 8;
const dirs = v => Math.abs(v) === 2 ? [[1, 1], [1, -1], [-1, 1], [-1, -1]]
  : v > 0 ? [[1, 1], [1, -1]] : [[-1, 1], [-1, -1]];

export function start(missing, turn) {
  // missing: men taken off the back row of side 1 before the start
  const cells = Array(64).fill(0);
  for (let i = 0; i < 64; i++) {
    const r = i >> 3;
    if ((r + i) % 2 === 0) cells[i] = r < 3 ? 1 : r > 4 ? -1 : 0;
  }
  for (const i of [61, 59, 57, 63, 52, 50].slice(0, missing)) cells[i] = 0;
  return { cells, turn };
}

function captures(cells, i, v, path, out) {
  let any = false;
  const r = i >> 3, c = i & 7;
  for (const [dr, dc] of dirs(v)) {
    if (!on(r + 2 * dr, c + 2 * dc)) continue;
    const over = (r + dr) * 8 + c + dc, to = (r + 2 * dr) * 8 + c + 2 * dc;
    if (cells[over] * v >= 0 || cells[to] !== 0) continue;
    any = true;
    const next = cells.slice();
    next[i] = 0; next[over] = 0; next[to] = v;
    captures(next, to, v, [...path, to], out);
  }
  if (!any && path.length > 1) out.push({ cells });
}

const crown = cells => cells.map((v, i) => v === 1 && i > 55 ? 2 : v === -1 && i < 8 ? -2 : v);

export const draughts = {
  moves(s) {
    if (s.list) return s.list;
    const sign = s.turn === 0 ? 1 : -1, jumps = [], steps = [];
    for (let i = 0; i < 64; i++) {
      const v = s.cells[i];
      if (v * sign <= 0) continue;
      captures(s.cells, i, v, [i], jumps);
      if (jumps.length) continue;
      for (const [dr, dc] of dirs(v)) {
        const r = (i >> 3) + dr, c = (i & 7) + dc;
        if (!on(r, c) || s.cells[r * 8 + c]) continue;
        const cells = s.cells.slice();
        cells[i] = 0; cells[r * 8 + c] = v;
        steps.push({ cells });
      }
    }
    s.jumping = jumps.length > 0;
    return s.list = jumps.length ? jumps : steps;
  },
  play: (s, move) => ({ cells: crown(move.cells), turn: 1 - s.turn }),
  over: s => draughts.moves(s).length ? null : -1,
  restless: s => { draughts.moves(s); return s.jumping; },
  judge(s) {
    let v = 0;
    for (let i = 0; i < 64; i++) {
      const x = s.cells[i];
      if (x) v += x === 1 ? 100 + (i >> 3) * 3 : x === -1 ? -100 - (7 - (i >> 3)) * 3 : x * 80;
    }
    return s.turn === 0 ? v : -v;
  },
  call(s) {
    const v = draughts.judge({ ...s, turn: 0 });
    return v > 150 ? 1 : v < -150 ? 0 : 0.5;
  },
};
