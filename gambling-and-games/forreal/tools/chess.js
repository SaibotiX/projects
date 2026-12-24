// Chess for estimating head starts: all moves except castling and capturing in passing; a pawn that
// arrives becomes a queen. Lower values of a search end in captures being played out. Pieces are 1 pawn,
// 2 knight, 3 bishop, 4 rook, 5 queen, 6 king; negative for side 1. Board of 10 by 12, 99 off board.
const WORTH = [0, 100, 310, 325, 500, 950, 0];
const DIRS = { 2: [21, 19, 12, 8, -21, -19, -12, -8], 3: [11, 9, -11, -9], 4: [10, 1, -10, -1],
  5: [11, 9, -11, -9, 10, 1, -10, -1], 6: [11, 9, -11, -9, 10, 1, -10, -1] };
const at = (r, c) => 21 + r * 10 + c;

// missing: squares of side 1 emptied before the start, given as [row, column]
export function start(missing, turn) {
  const b = Array(120).fill(99), back = [4, 2, 3, 5, 6, 3, 2, 4];
  for (let c = 0; c < 8; c++) {
    for (let r = 2; r < 6; r++) b[at(r, c)] = 0;
    b[at(0, c)] = back[c]; b[at(1, c)] = 1; b[at(6, c)] = -1; b[at(7, c)] = -back[c];
  }
  for (const [r, c] of missing) b[at(r, c)] = 0;
  return { b, turn };
}

function hit(b, sq, by) {
  for (const d of by > 0 ? [-11, -9] : [11, 9]) if (b[sq + d] === by) return true;
  for (const d of DIRS[2]) if (b[sq + d] === 2 * by) return true;
  for (const d of DIRS[5]) {
    let t = sq + d;
    if (b[t] === 6 * by) return true;
    while (b[t] === 0) t += d;
    const x = b[t] * by;
    if (b[t] !== 99 && (x === 5 || x === (Math.abs(d) === 10 || Math.abs(d) === 1 ? 4 : 3))) return true;
  }
  return false;
}

export const chess = {
  moves(s) {
    if (s.list) return s.list;
    const me = s.turn === 0 ? 1 : -1, out = [];
    const add = (from, to) => {
      const b = s.b.slice(), took = Math.abs(b[to]);
      const v = b[from];
      b[to] = v === me && (to > 90 || to < 30) ? 5 * me : v;
      b[from] = 0;
      if (!hit(b, b.indexOf(6 * me), -me)) out.push({ b, took: WORTH[took] ?? 0 });
    };
    for (let i = 21; i < 99; i++) {
      const v = s.b[i];
      if (v === 99 || v * me <= 0) continue;
      const kind = Math.abs(v);
      if (kind === 1) {
        const f = 10 * me;
        if (s.b[i + f] === 0) {
          add(i, i + f);
          if ((me > 0 ? i < 40 : i > 80) && s.b[i + 2 * f] === 0) add(i, i + 2 * f);
        }
        for (const t of [i + f + 1, i + f - 1]) if (s.b[t] !== 99 && s.b[t] * me < 0) add(i, t);
      } else for (const d of DIRS[kind]) for (let t = i + d; s.b[t] !== 99; t += d) {
        if (s.b[t] * me > 0) break;
        add(i, t);
        if (s.b[t] || kind === 2 || kind === 6) break;
      }
    }
    return s.list = out.sort((x, y) => y.took - x.took);
  },
  play: (s, m) => ({ b: m.b, turn: 1 - s.turn, took: m.took }),
  over(s) {
    if (chess.moves(s).length) return null;
    const me = s.turn === 0 ? 1 : -1;
    return hit(s.b, s.b.indexOf(6 * me), -me) ? -1 : 0;
  },
  judge(s) {
    let v = 0;
    for (let i = 21; i < 99; i++) {
      const x = s.b[i];
      if (!x || x === 99) continue;
      const r = Math.floor((i - 21) / 10), c = (i - 21) % 10, kind = Math.abs(x);
      const mid = 3.5 - Math.max(Math.abs(r - 3.5), Math.abs(c - 3.5));
      const bonus = kind === 1 ? 6 * (x > 0 ? r : 7 - r) : kind === 6 ? 0 : 6 * mid;
      v += Math.sign(x) * (WORTH[kind] + bonus);
    }
    return s.turn === 0 ? v : -v;
  },
  // Long games are called by what stands on the board: a rook's worth ahead has won.
  call(s) {
    const v = chess.judge({ ...s, turn: 0 });
    return v > 450 ? 1 : v < -450 ? 0 : 0.5;
  },
};
