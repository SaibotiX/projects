// All arithmetic of the round and of the tool. Amounts are plain numbers of coins.

export const PAIRS = 6;
export const SURE = 100 * 1.125 ** PAIRS;

export const start = () => ({ wild: 50, calm: 50 });
export const total = g => g.wild + g.calm;

/** One slip: true doubles the wild glass, false halves it. */
export const slip = (g, up) => ({ wild: up ? g.wild * 2 : g.wild / 2, calm: g.calm });

/** The open tap: `share` of the whole ends in the wild glass. */
export const level = (g, share = 0.5) => ({ wild: total(g) * share, calm: total(g) * (1 - share) });

export const isLevel = (g, share = 0.5) =>
  Math.abs(g.wild - total(g) * share) < 1e-9 * Math.max(1, total(g));

/** How high the water stands. Glass widths are 2 x share, so level water means the wanted shares. */
export const heights = (g, share = 0.5) => ({ wild: g.wild / (2 * share), calm: g.calm / (2 * (1 - share)) });

/** Six of each in a random order; `below(n)` gives an even random whole number under n. */
export function shuffled(below) {
  const slips = Array.from({ length: 2 * PAIRS }, (_, i) => i < PAIRS);
  for (let i = slips.length - 1; i > 0; i--) {
    const j = below(i + 1);
    [slips[i], slips[j]] = [slips[j], slips[i]];
  }
  return slips;
}

/** Even, because draws from the uneven rest of 2^32 are thrown away. */
export function below(n) {
  const box = new Uint32Array(1), limit = 2 ** 32 - (2 ** 32 % n);
  do crypto.getRandomValues(box); while (box[0] >= limit);
  return box[0] % n;
}

/** The note that is sealed before the first slip: + doubles, - halves, then random letters. */
export function note(slips) {
  const salt = crypto.getRandomValues(new Uint8Array(12));
  return slips.map(up => (up ? '+' : '-')).join('') + ' ' + Array.from(salt, b => b.toString(16).padStart(2, '0')).join('');
}

export async function seal(text) {
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('');
}
