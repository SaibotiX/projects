// The page: the list, the screen, the keys, and what is kept in this browser.

import {Terminal, ink, ground, BOLD, UNDER, BLINK, REVERSE} from "./terminal.js";

const $ = q => document.querySelector(q), $$ = q => [...document.querySelectorAll(q)];
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, narrow = () => innerWidth <= 820;
const INK = ["#1c1b12", "#a3231f", "#1d7032", "#8a5a00", "#1f3fa8", "#8b2a84", "#0c6d75", "#6d6b5c",
  "#55534a", "#d0342c", "#24913f", "#b47a00", "#2f5be0", "#b0419f", "#0f8f99", "#1c1b12"];
const GROUND = ["#fffbe8", "#f3b5ae", "#b5e0ba", "#f3dc9a", "#b9c8f5", "#e6bfe2", "#ade0e3", "#dcd8c4",
  "#c9c5b2", "#ff9d94", "#8edb99", "#ffd66b", "#93adff", "#e795dd", "#79d4da", "#fffbe8"];
let large = false;                                      // on a phone: large letters, and only a part of the screen
let now = null;                                         // the program that runs

const store = {
  get(k, or) { try { return JSON.parse(localStorage.getItem("runsagain " + k)) ?? or; } catch { return or; } },
  set(k, v) { try { localStorage.setItem("runsagain " + k, JSON.stringify(v)); } catch { /* full or forbidden: nothing is kept */ } },
};

// One line of the screen as an element. at: the place of the cursor in it, or -1.
function drawn(l, at) {
  const div = document.createElement("div");
  let run = "", look = -1;
  const put = () => {
    if (!run) return;
    if (look <= 0) div.append(run);
    else {
      const s = document.createElement("span");
      let f = ink(look & 31), g = ground(look);
      let a = look === -2 ? "" : f >= 0 ? INK[look & BOLD && f < 8 ? f + 8 : f] : "", b = g >= 0 ? GROUND[g] : "";
      if (look & REVERSE) [a, b] = [b || "#fffbe8", a || "#1c1b12"];
      if (a) s.style.color = a;
      if (b) s.style.background = b;
      if (look & BOLD) s.style.fontWeight = "700";
      if (look & UNDER) s.style.textDecoration = "underline";
      if (look & BLINK) s.className = "blink";
      s.textContent = run; div.append(s);
    }
    run = "";
  };
  for (let x = 0; x < l.text.length; x++) {
    const here = x === at, look2 = l.look[x];
    if (here) { put(); const s = document.createElement("span"); s.className = "cursor"; s.textContent = l.text[x]; div.append(s); look = -1; continue; }
    if (look2 !== look) { put(); look = look2; }
    run += l.text[x];
  }
  put();
  return div;
}

function draw() {
  const p = now, t = p.terminal, pre = $("#scr"), live = $("#live"), past = $("#past");
  p.drawn = 0;
  const below = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 30;       // somebody who scrolled up reads on
  past.append(...p.past.splice(0).slice(-1000).map(l => drawn(l, -1)));
  while (past.childElementCount > 1000) past.firstChild.remove();
  live.replaceChildren(...t.cells.map((l, y) => drawn(l, p.alive && t.cursor && y === t.y ? t.x : -1)));
  if (below || p.fresh) pre.scrollTop = pre.scrollHeight;
  p.fresh = false;
  if (pre.classList.contains("large")) {                // only a part is seen: the part with the cursor
    const each = pre.scrollWidth / t.cols, at = t.x * each;
    if (at < pre.scrollLeft + 20 || at > pre.scrollLeft + pre.clientWidth - 40) pre.scrollLeft = at - pre.clientWidth / 2;
  }
}

function later() { if (now && !now.drawn) now.drawn = requestAnimationFrame(draw); }

// The letters are made as large as the window allows, so that all columns fit.
function fit() {
  if (!now) return;
  const pre = $("#scr"), paper = document.createElement("canvas").getContext("2d");
  paper.font = "100px " + getComputedStyle(pre).fontFamily;
  const each = paper.measureText("0").width / 100;
  const room = pre.clientWidth - parseFloat(getComputedStyle(pre).paddingLeft) * 2;
  const size = Math.min(17, Math.floor(room / now.terminal.cols / each * 20) / 20);
  pre.classList.toggle("large", large && size < 12);
  pre.style.fontSize = (large && size < 12 ? 13 : size) + "px";
  pre.style.height = `calc(${now.terminal.rows * 1.22}em + ${parseFloat(getComputedStyle(pre).paddingTop) * 2 + 6}px)`;
  $("#large").hidden = size >= 12;
  $("#large").setAttribute("aria-pressed", String(large));
}

function type(bytes) {
  const p = now;
  if (!p || !p.alive) return;
  const heads = new Int32Array(p.shared, 0, 4), ring = new Uint8Array(p.shared, 16, 4096);
  let to = Atomics.load(heads, 0);
  if (to + bytes.length - Atomics.load(heads, 1) > 4096) return;
  for (const b of bytes) ring[to++ % 4096] = b;
  Atomics.store(heads, 0, to);
  Atomics.notify(heads, 0);
  $("#state").textContent = "";
}

const NAMED = {Enter: "\r", Escape: "\x1b", Tab: "\t", Backspace: "\x7f", Delete: "\x1b[3~", ArrowUp: "\x1b[A", ArrowDown: "\x1b[B",
  ArrowRight: "\x1b[C", ArrowLeft: "\x1b[D", Home: "\x1b[H", End: "\x1b[F", PageUp: "\x1b[5~", PageDown: "\x1b[6~"};
const WORDS = {enter: "\r", esc: "\x1b", tab: "\t", space: " ", backspace: "\x7f", up: "\x1b[A", down: "\x1b[B", right: "\x1b[C", left: "\x1b[D"};
const bytes = s => new TextEncoder().encode(s);

function script(keys) {
  return bytes(keys.replace(/\{(\{|[a-z]+(?:[ -][^}]*)?)\}/g, (all, n) => n === "{" ? "{" : WORDS[n] ?? (/^ctrl-.$/.test(n) ? String.fromCharCode(n.toUpperCase().charCodeAt(5) & 31) : "")).replace(/\n/g, "\r"));
}

function key(e) {
  if (e.metaKey || e.altKey || !now?.alive) return;
  let s = NAMED[e.key];
  if (e.ctrlKey) {
    if (e.key.length !== 1 || !/[a-z\[\\\]]/i.test(e.key) || e.key === "v") return;
    if (e.key === "c" && String(getSelection())) return;            // somebody copies
    s = String.fromCharCode(e.key.toUpperCase().charCodeAt(0) & 31);
  } else if (!s && e.key.length === 1) s = e.key;
  if (!s) return;
  if (e.key === "Tab" && e.shiftKey) return;                        // the way out for people without a mouse
  e.preventDefault();
  type(bytes(s));
}

function halt() { if (now) { now.worker?.terminate(); now.alive = false; now = null; } }

function start(d, again) {
  halt();
  const scr = $("#scr"), asked = d.run.ask ? ($("#ask")?.value ?? d.run.ask.value) : null;
  const args = [d.name, ...d.run.args, ...(asked === null ? [] : [asked])];
  const cols = narrow() && d.run.narrow || d.run.cols;
  const p = now = {d, terminal: new Terminal(cols, d.run.rows), alive: true, shared: null, worker: null, drawn: 0, past: [], fresh: true};
  $("#past").replaceChildren();
  p.terminal.past = l => p.past.push(l);
  p.terminal.answer = s => type(bytes(s));
  fit(); draw();
  if (!window.crossOriginIsolated || !window.Worker) {
    p.alive = false;
    $("#state").textContent = "This browser does not let a program wait for keys here. Open the page over https or on this computer, in a current Firefox, Chrome or Safari.";
    return;
  }
  p.shared = new SharedArrayBuffer(16 + 4096);
  const w = p.worker = new Worker("/web/worker.js", {type: "module"});
  w.onerror = () => { p.alive = false; $("#state").textContent = "The program did not start. Load the page again."; };
  w.onmessage = ({data}) => {
    if (now !== p) return;
    if (data.out) { p.terminal.write(data.out); later(); }
    if (data.waits && p.alive) $("#pad").hidden = false;
    if (data.waits && p.alive && !p.terminal.text()) $("#state").textContent = "It waits for you: click on the screen and type.";
    if (data.end) {
      p.alive = false; later();
      $("#state").textContent = data.end + (d.run.ask && !data.crashed ? "" : " Press Start again to run it once more.");
      if (data.written && Object.keys(data.written).length) {
        store.set("home " + d.id, {...store.get("home " + d.id, {}), ...data.written});
        $("#forget").hidden = false;
      }
    }
  };
  $("#state").textContent = "";
  w.postMessage({program: `/program/${d.block}.wasm`, files: `/program/${d.block}.json`, args, cols, rows: d.run.rows,
    baud: calm ? 0 : d.run.baud || 0, shared: p.shared, home: store.get("home " + d.id, {})});
  if (again) scr.focus({preventScroll: true});
}

function button(label, f, title) {
  const b = document.createElement("button");
  b.type = "button"; b.textContent = label; b.onclick = f;
  if (title) b.setAttribute("aria-label", title);
  return b;
}

function controls(d) {
  const c = $("#ctl");
  c.replaceChildren();
  if (d.run.ask) {
    const l = document.createElement("label"), i = document.createElement("input");
    l.append(d.run.ask.label + " "); i.id = "ask"; i.className = "tx"; i.maxLength = 80; i.value = d.run.ask.value;
    let t; i.oninput = () => { clearTimeout(t); t = setTimeout(() => start(d), 350); };
    l.append(i); c.append(l);
  }
  for (const b of d.run.buttons || []) c.append(button(b.label, () => { type(script(b.keys)); $("#scr").focus({preventScroll: true}); }));
  c.append(button("Start again", () => start(d, true)));
  const f = button("Forget what it saved", () => { store.set("home " + d.id, {}); f.hidden = true; start(d, true); });
  f.id = "forget"; f.hidden = !Object.keys(store.get("home " + d.id, {})).length; c.append(f);
  $("#pad").hidden = !!d.run.ask;
}

// One that does not run yet: what the compiler said about it stands on the screen.
function waits(d) {
  halt();
  const lines = d.waits.split("\n");
  now = {d, terminal: new Terminal(80, 24), alive: false, past: [], fresh: true};
  $("#past").replaceChildren();
  now.terminal.write(bytes("$ make " + d.name + "\r\n" + lines.slice(0, 21).map(l => l.slice(0, 79)).join("\r\n") + "\r\n$ "));
  fit(); draw(); $("#ctl").replaceChildren(); $("#pad").hidden = true; $("#state").textContent = "";
}

async function show(id, push) {
  const r = await fetch("/program/" + id + "?about");
  if (!r.ok) return;
  const d = await r.json();
  $$("#ls button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.id === id)));
  $("#tt").textContent = d.name;
  $("#who").innerHTML = d.who; $("#about").innerHTML = d.about;                      // made by the site, every foreign word escaped there
  if (d.waits) waits(d); else { controls(d); start(d); }
  const seen = store.get("seen", []);
  if (!seen.includes(id) && !d.waits) { store.set("seen", [...seen, id]); mark(); }
  if (push) {
    history.pushState({id}, "", "/p/" + id);
    document.title = d.name + (d.waits ? " still waits" : " runs again");
    if (narrow()) $("#machine").scrollIntoView({behavior: calm ? "auto" : "smooth", block: "start"});
    else $("#scr").focus({preventScroll: true});
  }
}

function mark() {
  const seen = store.get("seen", []);
  $$("#ls button").forEach(b => b.classList.toggle("seen", seen.includes(b.dataset.id)));
  const all = $$("#ls button:not(.asleep)").length, n = $$("#ls button.seen").length;
  $("#seen").textContent = n ? `You have opened ${n} of ${all}.` : "";
}

function filter() {
  const shelf = $("#shelves [aria-pressed=true]")?.dataset.shelf || "", words = $("#find").value.trim().toLowerCase();
  let n = 0;
  for (const b of $$("#ls button")) {
    const yes = (!shelf || b.dataset.shelf === shelf) && (!words || b.textContent.toLowerCase().includes(words));
    b.hidden = !yes; n += yes;
  }
  $("#none").hidden = n > 0;
}

if ($("#ls")) {
  $$("#ls button").forEach(b => b.onclick = () => show(b.dataset.id, true));
  $$("#shelves button").forEach(b => b.onclick = () => { $$("#shelves button").forEach(x => x.setAttribute("aria-pressed", String(x === b))); filter(); });
  $("#find").oninput = filter;
  $("#luck").onclick = () => {
    const seen = store.get("seen", []), all = $$("#ls button:not(.asleep)").map(b => b.dataset.id), fresh = all.filter(i => !seen.includes(i) && i !== now?.d.id);
    const from = fresh.length ? fresh : all;
    show(from[Math.floor(Math.random() * from.length)], true);
  };
  const scr = $("#scr"), box = $("#typed");
  scr.onkeydown = key;
  scr.onpaste = e => { e.preventDefault(); type(bytes(e.clipboardData.getData("text").replace(/\n/g, "\r"))); };
  // On a phone the letters come through a small field, because only a field brings up the keyboard.
  $("#abc").onclick = () => box.focus({preventScroll: true});
  box.onkeydown = e => { if (NAMED[e.key]) key(e); };
  box.oninput = () => { if (box.value) type(bytes(box.value.replace(/\n/g, "\r"))); box.value = ""; };
  for (const [name, s] of Object.entries(WORDS)) { const b = $(`#pad [data-key="${name}"]`); if (b) b.onclick = () => type(bytes(s)); }
  $("#large").onclick = () => { large = !large; fit(); draw(); };
  $("#stop").onclick = () => type([3]);
  addEventListener("resize", fit);
  addEventListener("popstate", () => show(location.pathname.startsWith("/p/") ? location.pathname.slice(3) : $("#ls button").dataset.id));
  mark();
  show(document.body.dataset.first);
}

// How an AI brings one back: the steps of a real block, one after the other.
const steps = $$("#fix .step");
steps.forEach((s, i) => {
  const b = s.querySelector("button");
  if (b) b.onclick = () => {
    s.hidden = true;
    const next = steps[(i + 1) % steps.length];
    next.hidden = false; next.querySelector("button").focus({preventScroll: true});
  };
});
