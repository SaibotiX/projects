// Nine men's morris: place, then slide, jump with three men left; a row of three takes a man, not out
// of a row unless there is no other. A side with two men or no move has lost.
const MILLS = [[0,1,2],[3,4,5],[6,7,8],[9,10,11],[12,13,14],[15,16,17],[18,19,20],[21,22,23],
  [0,9,21],[3,10,18],[6,11,15],[1,4,7],[16,19,22],[8,12,17],[5,13,20],[2,14,23]];
const NEAR = Array.from({ length: 24 }, () => []);
for (const [a, b, c] of MILLS) { NEAR[a].push(b); NEAR[b].push(a, c); NEAR[c].push(b); }
const OF = Array.from({ length: 24 }, (_, i) => MILLS.filter(m => m.includes(i)));
const inMill = (cells, i) => OF[i].some(m => m.every(j => cells[j] === cells[i]));

export const start = (hands, turn) => ({ cells: Array(24).fill(-1), hands, turn });

export const morris = {
  moves(s) {
    if (s.list) return s.list;
    const out = [], me = s.turn, add = (cells, to, hands) => {
      if (!inMill(cells, to)) return out.push({ cells, hands });
      const theirs = [...cells.keys()].filter(i => cells[i] === 1 - me);
      const free = theirs.filter(i => !inMill(cells, i));
      if (!theirs.length) return out.push({ cells, hands });
      for (const i of free.length ? free : theirs) {
        const c = cells.slice(); c[i] = -1; out.push({ cells: c, hands });
      }
    };
    const empty = [...s.cells.keys()].filter(i => s.cells[i] < 0);
    if (s.hands[me] > 0) {
      const hands = s.hands.slice(); hands[me]--;
      for (const i of empty) { const c = s.cells.slice(); c[i] = me; add(c, i, hands); }
    } else {
      const mine = [...s.cells.keys()].filter(i => s.cells[i] === me);
      for (const i of mine) for (const j of mine.length === 3 ? empty : NEAR[i]) if (s.cells[j] < 0) {
        const c = s.cells.slice(); c[i] = -1; c[j] = me; add(c, j, s.hands);
      }
    }
    return s.list = out;
  },
  play: (s, m) => ({ cells: m.cells, hands: m.hands, turn: 1 - s.turn }),
  over(s) {
    const men = s.hands[s.turn] + s.cells.filter(x => x === s.turn).length;
    return men < 3 || !morris.moves(s).length ? -1 : null;
  },
  judge(s) {
    const n = [s.hands[0], s.hands[1]], room = [0, 0];
    s.cells.forEach((x, i) => {
      if (x < 0) return;
      n[x]++;
      for (const j of NEAR[i]) if (s.cells[j] < 0) room[x]++;
    });
    const me = s.turn;
    return 100 * (n[me] - n[1 - me]) + 4 * (room[me] - room[1 - me]);
  },
  call(s) {
    const n = [0, 1].map(k => s.hands[k] + s.cells.filter(x => x === k).length);
    return n[0] > n[1] + 1 ? 1 : n[1] > n[0] + 1 ? 0 : 0.5;
  },
};
