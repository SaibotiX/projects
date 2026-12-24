"use strict";
// The key comes in the address the program printed; it is taken out of sight and kept for this tab.
if (location.hash.length > 1) {
  sessionStorage.access = location.hash.slice(1);
  history.replaceState(null, "", "/");
}
let desk = sessionStorage.desk || "own", view = "start", state = null, open = null, found = [];
const main = document.querySelector("main"), nav = document.querySelector("nav");

function el(tag, given, ...inside) {
  const svg = ["svg", "path", "line", "circle"].includes(tag);
  const e = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(given || {})) {
    if (k === "class") e.setAttribute("class", v);
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...inside.flat().filter(x => x != null && x !== false));
  return e;
}
const link = (text, onclick) => el("button", {class: "link", onclick}, text);

async function call(what, given, method = "POST") {
  const headers = {"X-Key": sessionStorage.access || ""};
  let body = null;
  if (given instanceof File) { headers["X-Name"] = encodeURIComponent(given.name); body = given; }
  else if (method === "POST") body = JSON.stringify(given || {});
  let answer;
  try { answer = await fetch("/api/" + desk + "/" + what, {method, headers, body}); }
  catch { throw new Error("The program no longer answers. Start it again with python3 start.py."); }
  const got = await answer.json();
  if (!answer.ok) throw new Error(got.error);
  return got;
}
let hush;
function tell(text) {
  clearTimeout(hush);
  document.getElementById("told").textContent = text;
  hush = setTimeout(() => { document.getElementById("told").textContent = ""; }, 7000);
}
async function act(what, given, then) {
  try { state = await call(what, given); if (then) then(); draw(); }
  catch (e) { tell(e.message); }
}

const months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const date = t => { const d = new Date(t * 1000); return d.getDate() + " " + months[d.getMonth()] + " " + d.getFullYear(); };
const month = t => { const d = new Date(t * 1000); return months[d.getMonth()] + " " + d.getFullYear(); };
const count = (n, one, many) => n.toLocaleString("en") + " " + (n === 1 ? one : many || one + "s");
function pause(days) {
  if (days < 14) return count(days, "day");
  if (days < 70) return count(Math.round(days / 7), "week");
  return count(Math.round(days / 30.4), "month");
}

// Strokes with a red pencil, five to a bundle; a little crooked, but the same each time.
function tally(n, size = 1) {
  const shown = Math.min(n, 20), bundles = Math.ceil(shown / 5), perRow = 2;
  const rows = Math.ceil(bundles / perRow), w = Math.min(bundles, perRow) * 62, h = rows * 42;
  const svg = el("svg", {class: "tally", viewBox: "0 0 " + w + " " + h, width: w * size, height: h * size,
    role: "img", "aria-label": count(n, "time")});
  for (let i = 0; i < shown; i++) {
    const b = Math.floor(i / 5), k = i % 5, x = (b % perRow) * 62 + 9, y = Math.floor(b / perRow) * 42 + 5;
    const j = Math.sin(i * 7.3) * 2;
    const d = k < 4 ? "M" + (x + k * 11 + j) + " " + (y + j) + "q" + j + " 14 " + (-j) + " 30"
      : "M" + (x - 6) + " " + (y + 25 + j) + "L" + (x + 41) + " " + (y + 5 - j);
    svg.append(el("path", {d, "stroke-width": 3.4}));
  }
  return svg;
}
function strip(days) {
  const from = Math.min(...state.things.filter(t => t.days).map(t => t.days[0])), to = state.now / 86400;
  const at = d => 1 + 98 * (d - from) / Math.max(1, to - from);
  return el("svg", {class: "strip", "aria-hidden": "true"}, el("line", {x1: "0%", x2: "100%", y1: 10, y2: 10}),
    days.map(d => el("circle", {cx: at(d) + "%", cy: 10, r: 4.5})));
}
const host = url => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return ""; } };

// ---- pages

function start() {
  const file = el("input", {type: "file", id: "file", hidden: true, onchange: e => e.target.files[0] && take("add", e.target.files[0])});
  const mine = el("div", null, el("h2", null, "Look into yours"),
    el("p", {class: "soft"}, "Read on this computer. What I read stays in memory until you close the program; only the cards you write are kept."),
    found.map(s => el("div", {class: "source"},
      el("span", null, s.name, el("small", null, "last used " + date(s.changed))),
      el("button", {class: "plain", onclick: () => take("read", {path: s.path})}, "Read it"))),
    !found.length && el("p", null, "I found no browser history on this computer. Add a file instead."),
    el("div", {class: "source"}, el("span", null, "A file", el("small", null, "e-reader, AI chats, or your phone’s searches")),
      el("button", {class: "plain", onclick: () => file.click()}, "Choose"), file),
    el("details", null, el("summary", null, "Which files, and where they are"), el("ul", null,
      el("li", null, "Kindle: plug it in; it then appears above. The file is system/vocabulary/vocab.db."),
      el("li", null, "KOReader: koreader/settings/lookup_history.lua on the reader."),
      el("li", null, "ChatGPT or Claude: ask for your data in the settings, under data or privacy, and choose the zip they send."),
      el("li", null, "What you searched on your phone: takeout.google.com, My Activity, only Search, and choose JSON instead of HTML."),
      el("li", null, "Another browser: Firefox calls the file places.sqlite; Chrome and its relatives call it History, and forget after 90 days."))));
  const nora = el("div", null, el("h2", null, "Or see Nora’s first"),
    el("p", null, "Nora is invented. She cooks, writes a little Python, learns Portuguese and reads Jane Austen, and she forgets the same things as everybody."),
    el("p", null, "Make her a sheet, hang it, and let ten weeks pass to see what became of it."),
    el("button", {class: "go", onclick: () => enter("example")}, "Open Nora’s history"));
  return el("div", {class: "paper"}, el("div", {class: "opening"},
    el("div", {class: "fact"}, tally(9, 1.6), el("p", {class: "big"}, "how long to boil an egg"),
      el("p", {class: "soft"}, "asked nine times in two years, forgotten every time")),
    el("div", null, el("h1", null, "Your browser knows what you can never remember."),
      el("p", null, "Everybody has a dozen small things they look up, forget, and look up again. This finds yours in the history you already have, and puts the answers on one sheet for the wall."),
      el("p", null, "Months later it looks again. What you no longer look up, you know, and it can come off the wall."))),
    el("div", {class: "ways"}, mine, nora));
}
async function take(what, given) {
  tell("Reading. A long history takes a few seconds.");
  await act(what, given, () => { view = back() ? "since" : "list"; const r = state.read[state.read.length - 1];
    tell("Read " + count(r.count, "entry", "entries") + " since " + month(r.first) + "."); });
}
const back = () => state.cards.some(c => c.verdict && ["again", "known"].includes(c.verdict.say));
async function enter(which) {
  desk = which; sessionStorage.desk = which;
  if (which === "example") await act("restart", {}, () => { view = "list"; });
  else { state = await call("state", null, "GET"); view = "start"; draw(); }
}

const GROUPS = [["questions", "Questions", ""],
  ["measures", "Measures", "Every time another number, always the same two units. You need no answer here but the ladder; it is already worked out."],
  ["words", "Words", ""], ["pages", "Pages you keep going back to", "No question was typed, so I only know the page."],
  ["covered", "Face down", "These may be private, so they lie face down and never go on a sheet by themselves."],
  ["changes", "No sheet helps here", "You look these up because the answer changes."]];
function list() {
  if (!state.events) return empty("Nothing has been read yet.", "Read a history");
  const things = state.things.filter(t => t.group !== "changes" && t.group !== "covered");
  const out = el("div", {class: "paper"},
    el("h1", null, things.length ? count(things.length, "thing") + " that will not stay in " + (desk === "example" ? "Nora’s" : "your") + " head" : "Nothing keeps slipping away"),
    el("p", null, things.length ? "Found among " + count(state.asked, "different question") + ". Each was asked, left alone for at least six days, and asked again, more than once. Choose the ones worth a place on the wall; six or eight make a good sheet."
      : "No question in this history was asked again after a pause of six days, at least twice. A longer history shows more; you can add another."));
  for (const [key, title, note] of GROUPS) {
    const rows = state.things.filter(t => t.group === key);
    if (rows.length) out.append(el("section", null, el("h2", null, title), note && el("p", {class: "soft"}, note), rows.map(row)));
  }
  out.append(el("p", {class: "soft line"}, el("span", null, "Read: " + state.read.map(r => r.name + " since " + month(r.first)).join(", ") + "."),
    desk === "own" && link("Read another", () => go("start")),
    desk === "own" && link("Forget what was read", () => act("forget", {}, () => { view = "start"; })),
    state.hidden > 0 && link("Bring back " + count(state.hidden, "removed thing"), () => act("unhide"))));
  return out;
}
function row(t) {
  if (t.group === "covered") return el("div", {class: "row"}, tally(t.times),
    el("h3", null, "Something looked up on " + count(t.times, "day")),
    el("div", {class: "acts"}, link("Turn it over", () => act("turn", {id: t.id})), link("Remove", () => act("hide", {id: t.id}))));
  const since = month(t.days[0] * 86400);
  return el("div", {class: "row"}, tally(t.times),
    el("div", null, el("h3", null, t.label),
      el("p", {class: "soft"}, "On " + count(t.times, "day") + " since " + since + (t.group === "changes" ? "" : ". It lasts about " + pause(t.gap) + ", then it is gone") + "."),
      strip(t.days)),
    el("div", {class: "acts"},
      t.group !== "changes" && (t.card ? link("On your sheet", () => go("sheets"))
        : el("button", {class: "plain", id: "w" + t.id, "aria-expanded": String(open === t.id), onclick: () => { open = open === t.id ? null : t.id; draw(); const q = document.querySelector(".edit textarea"); if (q) q.focus(); }},
          t.ladder ? "Take the ladder" : "Write the answer")),
      link("Remove", () => act("hide", {id: t.id}))),
    open === t.id && editor(t.id, t.label, "", guess(t), t));
}
// Only a first tick in the form; the person decides.
function guess(t) {
  if (t.group === "words") return "Bookmark";
  if (t.group === "measures") return /°|cup|sp|oz|ml|g\b|pint/.test(t.label) ? "Kitchen" : "Workshop";
  return /\b(boil|bake|cook|roast|egg|eggs|rice|oven|fork|recipe|dough|kochen|backen|ei|eier|reis)\b/i.test(t.label) ? "Kitchen" : "Desk";
}

function editor(id, question, answer, place, t) {
  const q = el("input", {type: "text", id: "q", maxlength: 200}), a = el("textarea", {id: "a", maxlength: 600}), wrong = el("p", {class: "wrong", role: "alert"}), offers = el("div");
  q.value = question; a.value = answer;
  const save = async () => {
    const at = document.querySelector("input[name=place]:checked");
    try {
      state = await call("write", {id, question: q.value, answer: a.value, place: at ? at.value : ""});
      open = null; draw(); tell("It is on the sheet for: " + at.value + ".");
    } catch (e) { wrong.textContent = e.message; }
  };
  const look = async e => {
    const b = e.target; b.disabled = true; offers.replaceChildren(el("p", null, "Looking …"));
    try {
      const got = await call("suggest", {id});
      offers.replaceChildren(el("p", {class: "soft"}, got.lines.length ? "Lines from " + (host(got.from) || got.from) + ". Choose one and shorten it; whether it is right, you must judge."
        : "I found no line there that looks like an answer. Open the page and write it yourself."),
        el("ul", {class: "offers"}, got.lines.map(l => el("li", null, el("button", {onclick: () => { a.value = l; a.focus(); }}, l)))));
    } catch (x) { offers.replaceChildren(el("p", {class: "wrong"}, x.message)); }
    b.disabled = false;
  };
  const page = t && host(t.page);
  return el("div", {class: "edit"},
    t && t.wordings.length > 0 && el("p", {class: "soft"}, "Also asked as: " + t.wordings.join(" · ")),
    t && t.context && el("p", null, "It stood in this sentence: ", el("span", {class: "quote"}, t.context)),
    t && t.ladder && ladder(t.ladder),
    el("label", {for: "q"}, "On the sheet it says"), q,
    el("label", {for: "a"}, t && t.ladder ? "A note beside it, if you like" : "The answer, as short as you can"), a,
    t && !t.ladder && t.group !== "pages" && (page || !t.context) && el("div", {class: "line"},
      el("button", {class: "plain", onclick: look}, page ? "Find it on " + page : "Take it from the AI’s last answer"),
      page && el("a", {href: t.page, target: "_blank", rel: "noreferrer"}, "Open the page"),
      page && el("span", {class: "soft"}, "Asks " + page + " for that page once.")),
    t && t.group === "pages" && el("p", null, el("a", {href: t.page, target: "_blank", rel: "noreferrer"}, "Open " + page), " and write down what you go there for."),
    offers,
    el("fieldset", null, el("legend", null, "Where do you need it?"), state.places.map(p =>
      el("label", null, el("input", {type: "radio", name: "place", value: p, checked: p === place}), p))),
    wrong, el("div", {class: "line"}, el("button", {class: "go", onclick: save}, "Put it on the sheet"),
      link("Not now", () => { open = null; draw(); })));
}
function ladder(l) {
  return el("table", {class: "ladder"}, el("thead", null, el("tr", null, el("th", null, l.a), el("th", null, l.b))),
    el("tbody", null, l.rungs.map(r => el("tr", {class: r.asked ? "asked" : ""}, el("td", null, r.a), el("td", null, r.b)))));
}
function empty(text, button, to = "start") {
  return el("div", {class: "paper"}, el("h1", null, text), el("button", {class: "go", onclick: () => go(to)}, button));
}

function sheets() {
  const cards = state.cards.filter(c => !c.learned);
  if (!cards.length) return empty("No sheet yet. Write an answer first.", "What you keep looking up", state.events ? "list" : "start");
  return state.places.filter(p => cards.some(c => c.place === p)).flatMap(p => {
    const here = cards.filter(c => c.place === p), fresh = here.filter(c => !c.hung).length;
    const sheet = el("section", {class: "paper sheet", "aria-label": p}, el("h2", null, p), el("div", {class: "cards"}, here.map(card)));
    const print = () => { document.querySelectorAll(".printing").forEach(s => s.classList.remove("printing")); sheet.classList.add("printing"); window.print(); };
    return [el("div", {class: "tools"}, el("button", {class: "go", onclick: print}, "Print this sheet"),
      fresh ? el("button", {class: "plain", onclick: () => act("hang", {place: p}, () => tell("Good. From today I count whether you still look these up."))}, "It hangs now")
        : el("span", null, "Hanging since " + date(Math.min(...here.map(c => c.hung))) + "."),
      fresh > 0 && fresh < here.length && el("span", null, count(fresh, "card") + " not on the printed sheet yet.")), sheet];
  });
}
function card(c) {
  if (open === c.id) return el("div", {class: "card noprint"}, editor(c.id, c.question, c.answer, c.place));
  return el("div", {class: "card"}, el("p", {class: "q"}, c.question),
    c.ladder && ladder(c.ladder), c.answer && el("p", {class: "a"}, c.answer),
    c.context && el("p", {class: "quote"}, c.context),
    el("div", {class: "foot"}, tally(c.times, .5), el("span", {class: "line noprint"},
      link("Change", () => { open = c.id; draw(); }), link("Take off", () => act("remove", {id: c.id})))));
}

function since() {
  const hung = state.cards.filter(c => c.verdict), learned = state.cards.filter(c => c.learned);
  if (!hung.length && !learned.length) return empty("Nothing hangs yet.", "Your sheets", "sheets");
  const part = say => hung.filter(c => c.verdict.say === say);
  const known = part("known"), again = part("again"), early = part("early"), unknown = part("unknown");
  const out = el("div", {class: "paper"}, el("h1", null, known.length || again.length ? "What became of the sheet" : "Too early to say"));
  const add = (title, note, cards, line, buttons) => cards.length && out.append(el("section", null, el("h2", null, title), el("p", {class: "soft"}, note),
    cards.map(c => el("div", {class: "fate"}, el("p", {class: "say"}, c.question), el("p", null, line(c)), buttons && el("div", {class: "line"}, buttons(c))))));
  add("Still looked up", "The answer hangs there and you ask the browser all the same. Perhaps it hangs in the wrong room, or says too much.", again,
    c => "Looked up on " + count(c.verdict.since, "day") + " since " + date(c.hung) + ". It hangs here: " + c.place + ".",
    c => [el("button", {class: "plain", onclick: () => { open = c.id; go("sheets", true); }}, "Move it or write it shorter")]);
  add("Not looked up any more", "Silent for at least twice as long as your usual pause. Either you know it, or one glance at the wall is enough. Cover the sheet and try.", known,
    c => "Before: about every " + pause(c.gap) + ". Now: not once in " + pause(c.verdict.watched) + ".",
    c => [el("button", {class: "plain", onclick: () => act("learned", {id: c.id})}, "I know it. Take it down"), el("span", {class: "soft"}, "or leave it hanging")]);
  add("Too early", "Silence means nothing until it has lasted longer than your usual pause.", early,
    c => c.verdict.watched >= 1 ? "Quiet for " + count(c.verdict.watched, "day") + " of the " + c.verdict.need + " it takes." : "It takes " + c.verdict.need + " days, because you usually forget it in about " + pause(c.gap) + ".");
  add("Cannot tell", "I keep no history myself, so I need to read it again.", unknown,
    c => "Last found in: " + c.verdict.missing.join(", ") + ".", () => [desk === "own" && link("Read it again", () => go("start"))]);
  if (learned.length) out.append(el("h2", null, "In your head"), el("p", null, learned.map(c => c.question).join(" · ")));
  if (desk === "example" && !state.later) out.append(waiting());
  return out;
}
const waiting = () => el("p", {class: "line"}, el("button", {class: "go", onclick: () => act("wait", {}, () => { view = "since"; scrollTo(0, 0); })}, "Let ten weeks pass"),
  el("span", {class: "soft"}, "Only in Nora’s invented life."));

// ---- frame

const PAGES = [["list", "What you keep looking up", list], ["sheets", "Your sheets", sheets], ["since", "Did it help?", since]];
function go(to, keep) { view = to; if (!keep) open = null; draw(); scrollTo(0, 0); main.focus({preventScroll: true}); }
function draw() {
  const used = state.events || state.cards.length;
  nav.replaceChildren(...(used ? PAGES.map(([key, name]) => el("button", {"aria-current": view === key && "page", onclick: () => go(key)}, name)) : []));
  const whose = document.getElementById("whose");
  whose.hidden = desk !== "example" || view === "start";
  whose.replaceChildren("Nora is invented, and so is what she looked up. ", link("Go to your own", () => enter("own")));
  main.replaceChildren(...[view === "start" ? start() : PAGES.find(p => p[0] === view)[2]()].flat());
}
document.getElementById("home").addEventListener("click", () => enter("own"));
(async () => {
  try {
    state = await call("state", null, "GET");
    if (desk === "example") view = "list";
    else { found = await call("sources", null, "GET"); if (state.events) view = back() ? "since" : "list"; else if (state.cards.length) view = "start"; }
    if (desk === "example") { desk = "own"; found = await call("sources", null, "GET"); desk = "example"; }
    draw();
  } catch (e) { main.replaceChildren(el("div", {class: "paper"}, el("h1", null, "This page cannot open yet"), el("p", null, e.message))); }
})();
