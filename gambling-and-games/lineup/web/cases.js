// A suspicion as its owner keeps it, in this browser only, and the bare record made from it.

export const TYPES = [
  { id: "pair", kind: "pair", title: "It follows something else", eg: "“I get a headache after red wine.”",
    ask: "Look for the picture in which most dots sit on yellow." },
  { id: "weekday", kind: "days", title: "Always on the same weekday", eg: "“The machine breaks down every Monday.”",
    ask: "Look for the picture in which some weekdays are clearly fuller than others." },
  { id: "bunches", kind: "days", title: "It comes in bunches", eg: "“My migraines never come alone.”",
    ask: "Look for the picture in which the dark days stick together most." },
  { id: "lately", kind: "days", title: "More and more often", eg: "“The bus is late more often than it used to be.”",
    ask: "Look for the picture that fills up towards the end." },
  { id: "groups", kind: "groups", title: "One is better than the other", eg: "“The way through the park is quicker.”",
    ask: "Look for the picture in which the two columns differ most." },
  { id: "tally", kind: "tally", title: "Always the same one", eg: "“It is always me who gets the night shift.”",
    ask: "Look for the picture that is most uneven." },
  { id: "row", kind: "row", title: "There are streaks", eg: "“When we lose, we lose for weeks.”",
    ask: "Look for the picture in which the same colour sticks together most." },
  { id: "line", kind: "line", title: "It keeps going up, or down", eg: "“The electricity bill grows every month.”",
    ask: "Look for the picture with a direction." },
];
export const typeOf = (c) => TYPES.find((t) => t.id === c.type);

// What a juror is told. It depends only on the kind of picture, so it gives nothing away.
export const TASK = {
  days: "Every square is a day, seven in a week. On the dark days something happened.",
  pair: "Every square is a day. Yellow days had one thing, days with a dot had another.",
  groups: "Two columns of measurements. The red lines are their averages.",
  tally: "Each bar is how often it was somebody’s turn.",
  row: "Results one after another, like the letters of a text. Dark is one result, light the other.",
  line: "Measurements one after another, from left to right.",
};

const DAY = 86400000;
export const dayOf = (iso) => Math.round(Date.parse(iso + "T00:00:00Z") / DAY);
export const isoOf = (day) => new Date(day * DAY).toISOString().slice(0, 10);
export const today = () => {
  const now = new Date();
  return Math.round(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) / DAY);
};
export const weekday = (day) => (day + 3) % 7;   // Monday is 0

export const numbers = (text) => (text.replace(/(\d),(\d)/g, "$1.$2").match(/-?\d+(\.\d+)?/g) || []).map(Number);

/** The last day that counts. Today is not over, so it counts only once something is marked on it. */
const lastDay = (c) => (c.until ? dayOf(c.until) : c.days[isoOf(today())] ? today() : today() - 1);

export function record(c) {
  const type = typeOf(c);
  if (type.kind === "days" || type.kind === "pair") {
    const first = dayOf(c.from), length = Math.max(0, lastDay(c) - first + 1);
    const has = (letter) => Array.from({ length }, (_, i) => ((c.days[isoOf(first + i)] || "").includes(letter) ? 1 : 0));
    if (type.kind === "days") return { kind: "days", ask: type.id, cols: 7, on: has("b") };
    const lag = c.lag ? 1 : 0;
    return { kind: "pair", cols: 7, a: has("a").slice(0, length - lag), b: has("b").slice(lag) };
  }
  if (type.kind === "groups") {
    const one = numbers(c.one), two = numbers(c.two);
    return { kind: "groups", v: [...one, ...two], g: [...one.map(() => 0), ...two.map(() => 1)] };
  }
  if (type.kind === "row") return { kind: "row", on: [...c.row].map(Number) };
  if (type.kind === "tally") return { kind: "tally", n: c.tally.filter(([name]) => name.trim()).map(([, n]) => n) };
  return { kind: "line", ask: "trend", v: numbers(c.one) };
}

export function fresh(type, name, from) {
  return { id: crypto.getRandomValues(new Uint32Array(2)).join("-"), type, name, from, days: {}, names: ["", ""], lag: 0,
    one: "", two: "", row: "", tally: [["", 0], ["", 0], ["", 0]], rounds: [] };
}

/** Made-up records, so that every kind can be tried at once. */
export function example(type, rng) {
  const chance = (p) => rng.below(1000) < p * 1000;
  const c = fresh(type, TYPES.find((t) => t.id === type).eg.replace(/[“”]/g, ""), isoOf(today() - 63));
  c.made = true;
  const mark = (p, letter) => {
    for (let d = today() - 63; d < today(); d++) if (chance(p(d))) c.days[isoOf(d)] = (c.days[isoOf(d)] || "") + letter;
  };
  const had = (d, letter) => (c.days[isoOf(d)] || "").includes(letter);
  if (type === "pair") {
    c.names = ["Red wine in the evening", "Headache"]; c.lag = 1;
    mark(() => .3, "a"); mark((d) => (had(d - 1, "a") ? .6 : .12), "b");
  }
  if (type === "weekday") mark((d) => (weekday(d) ? .16 : .75), "b");
  if (type === "bunches") for (let d = today() - 63; d < today(); d++) if (chance(had(d - 1, "b") ? .7 : .12)) c.days[isoOf(d)] = "b";
  if (type === "lately") mark((d) => .05 + .5 * (1 - (today() - d) / 63), "b");
  const around = (n, middle, wide) => Array.from({ length: n }, () => middle - wide + rng.below(2 * wide + 1)).join(", ");
  if (type === "groups") { c.names = ["Along the road", "Through the park"]; c.one = around(11, 27, 5); c.two = around(10, 24, 5); }
  if (type === "row") for (let i = 0, w = 1; i < 34; i++) { w = chance(.65) ? w : 1 - w; c.row += w; }
  if (type === "tally") {
    c.tally = [["Me", 0], ["Ana", 0], ["Bo", 0], ["Chris", 0], ["Dee", 0]];
    for (let i = 0; i < 40; i++) c.tally[chance(.15) ? 0 : rng.below(5)][1] += 1;
  }
  if (type === "line") c.one = Array.from({ length: 14 }, (_, i) => 60 + i + rng.below(16)).join(", ");
  return c;
}
