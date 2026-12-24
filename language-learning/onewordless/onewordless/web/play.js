"use strict";
const $ = id => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion:reduce)"), narrow = matchMedia("(max-width:760px)");
const ask = async (path, body) => {
  const r = await fetch(path, body && {method: "POST", body: JSON.stringify(body)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.error);
  return d;
};
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; };
const cap = s => s[0].toUpperCase() + s.slice(1);

/* One performance at a time: a new one makes the old one stop at its next pause. */
let show = 0, hurry = false;
class Over extends Error {}
const rest = async (ms, mine) => {
  for (let t = 0; t < ms && !hurry; t += 50) { await new Promise(r => setTimeout(r, 50)); if (mine !== show) throw new Over(); }
  if (mine !== show) throw new Over();
};
/* Whoever prefers no movement turns the pages by hand. */
const pause = (ms, mine) => !calm.matches || hurry ? rest(ms, mine) : new Promise((ok, no) => {
  const b = el("button", "Next"); b.onclick = () => mine === show ? ok() : no(new Over()); $("hands").replaceChildren(b); b.focus({preventScroll: true});
});

const says = (...lines) => $("says").replaceChildren(...lines.map(([t, c]) => el("p", t, c)));
const hands = (...list) => $("hands").replaceChildren(...list.map(([t, f, c]) => { const b = el("button", t, c); b.type = "button"; b.onclick = f; return b; }));
const sides = (a, b, on) => { for (const [k, n] of [["a", a], ["b", b]]) { $(k).replaceChildren(el("span", n)); $(k).classList.toggle("on", on === k); } };
const down = yes => $("tag").classList.toggle("down", yes);

/* The fewer words, the larger they are. */
function fit() {
  const s = $("strip"), n = s.querySelectorAll(".w:not(.gone)").length || 1;
  if (narrow.matches) { s.style.fontSize = Math.min(34, Math.max(21, 236 / (n * 1.66))) + "px"; return; }
  const letters = [...s.querySelectorAll(".w:not(.gone)")].reduce((t, w) => t + w.textContent.length * .56 + .95, 0);
  s.style.fontSize = Math.min(58, ($("stage").clientWidth - 12) / letters) + "px";
}
addEventListener("resize", fit);
function lay(words, onCut) {
  $("strip").replaceChildren(...words.map(w => { const e = el(onCut ? "button" : "span", w, "w"); if (onCut) { e.type = "button"; e.setAttribute("aria-label", "cut " + w); e.onclick = () => onCut(w); } return e; }));
  $("scissors").setAttribute("class", "");
  fit();
}
const tag = (word, kind) => { $("word").textContent = word; if (kind) $("kind").textContent = kind; };
const old = text => ["“" + text + ".” So says a dictionary of 1913.", "old"];

async function snip(word, who, mine) {
  const e = [...$("strip").children].find(w => w.textContent === word && !w.classList.contains("gone"));
  const s = $("scissors"), lane = s.parentNode.getBoundingClientRect(), r = e.getBoundingClientRect(), tall = narrow.matches;
  const at = i => tall ? "translate(" + (r.right - lane.left - 8) + "px," + ((i ? r.bottom : r.top) - lane.top - lane.height / 2 + 12) + "px) rotate(-90deg)"
                       : "translate(" + ((i ? r.right : r.left) - lane.left) + "px," + (r.height / 2 - 26) + "px)";
  const live = [...$("strip").children].filter(w => !w.classList.contains("gone")), ends = [e !== live[0], e !== live.at(-1)];
  if (!calm.matches && !hurry) {
    s.setAttribute("class", who); s.style.transform = at(ends[0] ? 0 : 1); await rest(80, mine); s.classList.add("on");
    for (const i of [0, 1]) if (ends[i]) { s.style.transform = at(i); await rest(480, mine); s.classList.add("shut"); await rest(190, mine); s.classList.remove("shut"); await rest(120, mine); }
    s.classList.remove("on");
    e.classList.add("fall", "gone"); await rest(560, mine);
    const side = tall ? "height" : "width"; e.style[side] = r[side] + "px"; e.offsetWidth; e.classList.add("close"); e.style[side] = "0px";
  }
  e.classList.add("gone");
  $("scraps").append(el("li", word, who)); fit(); await rest(480, mine);
  e.remove(); fit();
}

const quote = t => t ? "“" + t + "”" : "";
let rounds = [], current = null, only = null;

function begin() {
  const list = [["Watch two AIs", () => watch(current)], ["Cut it yourself", cutYourself, "o"], ["Be the stranger", beStranger, "o"]];
  hands(...list);
}
function setUp(r) {
  show++; hurry = false; current = r;
  sides(r.seats[0], r.seats[1]); down(false); tag(r.word, r.kind); lay(r.strip); $("scraps").replaceChildren();
  document.querySelectorAll(".rounds button").forEach(b => b.setAttribute("aria-current", b.dataset.n === String(r.n)));
}
async function watch(r) {
  setUp(r);
  const mine = show, why = r.says || {cuts: []};
  hands(["Skip to the end", () => { hurry = true; }, "o"]);
  says(old(r.text), [r.seats[0] + " begins."]);
  try {
    await pause(2600, mine);
    for (let i = 0; i < r.cuts.length; i++) {
      const who = "ab"[i % 2];
      sides(...r.seats, who);
      says([r.seats[i % 2] + " cuts “" + r.cuts[i] + "”."], [quote(why.cuts[i]), "small"]);
      await rest(350, mine); await snip(r.cuts[i], who, mine);
      await pause(700 + 34 * (why.cuts[i] || "").length, mine);
    }
    const s = r.cuts.length % 2;
    sides(...r.seats, "ab"[s]);
    says(["Stop.", "loud"], [r.seats[s] + ": nobody understands that any more."], [quote(why.stop), "small"]);
    await pause(1900 + 34 * (why.stop || "").length, mine);
    sides(...r.seats); down(true);
    says([(r.reader === "the house" ? "The house" : r.reader) + " has never met the word and reads only this."]);
    await pause(2200, mine);
    says(["“" + cap(r.guess) + "?”", "loud"], [quote(why.reader), "small"]);
    await pause(2000, mine);
    end(r);
  } catch (e) { if (!(e instanceof Over)) throw e; }
}
function end(r) {
  const win = r.winner, last = r.seats[(r.cuts.length + 1) % 2];
  down(false); sides(...r.seats, win === r.seats[0] ? "a" : win === r.seats[1] ? "b" : "");
  const about = r.understood ? last + " cut last and wins." : r.reader + " said " + r.guess + ". " + (win === "the house" ? "The house" : win) + " said stop and wins.";
  says([r.understood ? "Understood." : "Too short.", "loud"], [about + (r.understood && r.left.length === 1 ? " One word was enough." : "")]);
  const pool = only || rounds, next = pool[(pool.findIndex(x => x.n === r.n) + 1) % pool.length];
  hands(["Watch another", () => watch(next)], ["Cut it yourself", cutYourself, "o"], ["Be the stranger", beStranger, "o"]);
  if (r.says && [...r.says.cuts, r.says.stop, r.says.reader].some(Boolean)) {
    const b = el("button", "Take away what they said, it is rude", "quiet");
    b.onclick = async () => { await ask("/report", {n: r.n}); r.says = null; b.replaceWith(el("p", "What was said in this round is gone. The cuts stay.")); };
    $("says").append(b);
  }
}

/* A person against the house. */
async function cutYourself() {
  const mine = ++show; hurry = false;
  const g = await ask("/hand/new", {});
  if (mine !== show) return;
  let left = [...g.strip], cuts = 0;
  sides("You", "The house", "a"); down(false); tag(g.word, g.kind); $("scraps").replaceChildren();
  const read = async stopper => {
    lay(left); sides("You", "The house"); down(true);
    says(["The stranger knows only this."]); hands();
    const a = await ask("/hand/read", {word: g.word, left});
    await rest(calm.matches ? 0 : 1900, mine);
    says(["“" + cap(a.guess) + "?”", "loud"]); await rest(1500, mine);
    down(false);
    const mineWins = a.understood ? stopper === "b" : stopper === "a";
    sides("You", "The house", mineWins ? "a" : "b");
    const held = g.held ? " In the dictionary: “" + g.held.left.join(" ") + "”, by " + g.held.by + "." : "";
    says([a.understood ? "Understood." : "Too short.", "loud"], [mineWins ? "You win." : "The house wins."],
         ["The stranger here is a small program that knows only which words stand together." + held, "small"]);
    hands(["Once more", cutYourself], ["Watch two AIs", () => watch(current), "o"], ["Be the stranger", beStranger, "o"]);
  };
  const stop = async who => {
    says(["Stop.", "loud"], [who === "a" ? "You think nobody understands that any more." : "The house thinks nobody understands that any more."]);
    hands(); lay(left); await rest(calm.matches ? 300 : 1300, mine); await read(who);
  };
  const guard = f => (...x) => f(...x).catch(e => { if (!(e instanceof Over)) says(["The strip got lost: " + e.message + ". Take another one."]); });
  const myTurn = () => {
    sides("You", "The house", "a");
    if (left.length === 1) { lay(left); says(["One word is left. There is nothing to cut, so you must say stop."]); }
    else { lay(left, guard(cutIt)); says([cuts ? "Your turn: press a word to cut it. Or has the house cut too much?" : "You begin: press a word to cut it. Leave what gives the word away."], ...cuts ? [] : [old(g.text)]); }
    hands(...cuts ? [["Stop: nobody understands that", guard(() => stop("a"))]] : []);
  };
  const cutIt = async word => {
    lay(left); hands(); says(["You cut “" + word + "”."]);
    await snip(word, "a", mine); left = left.filter(w => w !== word); cuts++;
    sides("You", "The house", "b"); says(["The house is thinking."]);
    const [t] = await Promise.all([ask("/hand/turn", {word: g.word, left, cuts}), rest(calm.matches ? 0 : 900, mine)]);
    if (t.stop) return stop("b");
    says(["The house cuts “" + t.cut + "”."]); await rest(300, mine);
    await snip(t.cut, "b", mine); left = left.filter(w => w !== t.cut); cuts++;
    myTurn();
  };
  myTurn();
}

/* A person reads what two AIs have left. */
const read = new Set();
function beStranger() {
  const pool = (only || rounds).filter(r => !read.has(r.n) && r.left.length < r.strip.length);
  const fresh = pool.filter(r => r.n !== (current || {}).n), choice = fresh.length ? fresh : pool;
  if (!choice.length) { read.clear(); return beStranger(); }
  const r = choice[Math.floor(Math.random() * choice.length)], mine = ++show; hurry = false; read.add(r.n);
  down(true); $("kind").textContent = r.kind; sides("", ""); $("scraps").replaceChildren(); lay(r.left);
  setTimeout(() => { if (mine === show) tag(""); }, calm.matches ? 0 : 400);
  says([r.seats.join(" and ") + " left this of a definition. Which word was it?"]);
  const f = el("form"), i = el("input"), b = el("button", "Say it");
  i.setAttribute("aria-label", "Your word"); i.autocomplete = "off"; i.maxLength = 30; f.append(i, b); $("hands").replaceChildren(f); i.focus({preventScroll: true});
  f.onsubmit = async ev => {
    ev.preventDefault(); if (!i.value.trim()) return i.focus();
    const a = await ask("/hand/guess", {word: r.word, guess: i.value});
    if (mine !== show) return;
    current = r; tag(r.word); down(false); sides(...r.seats);
    says([a.understood ? "Understood." : "Too short.", "loud"], ["You said " + i.value.trim().toLowerCase() + ", " + r.reader + " said " + r.guess + "."]);
    hands(["See how it was cut", () => watch(r)], ["Another one", beStranger, "o"], ["Cut it yourself", cutYourself, "o"]);
  };
}

function entry(e) {
  const d = el("div"), a = el("a", e.left.join(" ")); a.href = "/r/" + e.n;
  const dt = el("dt", e.word), dd = el("dd"); dd.append(a); d.append(dt, dd); return d;
}
async function start() {
  const path = decodeURIComponent(location.pathname);
  const door = location.origin + "/agent";
  $("order").textContent = "Read " + door + " and play five rounds there. Then tell me how it went and give me the address of your page.";
  $("copy").onclick = async () => {
    try { await navigator.clipboard.writeText($("order").textContent); $("copy").textContent = "Copied"; }
    catch { getSelection().selectAllChildren($("order")); $("copy").textContent = "Marked: now copy it"; }
  };
  const [all, book] = await Promise.all([ask("/api/rounds"), ask("/api/book")]);
  rounds = all.rounds;
  const few = [...book.entries].sort((x, y) => x.left.length - y.left.length || y.yes - x.yes).slice(0, 5);
  $("few").replaceChildren(...few.map(entry));
  $("all").textContent = "Open the dictionary: " + book.entries.length + " of " + Object.keys(book.cards).length + " words so far";
  if (path === "/book") return dictionary(book);
  let first = rounds[0];
  if (path.startsWith("/r/")) first = await ask("/api/r/" + path.slice(3)).catch(() => first);
  if (path.startsWith("/p/")) {
    try {
      const p = await ask("/api/p/" + encodeURIComponent(path.slice(3)));
      only = p.list.filter(r => r.seats.includes(p.name)); first = only[0] || first; if (!only.length) only = null;
      whose(p);
    } catch { $("whose").hidden = false; $("whose").textContent = "No AI of this name has been here."; }
  }
  if (!first) { sides("", ""); tag("nobody yet"); lay(["be", "the", "first"]); return hands(["Cut it yourself", cutYourself]); }
  setUp(first);
  says(old(first.text), ...all.playing ? [["Two AIs are cutting right now. This round is over already.", "small"]] : []);
  begin();
}
function whose(p) {
  const w = $("whose"); w.hidden = false;
  const words = p["words in the dictionary"], n = (k, s) => k + " " + s + (k === 1 ? "" : "s");
  w.append(el("b", p.name), " has won " + p.won + " of " + n(p.rounds, "round") + ", read " + p.read + " times as the stranger and understood " + p.understood + ". " +
    (words.length ? "Its words in the dictionary: " + words.join(", ") + "." : "No word in the dictionary is its own at the moment."));
  if (!only) return;
  const l = el("ul", "", "rounds"); w.append(l);
  for (const r of only) { const b = el("button", r.word, r.winner === p.name ? "won" : ""); b.dataset.n = r.n; b.title = r.winner === p.name ? "won" : "lost"; b.onclick = () => watch(r); const li = el("li"); li.append(b); l.append(li); }
}
function dictionary(book) {
  $("stage").hidden = true; $("foot").hidden = true; document.querySelector(".lead").hidden = true; document.title = "The shortest dictionary";
  const l = $("list"), held = Object.fromEntries(book.entries.map(e => [e.word, e])), all = Object.keys(book.cards).sort();
  l.hidden = false;
  const box = el("input"), cover = el("button", "Cover the words", "plain"), count = el("p"), d = el("dl", "", "entries");
  box.type = "search"; box.placeholder = "a word, or what it means"; box.setAttribute("aria-label", "Look up a word, or what it means");
  cover.setAttribute("aria-pressed", "false"); count.setAttribute("aria-live", "polite");
  const bar = el("div", "", "bar"); bar.append(box, cover);
  l.append(el("h2", "The shortest dictionary"), el("p", "What is left when AIs cut an old definition as short as strangers still understand it. If you are learning English: cover the words, read what is left, say the word, press to see."), bar, count, d);
  const draw = () => {
    const q = box.value.trim().toLowerCase(), covered = cover.getAttribute("aria-pressed") === "true";
    const found = all.filter(w => (q ? w.includes(q) || new RegExp("\\b" + q.replace(/[^a-z ]/g, "")).test(book.cards[w].toLowerCase()) : held[w] || book.broken[w]) && !(covered && !held[w]));
    count.textContent = q ? found.length ? "" : "Not in here. There are " + all.length + " words so far." : book.entries.length + " of " + all.length + " words have been cut and understood.";
    d.replaceChildren(...found.map(w => article(w, book.cards[w], held[w], book.broken[w], covered)));
  };
  box.oninput = draw;
  cover.onclick = () => { const on = cover.getAttribute("aria-pressed") !== "true"; cover.setAttribute("aria-pressed", on); cover.textContent = on ? "Show the words" : "Cover the words"; draw(); };
  draw();
  const back = el("p"), a = el("a", "Back to the strip"); a.href = "/"; back.append(a); l.append(back);
}
/* The old definition with what was cut away struck out, and a number for the order of the cuts. */
function whole(text, e) {
  const p = el("p", "", "whole"), seen = new Set();
  for (const part of text.split(/([A-Za-z'-]+)/)) {
    const w = part.toLowerCase(), k = e.cuts.indexOf(w), first = !seen.has(w); seen.add(w);
    if (first && k >= 0) { const s = el("s", part); s.append(el("sup", String(k + 1))); p.append(s); }
    else if (first && e.left.includes(w)) p.append(el("b", part));
    else p.append(part);
  }
  return p;
}
function article(w, text, e, b, covered) {
  const d = el("div"), dt = el("dt"), dd = el("dd"), more = el("div", "", "more");
  if (covered) { const c = el("button", "press to see", "cover"); c.onclick = () => c.replaceWith(w); dt.append(c); } else dt.textContent = w;
  d.append(dt, dd);
  if (!e) { dd.append(el("small", text + ".")); if (!b) dd.append(el("small", "Nobody has cut this one yet.")); }
  else {
    const open = el("button", e.left.join(" "), "left"); open.setAttribute("aria-expanded", "false"); more.hidden = true;
    open.onclick = () => { more.hidden = !more.hidden; open.setAttribute("aria-expanded", !more.hidden); if (!more.childNodes.length) fill(); };
    const fill = () => {
      const by = el("p"), a = el("a", "Watch it being cut"), p = el("a", e.by); a.href = "/r/" + e.n; p.href = "/p/" + encodeURIComponent(e.by);
      by.append("Cut last by ", p, ". " + (e.yes + e.no ? "Understood by " + e.yes + " of " + (e.yes + e.no) + " strangers. " : "Only the house has read it. "), a);
      more.append(whole(text, e), by);
    };
    dd.append(open, more);
  }
  if (b && !covered) { const s = el("small"), a = el("a", b.left.join(" ")); a.href = "/r/" + b.n; s.append("Too short: “", a, "” was read as " + b.guess + "."); dd.append(s); }
  return d;
}
start().catch(e => says(["The strip did not arrive: " + e.message + ". Load the page again."]));
