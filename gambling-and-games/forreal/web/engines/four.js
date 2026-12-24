// Four in a row on 7 columns and 6 rows. cells: -1 empty, else the side. In a state, noDiagonal is the
// side whose slanting rows do not count, or -1.
const LINES = [];
for (let r = 0; r < 6; r++) for (let c = 0; c < 7; c++)
  for (const [dr, dc] of [[0, 1], [1, 0], [1, 1], [1, -1]]) {
    const cells = [0, 1, 2, 3].map(i => [r + dr * i, c + dc * i]);
    if (cells.every(([y, x]) => y < 6 && x >= 0 && x < 7))
      LINES.push({ cells: cells.map(([y, x]) => y * 7 + x), slanted: dr !== 0 && dc !== 0 });
  }
const THROUGH = Array.from({ length: 42 }, (_, i) => LINES.filter(l => l.cells.includes(i)));
const ORDER = [3, 2, 4, 1, 5, 0, 6];

export const start = (turn = 0, noDiagonal = -1) =>
  ({ cells: Array(42).fill(-1), turn, noDiagonal });

export const landing = (cells, column) => {
  for (let r = 0; r < 6; r++) if (cells[r * 7 + column] < 0) return r * 7 + column;
  return -1;
};

// `last` is the cell filled last; before any move all lines are looked at.
export const winningLine = s => (s.last === undefined ? LINES : THROUGH[s.last]).find(({ cells: [a, b, c, d], slanted }) => {
  const w = s.cells[a];
  return w >= 0 && w === s.cells[b] && w === s.cells[c] && w === s.cells[d]
    && !(slanted && s.noDiagonal === w);
});

export const four = {
  moves: s => ORDER.filter(c => s.cells[35 + c] < 0),
  play(s, column) {
    const cells = s.cells.slice(), last = landing(cells, column);
    cells[last] = s.turn;
    return { cells, last, turn: 1 - s.turn, noDiagonal: s.noDiagonal };
  },
  over(s) {
    const line = winningLine(s);
    if (line) return s.cells[line.cells[0]] === s.turn ? 1 : -1;
    return four.moves(s).length ? null : 0;
  },
  judge(s) {
    let value = 0;
    for (const { cells, slanted } of LINES) {
      let mine = 0, theirs = 0;
      for (const i of cells) if (s.cells[i] === s.turn) mine++; else if (s.cells[i] >= 0) theirs++;
      const side = mine ? s.turn : 1 - s.turn;
      if ((mine && theirs) || (slanted && side === s.noDiagonal)) continue;
      const n = mine || theirs;
      value += (mine ? 1 : -1) * (n === 3 ? 12 : n === 2 ? 3 : n);
    }
    return value;
  },
};

// Stones the weaker side puts down before the start: bottom row, never side by side.
export const PRESET = [3, 1, 5];
