"use strict";
// Half an hour of eight telephones, made up from a seed, and the search for those who write to each other.
const SPAN = 1800, PHONES = "ABCDEFGH", PAIRS = 3, LAG = 1.2;
let seed = today() * 7, crowd, chosen = [], named = [];
const hold = () => ($("hold").value === "cover" ? 0 : Number($("hold").value));
const covered = () => $("hold").value === "cover";

function make(start, wait) {
  const roll = dice(start), phones = [...PHONES].map(() => ({out: [], in: []}));
  const order = [...phones.keys()];
  for (let n = order.length - 1; n > 0; n--) { const k = Math.floor(roll() * (n + 1)); [order[n], order[k]] = [order[k], order[n]]; }
  const pairs = Array.from({length: PAIRS}, (_, n) => [order[2 * n], order[2 * n + 1]].sort((a, b) => a - b));
  const gap = (mean) => -Math.log(1 - roll()) * mean;
  for (const pair of pairs) {
    for (let t = gap(70); t < SPAN - 5; t += 3 + gap(70)) {
      const from = roll() < 0.5 ? 0 : 1;
      phones[pair[from]].out.push(t);
      phones[pair[1 - from]].in.push(t + 0.3 + roll() * 0.7 + roll() * wait);
    }
  }
  for (const phone of phones) {
    for (const way of ["out", "in"]) for (let t = gap(150); t < SPAN; t += gap(150)) phone[way].push(t);
    phone.out.sort((a, b) => a - b);
    phone.in = phone.in.filter((t) => t < SPAN).sort((a, b) => a - b);
  }
  return {phones, pairs};
}

/** How many letters of one arrive at the other in time, and how many would by chance. */
function follow(a, b, wait) {
  const window = LAG + wait;
  const hits = a.out.filter((t) => b.in.some((s) => s > t && s <= t + window)).length;
  return {sent: a.out.length, hits, chance: a.out.length * (1 - Math.exp(-b.in.length / SPAN * window))};
}
function surprise({sent, hits, chance}) {
  return sent ? (hits - chance) / Math.sqrt(Math.max(0.5, chance * (1 - chance / sent))) : 0;
}
function search({phones}, wait) {
  const all = [];
  for (let a = 0; a < phones.length; a++) for (let b = a + 1; b < phones.length; b++) {
    all.push([surprise(follow(phones[a], phones[b], wait)) + surprise(follow(phones[b], phones[a], wait)), a, b]);
  }
  all.sort((x, y) => y[0] - x[0]);
  const taken = new Set(), found = [];
  for (const [, a, b] of all) if (found.length < PAIRS && !taken.has(a) && !taken.has(b)) { found.push([a, b]); taken.add(a).add(b); }
  return found;
}
const same = (p, q) => p[0] === q[0] && p[1] === q[1];

function drawing(lanes, height) {
  const NS = "http://www.w3.org/2000/svg", left = 34, width = 1040;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${lanes.length * height + 24}`);
  const add = (kind, marks, text, parent = svg) => {
    const part = document.createElementNS(NS, kind);
    for (const [name, value] of Object.entries(marks)) part.setAttribute(name, value);
    if (text) part.textContent = text;
    parent.append(part);
    return part;
  };
  const x = (t) => left + t / SPAN * (width - left - 8);
  lanes.forEach(({name, phone, on, press}, n) => {
    const y = n * height + height / 2, lane = add("g", {});
    if (press) {
      for (const [mark, value] of Object.entries({"data-lane": name, role: "button", tabindex: 0, "aria-pressed": String(on), "aria-label": `Telephone ${name}`})) lane.setAttribute(mark, value);
      lane.addEventListener("click", press);
      lane.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); press(); } });
    }
    add("rect", {x: 0, y: n * height + 2, width, height: height - 4, fill: on ? "#dbe4f7" : "#fff", rx: 3}, "", lane);
    add("text", {x: 10, y: y + 5, fill: "#16265c", "font-size": 16, "font-weight": 800}, name, lane);
    add("line", {x1: left, x2: width - 8, y1: y, y2: y, stroke: "#b9c6e6"}, "", lane);
    const reach = height / 2 - 6;
    const path = (times, way) => times.map((t) => `M${x(t).toFixed(1)} ${y}v${way * reach}`).join("");
    add("path", {d: path(phone.out, -1), stroke: "#16265c", "stroke-width": 2}, "", lane);
    add("path", {d: path(phone.in, 1), stroke: "#c8281e", "stroke-width": 2}, "", lane);
  });
  for (let m = 0; m <= 30; m += 5) add("text", {x: x(m * 60), y: lanes.length * height + 18, fill: "#51608f", "text-anchor": m === 30 ? "end" : "middle"}, `${m} min`);
  return {svg, add, x, height};
}

function veiled(phones) {
  if (!covered()) return phones;
  const beat = Array.from({length: SPAN / 10}, (_, n) => n * 10 + 5);
  return phones.map(() => ({out: beat, in: beat}));
}

function draw() {
  const phones = veiled(crowd.phones);
  $("lanes").replaceChildren(drawing(phones.map((phone, n) => ({name: PHONES[n], phone, on: chosen.includes(n), press: () => choose(n)})), 40).svg);
  $("found").replaceChildren(...named.map((pair) => el("span", {class: "tag"}, `${PHONES[pair[0]]} and ${PHONES[pair[1]]}`)),
    named.length ? el("button", {class: "plain", onclick: () => { named = []; draw(); }}, "Take back") : "");
  if (chosen.length < 2) {
    $("pair").replaceChildren(el("p", {class: "quiet", style: "margin:0"}, chosen.length ? `${PHONES[chosen[0]]} and which other?` : "Choose two telephones."));
    return;
  }
  const [a, b] = chosen, wait = hold();
  const picture = drawing([a, b].map((n) => ({name: PHONES[n], phone: phones[n]})), 74);
  const lines = [];
  if (!covered()) for (const [from, to, y1, y2] of [[a, b, 37, 111], [b, a, 111, 37]]) {
    for (const t of phones[from].out) {
      const s = phones[to].in.find((arrival) => arrival > t && arrival <= t + LAG + wait);
      if (s !== undefined) lines.push(`M${picture.x(t)} ${y1}L${picture.x(s)} ${y2}`);
    }
  }
  picture.add("path", {d: lines.join(""), stroke: "#c8281e", "stroke-width": 1.5, "stroke-dasharray": "3 3", fill: "none"});
  const word = (from, to) => { const f = follow(phones[from], phones[to], wait); return `Of ${f.sent} messages from ${PHONES[from]}, ${f.hits} were followed by something at ${PHONES[to]} within ${wait ? `${wait + 1} seconds` : "a second"}. By chance it would be ${f.chance < 1.5 ? "one or none" : `about ${Math.round(f.chance)}`}. `; };
  $("pair").replaceChildren(el("div", {class: "lanes", style: "padding:0"}, picture.svg),
    el("p", {style: "margin-top:10px"}, covered() ? "Both blink at the same moments, as do all the others. There is nothing to compare." : word(a, b) + word(b, a)),
    el("button", {onclick: claim, disabled: covered() || named.length >= PAIRS || named.some((p) => p.includes(a) || p.includes(b))}, `${PHONES[a]} and ${PHONES[b]} write to each other`));
}
function choose(n) {
  chosen = chosen.includes(n) ? chosen.filter((c) => c !== n) : [...chosen.slice(-1), n];
  draw();
  document.querySelector(`[data-lane=${PHONES[n]}]`).focus();
}
function claim() {
  named.push([...chosen].sort((x, y) => x - y));
  chosen = [];
  draw();
  if (named.length === PAIRS) {
    const right = named.filter((p) => crowd.pairs.some((q) => same(p, q))).length;
    $("pair").replaceChildren(el("p", {class: "says", style: "font-size:1.4rem;margin-bottom:6px"}, right === PAIRS ? "All three pairs." : `${right} of 3 pairs are right.`),
      el("p", {style: "margin:0"}, `The pairs were ${crowd.pairs.map(([p, q]) => `${PHONES[p]} and ${PHONES[q]}`).join(", ")}. Not a word of theirs was read.`));
  }
}
function measure() {
  if (covered()) {
    $("score").textContent = "The program finds nothing it could compare. Pure luck names 0.3 of the 3 pairs. The price: with fillings of 1,024 bytes every telephone moves about 18 megabytes a day, also while it sleeps, and the battery pays.";
    return;
  }
  let hits = 0;
  for (let n = 0; n < 100; n++) {
    const other = make(1000 + n, hold());
    hits += search(other, hold()).filter((p) => other.pairs.some((q) => same(p, q))).length;
  }
  $("score").textContent = `The program finds ${(hits / 100).toFixed(1)} of the 3 pairs on average. Pure luck would find 0.3.`;
}
function start() { crowd = make(seed, hold()); chosen = []; named = []; draw(); }
$("again").addEventListener("click", () => { seed = Math.floor(Math.random() * 1e9); start(); window.scrollTo(0, 0); });
$("hold").addEventListener("change", () => { start(); measure(); });
start();
measure();
