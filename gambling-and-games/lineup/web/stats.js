// What luck does to a record, how suspicious a record looks, and how a jury's looks are counted.
// Runs in the browser and in the tests; knows nothing of pages.

export const SIZE = 20;

export function dice(seed = crypto.getRandomValues(new Uint32Array(4))) {
  let [a, b, c, d] = seed;                       // sfc32
  const next = () => {
    const t = (a + b + d) | 0;
    d = (d + 1) | 0; a = b ^ (b >>> 9); b = (c + (c << 3)) | 0;
    c = ((c << 21) | (c >>> 11)); c = (c + t) | 0;
    return (t >>> 0) / 2 ** 32;
  };
  for (let i = 0; i < 20; i++) next();
  return { below: (n) => Math.floor(next() * n) };
}

export function shuffle(list, rng) {
  const out = [...list];
  for (let i = out.length - 1; i > 0; i--) {
    const j = rng.below(i + 1);
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

const sum = (v) => v.reduce((a, b) => a + b, 0);
const mean = (v) => sum(v) / v.length;
const steps = (v) => v.slice(1).map((x, i) => x - v[i]);

function correlation(x, y) {
  const mx = mean(x), my = mean(y);
  let xy = 0, xx = 0, yy = 0;
  x.forEach((a, i) => { xy += (a - mx) * (y[i] - my); xx += (a - mx) ** 2; yy += (y[i] - my) ** 2; });
  return xx && yy ? xy / Math.sqrt(xx * yy) : 0;
}

function unevenness(counts, expected) {
  return sum(counts.map((n, i) => (n - expected[i]) ** 2 / expected[i]));
}

// Each kind of record: what pure luck would have made of it, and how to measure the suspicion.
// A bigger measure is more suspicious. `ask` names what exactly is suspected.
const KINDS = {
  days: {
    luck: (d, rng) => ({ ...d, on: shuffle(d.on, rng) }),
    measure(d) {
      if (d.ask === "bunches") return sum(d.on.slice(1).map((x, i) => x * d.on[i]));
      if (d.ask === "lately") return sum(d.on.map((x, i) => x * i));
      const counts = Array(d.cols).fill(0), cells = Array(d.cols).fill(0);
      d.on.forEach((x, i) => { counts[i % d.cols] += x; cells[i % d.cols] += 1; });
      return unevenness(counts, cells.map((n) => n * sum(d.on) / d.on.length));
    },
  },
  // Sliding one of the two along keeps its own rhythm, bunches and all; only the meeting of both is luck.
  pair: {
    luck: (d, rng) => slide(d, rng.below(d.b.length)),
    measure: (d) => sum(d.a.map((x, i) => x * d.b[i])),
  },
  groups: {
    luck: (d, rng) => ({ ...d, g: shuffle(d.g, rng) }),
    measure: (d) => Math.abs(mean(d.v.filter((_, i) => d.g[i])) - mean(d.v.filter((_, i) => !d.g[i]))),
  },
  row: {
    luck: (d, rng) => ({ ...d, on: shuffle(d.on, rng) }),
    measure: (d) => d.on.slice(1).filter((x, i) => x === d.on[i]).length,
  },
  tally: {
    luck(d, rng) {
      const n = d.n.map(() => 0);
      for (let i = sum(d.n); i > 0; i--) n[rng.below(n.length)] += 1;
      return { ...d, n };
    },
    measure: (d) => unevenness(d.n, d.n.map(() => mean(d.n))),
  },
  line: {
    luck(d, rng) {
      if (d.ask !== "path") return { ...d, v: shuffle(d.v, rng) };
      let at = d.v[0];
      return { ...d, v: [at, ...shuffle(steps(d.v), rng).map((s) => (at += s))] };
    },
    measure(d) {
      if (d.ask === "path") return Math.max(...d.v) - Math.min(...d.v);
      if (d.ask === "storms") {
        const size = d.v.map(Math.abs);
        return correlation(size.slice(1), size.slice(0, -1));
      }
      return Math.abs(correlation(d.v, d.v.map((_, i) => i)));
    },
  },
};

const slide = (d, by) => ({ ...d, b: d.b.map((_, i) => d.b[(i + by) % d.b.length]) });

export const measure = (d) => KINDS[d.kind].measure(d);
export const byLuck = (d, rng) => KINDS[d.kind].luck(d, rng);

/** The clerk: in how many of `rounds` records made by luck is the suspicion at least as strong?
 *  The real one counts as one of them, so the share is never nought. */
export function clerk(d, rng, rounds = 1999) {
  const real = measure(d), hair = 1e-9 * Math.max(1, Math.abs(real));
  let same = 1;
  for (let i = 0; i < rounds; i++) if (measure(byLuck(d, rng)) >= real - hair) same += 1;
  return { same, of: rounds + 1, share: same / (rounds + 1) };
}

// What a juror gets: shapes only. No names, dates or units, and numbers only as heights from 0 to 1.
const bits = (v) => v.map((x) => (x ? 1 : 0)).join("");

function bare(d) {
  if (d.kind === "days" || d.kind === "row") return bits(d.on);
  if (d.kind === "pair") return [bits(d.a), bits(d.b)];
  if (d.kind === "groups") return [0, 1].map((side) => d.v.filter((_, i) => d.g[i] === side).sort((a, b) => a - b));
  return d.kind === "tally" ? d.n : d.v;
}

function toHeights(pics, kind) {
  if (!["groups", "tally", "line"].includes(kind)) return pics;
  const all = pics.flat(Infinity), high = Math.max(...all), low = kind === "tally" ? 0 : Math.min(...all);
  const height = (x) => (Array.isArray(x) ? x.map(height) : Math.round(1000 * (x - low) / (high - low || 1)) / 1000);
  return pics.map(height);
}

/** Hides the record among nineteen made by luck. `at` is the place of the real one, from 0. */
export function lineUp(d, rng) {
  let fakes;
  if (d.kind === "pair") {   // never the same slide twice, and never the real one
    const slides = shuffle(d.b.map((_, i) => i).slice(1), rng).slice(0, SIZE - 1);
    fakes = slides.map((by) => slide(d, by));
  } else fakes = Array.from({ length: SIZE - 1 }, () => byLuck(d, rng));
  const at = rng.below(SIZE);
  fakes.splice(at, 0, d);
  const sheet = { kind: d.kind, pics: toHeights(fakes.map(bare), d.kind) };
  if (d.cols) sheet.cols = d.cols;
  if (d.kind === "line" && d.ask === "storms") sheet.bars = true;
  return { sheet, at };
}

/** What keeps a record from being judged yet, in words, or null. */
export function tooLittle(d) {
  const few = (n, need, what) => (n < need ? `${need - n} more ${what}` : null);
  if (d.kind === "days") {
    const on = sum(d.on);
    return few(d.on.length, 14, "days of keeping count") || few(on, 4, "marked days")
      || few(d.on.length - on, 4, "days without a mark");
  }
  if (d.kind === "pair") {
    return few(d.a.length, 28, "days of keeping count") || few(sum(d.a), 4, "days with the first thing")
      || few(sum(d.b), 4, "days with the second thing") || few(d.a.length - sum(d.a), 4, "days without the first thing")
      || few(d.b.length - sum(d.b), 4, "days without the second thing");
  }
  if (d.kind === "groups") {
    return few(d.g.filter((g) => !g).length, 4, "numbers in the first box") || few(sum(d.g), 4, "numbers in the second box")
      || (new Set(d.v).size < 3 ? "numbers that differ" : null);
  }
  if (d.kind === "row") {
    return few(d.on.length, 12, "results") || few(sum(d.on), 3, "of the one kind") || few(d.on.length - sum(d.on), 3, "of the other kind");
  }
  if (d.kind === "tally") return few(d.n.length, 2, "names") || few(sum(d.n), 12, "times in all");
  return few(d.v.length, 8, "numbers") || (new Set(d.v).size < 3 ? "numbers that differ" : null);
}

/** Counts the looks. If all is luck, the real picture is no different from the other nineteen, so its rank
 *  by looks is any of the twenty with equal chance. That holds however the jurors look, and also when
 *  they look alike, are lazy, or are only one. */
export function verdict(looks, at) {
  const total = sum(looks);
  const place = looks.filter((n) => n >= looks[at]).length;
  return { total, mine: looks[at], place, word: !total ? "none" : place === 1 ? "stands" : place <= 3 && looks[at] ? "unsure" : "luck" };
}

/** The chance that n days marked by luck among `days` have at most `pairs` neighbours that touch. */
export function chanceOfPairs(days, n, pairs) {
  const choose = (a, b) => { let r = 1; for (let i = 1; i <= b; i++) r = r * (a - b + i) / i; return a < b ? 0 : r; };
  let chance = 0;
  for (let j = 0; j <= pairs; j++) chance += choose(n - 1, j) * choose(days - n + 1, n - j);
  return chance / choose(days, n);
}

/** The envelope: published before anybody looks, opened afterwards. */
export async function envelope(at, salt) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${at}:${salt}`));
  return [...new Uint8Array(hash)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
