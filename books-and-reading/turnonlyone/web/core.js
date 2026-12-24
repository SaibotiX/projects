/* The rule of the game and the cutting of a text into pages. Knows nothing of the screen. */

export const TURNS = 3;

/** A round: how often each of the two books was turned. */
export const begin = () => ({ turned: [0, 0], kept: null });

/** Turns book 0 or 1 by one page. The third turn of a book ends the round. */
export function turn(round, which) {
  if (round.kept !== null) return round;
  const turned = round.turned.map((n, i) => (i === which ? n + 1 : n));
  return { turned, kept: turned[which] === TURNS ? which : null };
}

/** Two books of the pile, those seen least often first; `random` gives numbers from 0 to below 1. */
export function drawTwo(ids, seen, random) {
  const order = ids.map((id) => [seen[id] ?? 0, random(), id]);
  order.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return order.slice(0, 2).map((x) => x[2]);
}

/** A text as one long row of words, so that a place in it is a single number. */
export class Text {
  constructor(paras) {
    this.paras = paras.map((p) => {
      const heading = p.startsWith("# ");
      return { heading, verse: p.includes("\n"), words: (heading ? p.slice(2) : p).split(/ +/) };
    });
    this.starts = [];
    this.length = 0;
    for (const p of this.paras) {
      this.starts.push(this.length);
      this.length += p.words.length;
    }
  }

  /** The pieces of paragraphs between two places: what stands on one page. */
  slice(from, to) {
    const out = [];
    for (let i = this.paraAt(from); i < this.paras.length && this.starts[i] < to; i++) {
      const { heading, verse, words } = this.paras[i];
      const a = Math.max(0, from - this.starts[i]);
      const b = Math.min(words.length, to - this.starts[i]);
      out.push({ heading, verse, words: words.slice(a, b), begun: a > 0 });
    }
    return out;
  }

  paraAt(place) {
    let low = 0;
    let high = this.starts.length - 1;
    while (low < high) {
      const mid = (low + high + 1) >> 1;
      if (this.starts[mid] <= place) low = mid;
      else high = mid - 1;
    }
    return low;
  }

  /** Where the page that begins at `from` ends. `fits(a, b)` says whether that much fits on it. */
  pageEnd(from, fits) {
    const n = most(this.length - from, (k) => fits(from, from + k));
    const end = from + n;
    // A heading alone at the foot of a page goes over to the next one.
    const last = this.paraAt(end - 1);
    if (end < this.length && this.paras[last].heading && this.starts[last] > from) {
      return this.starts[last];
    }
    return end;
  }

  /** Where the page before `to` begins. */
  pageStart(to, fits) {
    return to - most(to, (k) => fits(to - k, to));
  }
}

/** The largest number from 1 to `limit` for which `ok` holds; `ok` holds up to some point only. */
function most(limit, ok) {
  let low = 1;
  let step = 64;
  while (low + step <= limit && ok(low + step)) low += step;
  let high = Math.min(limit, low + step - 1);
  while (low < high) {
    const mid = (low + high + 1) >> 1;
    if (ok(mid)) low = mid;
    else high = mid - 1;
  }
  return low;
}
