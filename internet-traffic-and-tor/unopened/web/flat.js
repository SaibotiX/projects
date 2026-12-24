"use strict";
// One invented day of five devices, as kilobytes in steps of ten minutes, and the questions about it.
const STEPS = 144, DAY = 1440;
let seed = today() * 13, day, field = null;
const clock = (m) => `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(Math.floor(m % 60)).padStart(2, "0")}`;
const minutes = (text) => { const [h, m] = text.split(":").map(Number); return h * 60 + m; };

function make(start) {
  const roll = dice(start), between = (a, b) => a + roll() * (b - a);
  const up = between(345, 495), gone = up + between(50, 95), back = between(960, 1110), bed = between(1350, 1425);
  const event = ["noon", "night", "guest"][Math.floor(roll() * 3)];
  const lanes = {tv: [], voice: [], camera: [], lamp: [], coffee: []};
  const quiet = {tv: 60, voice: 300, camera: 900, lamp: 3, coffee: 4};
  for (const name of Object.keys(lanes)) lanes[name] = Array.from({length: STEPS}, () => quiet[name] * between(0.7, 1.3));
  const mark = (name, at, size) => { if (at >= 0 && at < DAY) lanes[name][Math.floor(at / 10)] += size * between(0.8, 1.2); };
  const pass = (at) => mark("camera", at, 40000);
  const stay = (from, to) => { for (let t = from; t < to; t += between(25, 80)) mark("voice", t, between(900, 3000)); };
  mark("lamp", up, 25); mark("lamp", up + 12, 25); mark("coffee", up + between(10, 22), 60);
  stay(up + 8, gone - 10); pass(gone); pass(back); stay(back + 8, bed - 30);
  const evening = back + between(60, 130);
  for (let t = evening; t < bed - 20; t += 10) mark("tv", t, 450000);
  pass(bed - 25); mark("lamp", bed - 12, 25); mark("lamp", Math.min(bed, DAY - 1), 25);
  let extra;
  if (event === "noon") { const at = between(680, 790), end = at + between(25, 50); pass(at); pass(end); mark("coffee", at + 9, 60); stay(at + 6, end); extra = `From ${clock(at)} to ${clock(end)} somebody was in the flat, and had a coffee.`; }
  if (event === "night") { const at = between(120, 230); mark("lamp", at, 25); pass(at + 5); mark("voice", at + 9, 1500); pass(at + 22); mark("lamp", at + 30, 25); extra = `At ${clock(at)} somebody was up and walked through the hall.`; }
  if (event === "guest") { const at = back + between(45, 60), end = bed - between(50, 75); for (let k = 0; k < 2; k++) { pass(at); pass(end); } extra = `At ${clock(at)} somebody came, and at ${clock(end)} the hall was crossed again.`; }
  const order = Object.keys(lanes);
  for (let n = order.length - 1; n > 0; n--) { const k = Math.floor(roll() * (n + 1)); [order[n], order[k]] = [order[k], order[n]]; }
  return {lanes, order, up, gone, back, bed, event, extra};
}

const NAMES = {tv: "television", voice: "voice assistant", camera: "camera", lamp: "lamp", coffee: "coffee machine"};
function draw(open) {
  const NS = "http://www.w3.org/2000/svg", width = 1040, left = 116, height = 62, wide = (width - left - 6) / STEPS;
  const svg = document.createElementNS(NS, "svg");
  const add = (kind, marks, text) => { const part = document.createElementNS(NS, kind); for (const [n, v] of Object.entries(marks)) part.setAttribute(n, v); if (text) part.textContent = text; svg.append(part); return part; };
  const bottom = day.order.length * height;
  svg.setAttribute("viewBox", `0 0 ${width} ${bottom + 24}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Traffic of five devices over a day");
  for (let h = 0; h <= 24; h += 2) {
    const x = left + h * 6 * wide;
    add("line", {x1: x, x2: x, y1: 0, y2: bottom, stroke: "#dbe4f7"});
    add("text", {x, y: bottom + 18, "text-anchor": h === 24 ? "end" : "middle", fill: "#51608f"}, clock(h * 60));
  }
  day.order.forEach((name, n) => {
    const base = (n + 1) * height - 4, tall = height - 14, most = Math.max(...day.lanes[name]);
    add("text", {x: 4, y: base - 20, fill: open ? "#c8281e" : "#16265c", "font-size": 13}, open ? NAMES[name] : `Device ${n + 1}`);
    add("text", {x: 4, y: base - 5, fill: "#51608f", "font-size": 11}, `up to ${most > 1000 ? `${Math.round(most / 1000)} MB` : `${Math.round(most)} KB`}`);
    add("path", {d: day.lanes[name].map((v, k) => `M${(left + (k + 0.5) * wide).toFixed(1)} ${base}v-${Math.max(1, Math.sqrt(v / most) * tall).toFixed(1)}`).join(""), stroke: "#2f4da8", "stroke-width": wide - 1.5});
    add("line", {x1: left, x2: width - 6, y1: base, y2: base, stroke: "#16265c"});
  });
  const hair = add("line", {x1: 0, x2: 0, y1: 0, y2: bottom, stroke: "#c8281e", "stroke-width": 2, visibility: "hidden"});
  const point = (event) => {
    const box = svg.getBoundingClientRect(), x = (event.clientX - box.left) / box.width * width;
    if (x < left || x > width - 6) return;
    for (const [n, v] of Object.entries({x1: x, x2: x, visibility: "visible"})) hair.setAttribute(n, v);
    $("time").textContent = clock(Math.min(1439, (x - left) / wide * 10));
  };
  svg.addEventListener("pointermove", (event) => { if (event.pointerType === "mouse") point(event); });
  svg.addEventListener("click", (event) => { point(event); if (field && $("time").textContent) field.value = $("time").textContent; });
  $("lanes").replaceChildren(svg);
}

function start() {
  day = make(seed);
  for (const name of ["camera", "tv"]) $(name).replaceChildren(el("option", {value: ""}, "choose"), ...day.order.map((_, n) => el("option", {value: n}, `Device ${n + 1}`)));
  $("form").reset();
  $("end").hidden = true;
  $("time").textContent = "";
  draw(false);
}
for (const id of ["up", "gone", "back"]) for (const kind of ["focus", "click"]) $(id).addEventListener(kind, () => { field = $(id); });
$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  const near = (name) => Math.abs(minutes($(name).value) - day[name]) <= 25;
  const checks = [$("camera").value === String(day.order.indexOf("camera")), $("tv").value === String(day.order.indexOf("tv")), near("up"), near("gone"), near("back"), $("event").value === day.event];
  const right = checks.filter(Boolean).length;
  draw(true);
  $("end").hidden = false;
  $("end").replaceChildren(el("p", {class: "says", style: "font-size:1.4rem;margin-bottom:8px"}, `${right} of 6 right`),
    el("p", {}, `Up at ${clock(day.up)}. Out of the door at ${clock(day.gone)}, home at ${clock(day.back)}. The light by the bed went out at ${clock(day.bed)}. ${day.extra}`),
    el("p", {style: "margin:0"}, "A burglar would like to know this. So would an insurer, a landlord, and somebody who has been left."));
  $("end").scrollIntoView({block: "nearest"});
});
$("again").addEventListener("click", () => { seed = Math.floor(Math.random() * 1e9); start(); window.scrollTo(0, 0); });
start();
