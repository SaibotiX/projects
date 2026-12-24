import { pick, shuffled } from '../web/engines/common.js';

// Ludo for two, sitting opposite, on a track of 40 with four places at home. A six brings a piece out
// and rolls again; with nothing on the track there are three tries. A piece: -1 in the yard, 0-39 on its
// own way round, 40-43 home. clever: takes, runs from danger, then moves the front piece; the chance of
// playing any legal move instead is slip.
export function playLudo({ pieces, slips, turn }, random) {
  const men = pieces.map(p => [...p]);
  const spot = (side, x) => (x + side * 20) % 40;
  for (let n = 0; n < 5000; n++) {
    const mine = men[turn], theirs = men[1 - turn];
    let tries = mine.some(x => x >= 0 && x < 40) ? 1 : 3, roll;
    do roll = 1 + Math.floor(random() * 6); while (roll < 6 && --tries > 0);
    const legal = mine.map((x, i) => [i, x < 0 ? (roll === 6 ? 0 : -1) : x + roll])
      .filter(([, to]) => to >= 0 && to < 44 && !mine.includes(to));
    const out = legal.filter(([i]) => mine[i] < 0);
    const choice = out.length ? out : legal;
    if (choice.length) {
      const hits = to => to < 40 ? theirs.findIndex(x => x >= 0 && x < 40 && spot(1 - turn, x) === spot(turn, to)) : -1;
      const danger = x => x >= 0 && x < 40 && theirs.some(y => y >= 0 && y < 40
        && [1, 2, 3, 4, 5, 6].includes((spot(turn, x) - spot(1 - turn, y) + 40) % 40)
        && y + ((spot(turn, x) - spot(1 - turn, y) + 40) % 40) < 40);
      const value = ([i, to]) => (hits(to) >= 0 ? 100 + theirs[hits(to)] : 0) + (danger(mine[i]) ? 15 + mine[i] / 2 : 0)
        - (danger(to) ? 15 + to / 2 : 0) + (to > 39 && mine[i] < 40 ? 20 : 0) + to / 10;
      const [i, to] = random() < slips[turn] ? pick(choice, random)
        : choice.reduce((a, b) => value(b) > value(a) ? b : a);
      const h = hits(to);
      if (h >= 0) theirs[h] = -1;
      mine[i] = to;
      if (mine.every(x => x > 39)) return turn === 0 ? 1 : 0;
    }
    if (roll < 6) turn = 1 - turn;
  }
  return 0.5;
}

// Crazy eights for two with 52 cards: follow suit or rank, an eight goes on anything and names a suit,
// whoever cannot play draws one card. A card is suit * 13 + rank; rank 6 is the eight.
export function playEights({ hands, slips, turn }, random) {
  let pile = shuffled([...Array(52).keys()], random), used = [];
  const held = hands.map(n => pile.splice(0, n));
  let top = pile.pop(), suit = Math.floor(top / 13), idle = 0;
  while (idle < 4) {
    const hand = held[turn], fits = c => c % 13 === 6 || Math.floor(c / 13) === suit || c % 13 === top % 13;
    if (!hand.some(fits)) {
      if (!pile.length) { pile = shuffled(used, random); used = []; }
      if (pile.length) { hand.push(pile.pop()); }
    }
    const can = hand.filter(fits);
    if (can.length) {
      idle = 0;
      const wild = random() < slips[turn], count = s => hand.filter(c => Math.floor(c / 13) === s && c % 13 !== 6).length;
      const plain = can.filter(c => c % 13 !== 6);
      const card = wild ? pick(can, random)
        : (plain.length ? plain : can).reduce((a, b) => count(Math.floor(b / 13)) > count(Math.floor(a / 13)) ? b : a);
      hand.splice(hand.indexOf(card), 1);
      if (!hand.length) return turn === 0 ? 1 : 0;
      used.push(top); top = card; suit = Math.floor(card / 13);
      if (card % 13 === 6) suit = wild ? pick([0, 1, 2, 3], random)
        : [0, 1, 2, 3].reduce((a, b) => count(b) > count(a) ? b : a);
    } else idle++;
    turn = 1 - turn;
  }
  return 0.5;
}

// Chance that side 0 wins a rally game to 11, two points clear, when it takes each point with chance p
// and starts with the given points.
export function rallyChance(p, a, b) {
  const deuce = p * p / (p * p + (1 - p) * (1 - p)), memo = new Map();
  const from = (x, y) => {
    if (x === 11 && y < 10) return 1;
    if (y === 11 && x < 10) return 0;
    if (x >= 10 && y >= 10) return deuce;
    const key = x * 20 + y;
    if (!memo.has(key)) memo.set(key, p * from(x + 1, y) + (1 - p) * from(x, y + 1));
    return memo.get(key);
  };
  return from(a, b);
}
