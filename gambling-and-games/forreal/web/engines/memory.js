import { pick, shuffled } from './common.js';

// The pairs game. A computer player keeps each card it has seen with chance `keep` from one turn to
// the next; keep 1 never forgets.
export const deal = (pairs, random) =>
  shuffled([...Array(pairs).keys(), ...Array(pairs).keys()], random);

// What a player with this memory turns over: `known` maps position to picture. `first` is the card
// already turned in this turn, or null.
export function chooseCard(cards, gone, known, first, random) {
  const open = [...cards.keys()].filter(i => !gone.has(i) && i !== first);
  const fresh = open.filter(i => !known.has(i));
  if (first !== null) {
    const mate = open.find(i => known.get(i) === cards[first]);
    return mate ?? pick(fresh.length ? fresh : open, random);
  }
  const seen = new Map();
  for (const i of open) if (known.has(i)) {
    if (seen.has(known.get(i))) return i;
    seen.set(known.get(i), i);
  }
  return pick(fresh.length ? fresh : open, random);
}

export function forget(known, keep, random) {
  for (const i of [...known.keys()]) if (random() > keep) known.delete(i);
}

export function playMemory({ pairs, starts, keeps, turn }, random) {
  const cards = deal(pairs - starts[0] - starts[1], random);
  const gone = new Set(), known = [new Map(), new Map()], won = [...starts];
  while (gone.size < cards.length) {
    const a = chooseCard(cards, gone, known[turn], null, random);
    known.forEach(k => k.set(a, cards[a]));
    const b = chooseCard(cards, gone, known[turn], a, random);
    known.forEach(k => k.set(b, cards[b]));
    if (cards[a] === cards[b]) {
      won[turn]++;
      for (const i of [a, b]) { gone.add(i); known.forEach(k => k.delete(i)); }
    } else {
      known.forEach((k, i) => forget(k, keeps[i], random));
      turn = 1 - turn;
    }
  }
  return won[0] === won[1] ? 0.5 : won[0] > won[1] ? 1 : 0;
}
