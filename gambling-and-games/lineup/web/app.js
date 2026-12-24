import { SIZE, dice, shuffle, clerk, lineUp, tooLittle, verdict, chanceOfPairs, envelope } from "./stats.js";
import { draw } from "./draw.js";
import { TYPES, TASK, typeOf, record, fresh, example, numbers, today, dayOf, isoOf, weekday } from "./cases.js";

const main = document.getElementById("main");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const dice1 = dice();
const secret = () => [...crypto.getRandomValues(new Uint8Array(24))].map((b) => "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"[b % 32]).join("");

// ---- what this browser keeps

const EMPTY = { cases: [], hall: {}, looked: {}, voter: secret(), ticket: null };
let S = load();
function load() {
  try { return { ...EMPTY, ...JSON.parse(localStorage.getItem("lineup")) }; } catch { return { ...EMPTY }; }
}
function save() {
  try { localStorage.setItem("lineup", JSON.stringify(S)); } catch { say("This browser does not let The Line-Up keep anything. Use “Save a copy” before you close it."); }
}
if (!localStorage.getItem("lineup")) save();
const ticket = () => { if (!S.ticket) { S.ticket = secret(); save(); } return S.ticket; };

// ---- small helpers

let hush;
function say(text) {
  const box = document.getElementById("say");
  box.textContent = text;
  clearTimeout(hush);
  hush = setTimeout(() => { box.textContent = ""; }, 7000);
}

async function ask(what, body) {
  let answer;
  try {
    answer = await fetch("/api/" + what, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch { throw new Error("The Line-Up does not answer. Check your connection and try again."); }
  const said = await answer.json();
  if (!answer.ok) throw new Error(said.error);
  return said;
}

/** Runs what a button does; a trouble is said aloud and the button works again. */
const doing = (work) => async (event) => {
  const button = event?.currentTarget;
  if (button?.tagName === "BUTTON") button.disabled = true;
  try { await work(event); } catch (error) { say(error.message); }
  if (button?.isConnected) button.disabled = false;
};
const on = (selector, kind, work) => main.querySelectorAll(selector).forEach((el) => el.addEventListener(kind, doing(work)));
const copyButton = () => on("[data-copy]", "click", async (e) => {
  await navigator.clipboard.writeText(document.getElementById(e.currentTarget.dataset.copy).value);
  say("Copied.");
});
const nice = (day) => new Date(day * 86400000).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" });
const times = (n) => (n === 1 ? "once" : n === 2 ? "twice" : n + " times");
const looksWord = (n) => (n === 1 ? "1 look" : n + " looks");

/** How often luck does the same, as people say it. */
function oneIn(share) {
  if (share <= .001) return "less than once in a thousand times";
  if (share > .42) return share > .75 ? "nearly every time" : "about every second time";
  return `about once in ${Math.round(1 / share)} times`;
}

function sheetOf(sheet, { real, chosen, notes, pick } = {}) {
  const tag = pick ? "button" : "div";
  return `<ul class="sheet">${sheet.pics.map((_, i) => `<li><${tag} class="suspect${i === real ? " real" : ""}${i === chosen ? " chosen" : ""}" ${pick ? `type="button" data-pick="${i}"` : ""}>
    <span class="pic">${draw(sheet, i)}</span><span class="no">${i + 1}${notes ? ` <small>${notes[i]}</small>` : ""}</span></${tag}></li>`).join("")}</ul>`;
}

// ---- pages. Each returns nothing and fills <main>; `stay` tells late answers whether the page is still there.

let page = 0, timer;
const show = (html) => { main.innerHTML = html; };

const HOOK = { days: 28, marks: 9 };
let hook = Array(HOOK.days).fill(0);

function home() {
  show(`<div class="two">
    <div><h1>Is it real, or is it luck?</h1>
      <p class="lead">Headaches after red wine. Rain at every weekend. A colleague who always gets the easy shift. Is there something in it, or does it only look that way?</p>
      <p class="lead">Try yourself against luck first. Say you had a headache on nine days in four weeks, and there was no reason at all for which ones. <b>Mark nine days the way pure luck would.</b></p>
    </div>
    <div class="box"><div class="month" id="hook">${"Mo Tu We Th Fr Sa Su".split(" ").map((d) => `<span>${d}</span>`).join("")}
      ${hook.map((x, i) => `<button type="button" data-i="${i}" class="${x ? "b" : ""}" aria-pressed="${!!x}">${i + 1}</button>`).join("")}</div>
      <div class="acts"><button type="button" id="hide">Hide mine among 19 made by luck</button><span id="left"></span></div></div>
  </div><div id="after"></div>
  <div class="two"><div><h2>Things people suspect</h2><p>Friday the 13th, the full moon, hot lottery numbers, a rocket in the cold. Fourteen famous suspicions with their real records. Can you pick the real one out of the line-up?</p><a class="button" href="#/hall">See the famous suspicions</a></div>
  <div><h2>Something you suspect</h2><p>Keep count for a few weeks, or type in what you have. The Line-Up hides your record among nineteen made by luck. Friends or strangers, who do not know what it is about, say which one stands out.</p><a class="button" href="#/new">Put my suspicion to the test</a></div></div>`);
  const count = () => {
    const n = hook.reduce((a, b) => a + b, 0), left = HOOK.marks - n;
    main.querySelector("#left").textContent = left > 0 ? `${left} to go` : left < 0 ? `${-left} too many` : "Nine days.";
    main.querySelector("#hide").disabled = left !== 0;
  };
  count();
  on("#hook button", "click", (e) => {
    const i = +e.currentTarget.dataset.i;
    hook[i] = 1 - hook[i];
    e.currentTarget.classList.toggle("b"); e.currentTarget.ariaPressed = String(!!hook[i]);
    count();
  });
  on("#hide", "click", () => {
    const { sheet, at } = lineUp({ kind: "days", ask: "bunches", cols: 7, on: hook }, dice1);
    const pairs = sheet.pics.map((p) => [...p].filter((x, i) => i && x === "1" && p[i - 1] === "1").length);
    const mine = pairs[at], below = chanceOfPairs(HOOK.days, HOOK.marks, mine), above = 1 - chanceOfPairs(HOOK.days, HOOK.marks, mine - 1);
    const touch = `Yours has ${mine || "no"} ${mine === 1 ? "pair" : "pairs"} of marked days in a row`;
    const text = below < .2
      ? [`Too tidy. Luck made nineteen of these; you made number ${at + 1}.`, `${touch}. Luck is that tidy only ${oneIn(below)}. Almost everybody spreads the days out, because bunches do not look like luck to us. They are exactly what luck looks like.`]
      : above < .2 ? [`Yours is number ${at + 1}, and it bunches more than luck does.`, `${touch}. Luck bunches that much only ${oneIn(above)}. Most people err the other way and spread the days out too evenly.`]
        : [`Not bad. Yours is number ${at + 1}, and it could pass for luck.`, `${touch}, and that is nothing unusual for luck. Most people spread the days out too evenly.`];
    main.querySelector("#after").innerHTML = `<div class="verdict" id="told" tabindex="-1"><h2>${text[0]}</h2><p>${text[1]}</p><p>That is why we suspect so much that is nothing: three bad days in a row feel like a reason. The number under each picture counts the pairs of marked days that follow each other.</p></div>
      ${sheetOf(sheet, { real: at, notes: pairs.map((n) => (n === 1 ? "1 pair" : n + " pairs")) })}`;
    main.querySelector("#told").focus();
    main.querySelector("#told").scrollIntoView({ behavior: "smooth" });
  });
}

let hallCases;
async function getHall() { return (hallCases ||= await (await fetch("hall.json")).json()); }
const WORDS = { real: "Real", luck: "Luck", open: "Hard to say" };

async function hall(stay) {
  const all = await getHall();
  if (!stay()) return;
  const seen = all.filter((c) => c.id in S.hall), found = seen.filter((c) => c.word === "real" && S.hall[c.id]).length;
  const real = seen.filter((c) => c.word === "real").length;
  show(`<h1>Famous suspicions</h1>
    <p class="lead">Every record here is real and comes with its source. It stands in a line-up with nineteen that luck made from the same material. If you can pick it out, there may be something in it. If you cannot, you know how much the suspicion is worth.</p>
    ${seen.length ? `<p><b>You have looked at ${seen.length} of ${all.length}.${real ? ` Of ${real} that had something in them you spotted ${found}.` : ""}</b></p>` : ""}
    <ul class="list">${all.map((c) => `<li><div class="what"><a href="#/hall/${c.id}">${esc(c.title)}</a><span>${esc(c.claim)}</span></div>${c.id in S.hall ? `<span class="word ${c.word}">${WORDS[c.word]}</span>` : `<a class="button plain" href="#/hall/${c.id}" aria-label="Look at ${esc(c.title)}">Look</a>`}</li>`).join("")}</ul>`);
}

async function hallCase(stay, id) {
  const all = await getHall(), n = all.findIndex((c) => c.id === id), c = all[n];
  if (!stay()) return;
  if (!c) return lost();
  const { sheet, at } = lineUp(c.data, dice1);
  show(`<h1>${esc(c.claim)}</h1><p class="lead">${esc(c.see)}</p><p class="soft">One of these is the real record. The other nineteen were made by luck just now. Choose one.</p><div id="told" tabindex="-1"></div><div id="sheet">${sheetOf(sheet, { pick: true })}</div>`);
  on("[data-pick]", "click", (e) => {
    const chosen = +e.currentTarget.dataset.pick, right = chosen === at, count = clerk(c.data, dice1, 4999), next = all[(n + 1) % all.length];
    if (!(id in S.hall)) { S.hall[id] = right; save(); }
    const head = right
      ? (c.word === "luck" ? `Number ${at + 1} is the real one. You guessed well, and it was a guess.` : `Yes, number ${at + 1} is the real one.`)
      : `You chose ${chosen + 1}. The real one is number ${at + 1}.`;
    main.querySelector("#sheet").innerHTML = sheetOf(sheet, { real: at, chosen });
    main.querySelector("#told").innerHTML = `<div class="verdict ${c.word}"><p><span class="word ${c.word}">${WORDS[c.word]}</span></p><h2>${head}</h2><p>${esc(c.story)}</p>
      <p><b>What to take along:</b> ${esc(c.lesson)}</p>
      <p class="soft small">Counted by arithmetic, luck makes something at least as suspicious ${oneIn(count.share)}. Source: <a href="${esc(c.link)}" rel="noreferrer">${esc(c.source)}</a></p>
      <div class="acts"><a class="button" href="#/hall/${next.id}">Next: ${esc(next.title)}</a><button type="button" class="plain" id="again">The same with new luck</button></div></div>`;
    on("#again", "click", () => hallCase(stay, id));
    main.querySelector("#told").focus({ preventScroll: true });
    main.querySelector("#told").scrollIntoView({ behavior: "smooth", block: "center" });
  });
}

// ---- my suspicions

const isDaily = (c) => ["days", "pair"].includes(typeOf(c).kind);
function mark(c, day, letter) {
  const key = isoOf(day), had = c.days[key] || "";
  const now = had.includes(letter) ? had.replace(letter, "") : [...had, letter].sort().join("");
  if (now) c.days[key] = now; else delete c.days[key];
  save();
}

function mine() {
  show(`<h1>My suspicions</h1>
    ${S.cases.length ? "" : `<p class="lead">Nothing here yet. Suspect something: it takes a minute, and one tap on the days when it happens.</p>`}
    <ul class="list">${S.cases.map((c) => {
      const need = tooLittle(record(c)), t = isoOf(today()), is = (l) => (c.days[t] || "").includes(l);
      const button = (l, text) => `<button type="button" class="${is(l) ? "" : "plain"}" data-id="${c.id}" data-l="${l}" aria-pressed="${is(l)}">${esc(text)}${is(l) ? " ✓" : ""}</button>`;
      return `<li><div class="what"><a href="#/case/${c.id}">${esc(c.name)}</a><span class="soft">${c.made ? "Made-up example. " : ""}${need ? `Still needs ${need}.` : "Ready for a line-up."}</span></div>
        ${isDaily(c) && !c.made ? `<div class="acts">${typeOf(c).kind === "pair" ? button("a", "Today: " + c.names[0]) + button("b", "Today: " + c.names[1]) : button("b", "It happened today")}</div>` : ""}</li>`;
    }).join("")}</ul>
    <div class="acts"><a class="button" href="#/new">New suspicion</a><button type="button" class="plain" id="copy">Save a copy</button><button type="button" class="plain" id="back">Bring back a copy</button><input type="file" id="file" accept=".json" hidden></div>
    <p class="soft">All of this is only in this browser. The copy is a file with your suspicions and your ticket; use it on a new computer, or before you clear the browser.</p>`);
  on("[data-l]", "click", (e) => { const { id, l } = e.currentTarget.dataset; mark(S.cases.find((c) => c.id === id), today(), l); mine(); });
  on("#copy", "click", () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([JSON.stringify(S)], { type: "application/json" }));
    link.download = "the-line-up.json"; link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 9000);
  });
  on("#back", "click", () => main.querySelector("#file").click());
  on("#file", "change", async (e) => {
    let got;
    try { got = JSON.parse(await e.target.files[0].text()); } catch { got = null; }
    if (!Array.isArray(got?.cases) || !got.voter || got.cases.some((c) => !TYPES.some((t) => t.id === c.type))) throw new Error("This file is not a copy from The Line-Up.");
    const have = new Set(got.cases.map((c) => c.id));
    const other = S.ticket && got.ticket && S.ticket !== got.ticket ? S.ticket : null;
    S = { ...EMPTY, ...got, ticket: got.ticket || S.ticket, cases: [...got.cases, ...S.cases.filter((c) => !have.has(c.id))] };
    save(); mine();
    say(other ? `Your copy is back. The ticket used until now was ${other}; write it down if it holds eyes.` : "Your copy is back.");
  });
}

function choose() {
  show(`<h1>What do you suspect?</h1><p class="lead">Choose what it sounds most like. You settle now what counts, before anybody looks; that is half of being fair.</p>
    <div class="kinds">${TYPES.map((t) => `<a href="#/new/${t.id}"><h3>${t.title}</h3><span>${t.eg}</span></a>`).join("")}</div>`);
}

function setUp(_, id) {
  const t = TYPES.find((x) => x.id === id);
  if (!t) return lost();
  const daily = ["days", "pair"].includes(t.kind);
  const two = { pair: ["The first thing", "Red wine in the evening", "What follows it", "Headache"], groups: ["The one", "Along the road", "The other", "Through the park"] }[t.id];
  show(`<h1>${t.title}</h1><form class="box"><label for="name">Your suspicion in your own words</label><input id="name" maxlength="120" required placeholder="${esc(t.eg.replace(/[“”]/g, ""))}" autocomplete="off">
    <p class="soft small">Only you see this. It never leaves this browser.</p>
    ${two ? `<label for="a">${two[0]}</label><input id="a" maxlength="40" required placeholder="${two[1]}" autocomplete="off"><label for="b">${two[2]}</label><input id="b" maxlength="40" required placeholder="${two[3]}" autocomplete="off">` : ""}
    ${t.id === "pair" ? `<label for="lag">When does it follow?</label><select id="lag"><option value="0">On the same day</option><option value="1">On the day after</option></select>` : ""}
    ${daily ? `<label>Count from</label><label class="tick"><input type="radio" name="from" value="now" checked><span><b>Today.</b> The best way. The days that gave you the idea cannot also be the proof of it.</span></label>
      <label class="tick"><input type="radio" name="from" value="old"><span>An earlier day, because I have it written down</span></label><input type="date" id="date" min="${isoOf(today() - 700)}" max="${isoOf(today())}" value="${isoOf(today() - 60)}" aria-label="The first day of my notes" hidden>` : ""}
    <div class="acts"><button>Start</button><button type="button" class="plain" id="made">Show me with made-up data</button></div></form>`);
  const begin = (c) => { S.cases.unshift(c); save(); location.hash = "#/case/" + c.id; };
  on("[name=from]", "change", () => { main.querySelector("#date").hidden = main.querySelector("[name=from]:checked").value === "now"; });
  on("#made", "click", () => begin(example(t.id, dice1)));
  main.querySelector("form").addEventListener("submit", (e) => {
    e.preventDefault();
    const val = (x) => main.querySelector(x)?.value.trim();
    const old = main.querySelector("[name=from]:checked")?.value === "old";
    if (old && !(dayOf(val("#date")) <= today() && dayOf(val("#date")) >= today() - 700)) return say("Choose a first day within the last two years.");
    const c = fresh(t.id, val("#name"), old ? val("#date") : isoOf(today()));
    c.hindsight = !daily || old; c.names = [val("#a") || "", val("#b") || ""]; c.lag = +(val("#lag") || 0);
    begin(c);
  });
}

function calendar(c, letter) {
  const first = dayOf(c.from), last = c.until ? dayOf(c.until) : today(), cells = [];
  for (let d = first - weekday(first); d < first; d++) cells.push("<span></span>");
  for (let d = first; d <= last; d++) {
    const date = new Date(d * 86400000), has = c.days[isoOf(d)] || "", dayNo = date.getUTCDate();
    const names = [has.includes("a") && c.names[0], has.includes("b") && (c.names[1] || "it happened")].filter(Boolean).join(", ");
    cells.push(`<button type="button" class="${[...has].join(" ")}" data-day="${d}" aria-pressed="${has.includes(letter)}" aria-label="${esc(nice(d) + (names ? ": " + names : ""))}">${dayNo}${dayNo === 1 || d === first ? `<small>${date.toLocaleDateString("en-GB", { timeZone: "UTC", month: "short" })}</small>` : ""}</button>`);
  }
  return `<div class="month">${"Mo Tu We Th Fr Sa Su".split(" ").map((d) => `<span>${d}</span>`).join("")}${cells.join("")}</div>`;
}

let letter = "a";
function entry(c, changed) {
  const kind = typeOf(c).kind, read = (text) => { const v = numbers(text); return v.length ? `${v.length} numbers: ${v.join(" · ")}` : "No numbers yet."; };
  const box = main.querySelector("#entry");
  const redo = () => { save(); entry(c, changed); changed(); };
  if (isDaily(c)) {
    if (kind === "days") letter = "b";
    box.innerHTML = `${kind === "pair" ? `<div class="key" role="group" aria-label="What a tap marks"><label class="tick"><input type="radio" name="l" value="a" ${letter === "a" ? "checked" : ""}><span><i class="y"></i>${esc(c.names[0])}</span></label><label class="tick"><input type="radio" name="l" value="b" ${letter === "b" ? "checked" : ""}><span><i></i>${esc(c.names[1])}</span></label></div><p class="soft">Choose one of the two, then tap its days. A day can have both.</p>` : `<p class="soft">Tap the days on which it happened.</p>`}${calendar(c, letter)}`;
    on("[name=l]", "change", (e) => { letter = e.target.value; entry(c, changed); });
    on("[data-day]", "click", (e) => {
      const day = +e.currentTarget.dataset.day; mark(c, day, letter); redo(); main.querySelector(`[data-day="${day}"]`).focus();
    });
  } else if (kind === "row") {
    box.innerHTML = `<p class="soft">Enter the results one after another, oldest first.</p><div class="results acts"><button type="button" data-r="1">Good</button><button type="button" class="plain" data-r="0">Not good</button><button type="button" class="plain" data-r="x">Undo</button></div><p class="run" aria-live="polite">${[...c.row].map((r) => (r === "1" ? "■" : "□")).join("") || "Nothing yet."}</p>`;
    on("[data-r]", "click", (e) => { const r = e.currentTarget.dataset.r; c.row = r === "x" ? c.row.slice(0, -1) : c.row.length < 900 ? c.row + r : c.row; redo(); main.querySelector(`[data-r="${r}"]`).focus(); });
  } else if (kind === "tally") {
    box.innerHTML = `<p class="soft">Who or what, and how many times. Write down everybody who could have been it, also with nought. Everybody must have had the same number of chances.</p>${c.tally.map(([name, n], i) => `<div class="tallyrow"><input data-t="${i}" value="${esc(name)}" maxlength="40" placeholder="Name" aria-label="Name ${i + 1}"><input data-n="${i}" type="number" min="0" max="5000" value="${n}" aria-label="How many times, name ${i + 1}"></div>`).join("")}<button type="button" class="plain" id="row">One more name</button>`;
    on("[data-t]", "input", (e) => { c.tally[+e.target.dataset.t][0] = e.target.value; save(); changed(); });
    on("[data-n]", "input", (e) => { c.tally[+e.target.dataset.n][1] = Math.min(5000, Math.max(0, Math.round(+e.target.value) || 0)); save(); changed(); });
    on("#row", "click", () => { if (c.tally.length < 60) c.tally.push(["", 0]); redo(); main.querySelector(`[data-t="${c.tally.length - 1}"]`)?.focus(); });
  } else {
    const field = (key, label) => `<label for="${key}">${esc(label)}</label><textarea id="${key}" rows="3" placeholder="For example 27, 31, 24.5, 29">${esc(c[key])}</textarea><p class="soft small" id="read-${key}">${read(c[key])}</p>`;
    box.innerHTML = kind === "groups" ? field("one", c.names[0]) + field("two", c.names[1]) : field("one", "The numbers, oldest first");
    on("textarea", "input", (e) => { c[e.target.id] = e.target.value.slice(0, 6000); main.querySelector("#read-" + e.target.id).textContent = read(c[e.target.id]); save(); changed(); });
  }
}

function casePage(stay, id) {
  const c = S.cases.find((x) => x.id === id);
  if (!c) return lost("This suspicion is not in this browser. If you saved a copy, bring it back under “My suspicions”.");
  const type = typeOf(c);
  show(`<h1>${esc(c.name)}</h1>${c.made ? `<p class="warn">This is made-up data, to show how it works.</p>` : ""}
    <div class="two"><section class="box"><h3>What happened</h3><div id="entry"></div></section><section><div id="ready"></div></section></div>
    <div id="round" tabindex="-1"></div>
    <details><summary>Delete this suspicion</summary><div class="acts"><button type="button" class="plain" id="gone">Delete it for good</button></div></details>`);
  const ready = () => {
    const d = record(c), need = tooLittle(d), last = c.rounds.at(-1), same = last && last.of === JSON.stringify(d);
    main.querySelector("#ready").innerHTML = `<h3>The line-up</h3>${need ? `<p>Not yet. Your record still needs <b>${need}</b>.</p>${isDaily(c) ? "<p>Come back on a day when it happens and tap once. “My suspicions” has a button for today.</p>" : ""}`
      : same ? "<p>The line-up below was made from this record. If you add to it, you can make a new one.</p>"
        : `<p>Your record can stand in a line-up. Nineteen others are made by luck from the same material, so that they differ in one thing only: in them your suspicion is certainly wrong.</p>
          <p class="soft">The more there is to see, the better eyes can judge. A handful of days shows only a very strong pattern.</p>
          ${c.rounds.length ? `<p class="warn">You have put this suspicion to the test ${times(c.rounds.length)}. Each new try gives luck another chance to look like something.</p>` : ""}
          <div class="acts"><button type="button" id="make">${last ? "Make a new line-up" : "Make the line-up"}</button></div>`}`;
    on("#make", "click", () => {
      const { sheet, at } = lineUp(d, dice1);
      c.rounds.push({ of: JSON.stringify(d), sheet, at, salt: secret(), clerk: clerk(d, dice1, 4999).share, seen: false });
      save(); ready(); round(true);
    });
  };
  const round = (jump) => { const r = c.rounds.at(-1); if (r) roundView(stay, c, r, type, () => round()); if (jump) main.querySelector("#round").scrollIntoView({ behavior: "smooth" }); };
  entry(c, ready); ready(); round();
  on("#gone", "click", async () => {
    const r = c.rounds.at(-1);
    if (r?.id && !r.result) await ask("open", { id: r.id, key: r.key, at: r.at, salt: r.salt }).catch(() => {});   // returns unused eyes
    S.cases = S.cases.filter((x) => x !== c); save(); location.hash = "#/mine";
  });
}

const VERDICTS = {
  none: () => ["Nobody has looked.", "Nothing can be said."],
  stands: () => ["Yours stood out.", "If there were only luck, the real record would come out on top in one line-up out of twenty. It came out on top. That is no proof, but a good reason to take it seriously."],
  unsure: (v) => ["Yours was near the top, but not alone.", `${v.place} of the 20 pictures got at least as many looks as yours. Luck does as well as that ${times(v.place)} in 20. That is no proof. Keep counting for some weeks and try again.`],
  luck: (v) => ["Yours went under in the crowd.", `${v.place} of the 20 pictures got at least as many looks as yours. If your suspicion is true, it does not show in this record. A weak effect, or few days, can hide.`],
};

function roundView(stay, c, r, type, redo) {
  clearTimeout(timer);
  const box = main.querySelector("#round"), link = r.id ? `${location.origin}/#/see/${r.id}` : "";
  if (r.result) {
    const v = verdict(r.result.looks, r.at), [head, text] = VERDICTS[v.word](v);
    box.innerHTML = `<div class="verdict ${v.word}"><h2>${head}</h2><p>${text}</p><p>${looksWord(v.total)} in all, ${v.mine} at yours, number ${r.at + 1}.${r.result.computer ? ` ${r.result.computer === v.total ? "All" : r.result.computer} of them came from practice jurors played by the computer.` : ""} By arithmetic, luck makes something at least as suspicious ${oneIn(r.clerk)}.</p>
      ${v.word === "stands" || v.word === "unsure" ? `<p>A pattern says <b>that</b>, never <b>why</b>. Two things can go together because of a third.${c.hindsight ? " And these notes are perhaps what gave you the idea. Start again from today; if it is real, it will stand out again." : ""}</p>` : ""}
      <p class="soft">If it is about your health, this is no reason to put off a doctor, whatever it says.</p></div>${sheetOf(r.sheet, { real: r.at, notes: r.result.looks.map((n) => (n ? looksWord(n) : "–")) })}`;
    return;
  }
  box.innerHTML = `<h2>Your line-up</h2><p>${type.ask} ${r.seen ? `Yours is number ${r.at + 1}.` : "You know your own days, so your eye does not count, but try: could you find it?"}</p>
    ${sheetOf(r.sheet, r.seen ? { real: r.at } : {})}
    <div class="acts">${r.seen ? "" : `<button type="button" class="plain" id="mine">Show me mine</button>`}${r.id ? "" : `<button type="button" id="seal">Let others look</button>`}</div>
    ${r.seen ? `<p>By arithmetic alone, luck makes something at least as suspicious <b>${oneIn(r.clerk)}</b>. The arithmetic knows what you suspect. Now see whether it also strikes people who do not.</p>` : ""}
    ${r.id ? `<div class="two"><div class="box"><h3>Friends</h3><p>Send them this. They see twenty pictures and no word about what it is. One honest look is enough to begin.</p><div class="copy"><input id="link" readonly value="${esc(link)}" aria-label="Link for friends"><button type="button" data-copy="link">Copy</button></div></div>
      <div class="box"><h3>A jury of twelve strangers</h3><div id="jury"><p class="soft">Asking…</p></div></div></div>
      <div id="end"></div>` : ""}`;
  on("#mine", "click", () => { r.seen = true; save(); redo(); });
  on("#seal", "click", async () => {
    const key = secret(), seal = await envelope(r.at, r.salt);
    r.id = (await ask("new", { sheet: r.sheet, seal, key })).id; r.key = key; save(); redo();
  });
  copyButton();
  if (!r.id) return;
  const watch = async () => {
    const [view, purse] = await Promise.all([ask("view", { id: r.id, key: r.key }), ask("purse", { ticket: ticket() })]);
    if (!stay() || !main.querySelector("#jury") || r.result) return;
    const jury = main.querySelector("#jury"), end = main.querySelector("#end");
    const state = [view.wanted, view.count, purse.eyes].join();
    if (jury.dataset.state !== state) {
      jury.dataset.state = state;
      jury.innerHTML = view.wanted ? `<p>The jury is sitting. <b>${view.wanted} of ${purse.jury}</b> have still to look.${purse.practice ? " In this practice copy the computer plays them, two seconds each." : ""}</p>`
        : r.called ? "<p>All twelve have looked.</p>"
          : `<p>They know neither you nor the question. A jury takes twelve eyes; you have <b>${purse.eyes}</b>.</p><div class="acts">${purse.eyes >= purse.jury ? `<button type="button" id="call">Call the jury</button>` : `<a class="button" href="#/bench">Earn eyes by looking</a><a class="button plain" href="#/ticket">Buy eyes</a>`}</div>`;
      end.innerHTML = `<h3>${view.count ? `${looksWord(view.count)} so far.` : "Nobody has looked yet."}</h3><p>How they fell stays closed until you end it, so that you cannot stop just when you like the answer. The place of yours was sealed before the first look.${view.wanted ? " If you end it now, the eyes that have not looked go back to your ticket." : ""}</p><div class="acts"><button type="button" id="open" ${view.count ? "" : "disabled"}>End it and open the envelope</button></div>`;
      on("#call", "click", async () => { await ask("jury", { id: r.id, key: r.key, ticket: ticket() }); r.called = true; save(); redo(); });
      on("#open", "click", async () => {
        const got = await ask("open", { id: r.id, key: r.key, at: r.at, salt: r.salt });
        r.result = { looks: got.looks, computer: got.computer }; save(); redo(); box.scrollIntoView({ behavior: "smooth" });
      });
    }
    timer = setTimeout(() => watch().catch((e) => say(e.message)), 2500);
  };
  watch().catch((e) => { say(e.message); const jury = main.querySelector("#jury"); if (jury) jury.innerHTML = `<p>${esc(e.message)}</p>`; });
}

// ---- looking at the line-ups of others

async function see(stay, id) {
  const got = await ask("view", { id });
  if (!stay()) return;
  if (got.open) {
    const v = verdict(got.looks, got.at), honest = (await envelope(got.at, got.salt)) === got.seal;
    return show(`<h1>The envelope is open</h1><p class="lead">The real one was number ${got.at + 1}. ${v.total ? `${v.mine} of ${looksWord(v.total)} went to it, and ${v.place === 1 ? "no other picture got as many" : `${v.place - 1} other ${v.place === 2 ? "picture" : "pictures"} got at least as many`}.` : ""}</p>
      <p>${honest ? "The sealed note from before the first look says the same number, so nobody moved it afterwards." : "The sealed note from before does not fit this number. Do not trust this result."}</p>${sheetOf(got.sheet, { real: got.at, notes: got.looks.map((n) => (n ? looksWord(n) : "–")) })}<div class="acts"><a class="button" href="#/">What is this?</a></div>`);
  }
  if (id in S.looked) return thanks(S.looked[id]);
  show(`<h1>Which one stands out?</h1><p class="lead">Somebody asks for your eyes. One of these twenty is real, nineteen were made by luck. ${TASK[got.sheet.kind]} Choose the one that looks least like the others.</p><p class="soft">What it is about is not said, on purpose. If none stands out, choose the one you would bet on.</p>${sheetOf(got.sheet, { pick: true })}`);
  on("[data-pick]", "click", async (e) => {
    const pick = +e.currentTarget.dataset.pick;
    await ask("look", { id, voter: S.voter, pick });
    S.looked[id] = pick; save(); thanks(pick); main.focus();
  });
}

function thanks(pick) {
  show(`<h1>Thank you. You chose number ${pick + 1}.</h1><p class="lead">Which one is real stays sealed until the person ends the looking. Then the same link shows it.</p><p>Do you suspect something yourself? Or do you want to see how good your eyes are?</p><div class="acts"><a class="button" href="#/hall">Try the famous suspicions</a><a class="button plain" href="#/">What is this?</a></div>`);
}

async function bench(stay) {
  const got = await ask("bench", { ticket: ticket() });
  if (!stay()) return;
  show(`<h1>Be a juror</h1><p class="lead">Lend a stranger your eye and get one back. One of these twenty is real. ${TASK[got.sheet.kind]} Which one looks least like the others?</p>
    <p>You have <b>${got.eyes} ${got.eyes === 1 ? "eye" : "eyes"}</b>. <a href="#/ticket">Your ticket</a> keeps them. About every third line-up is a test with a known answer. While at least half of your tests are right, each look at a stranger’s line-up earns an eye.</p>${sheetOf(got.sheet, { pick: true })}`);
  on("[data-pick]", "click", async (e) => {
    const chosen = +e.currentTarget.dataset.pick, said = await ask("judge", { ticket: ticket(), pick: chosen });
    if (!stay()) return;
    const eye = said.earned ? "You earned one eye." : said.what === "check" ? "Tests earn nothing." : said.what === "late" ? "" : "No eye this time: fewer than half of your tests were right.";
    const text = { check: [said.right ? "Right. This was a test." : `This was a test. The real one is number ${said.at + 1}.`, "It was made by us with a strong pattern in it."],
      example: ["Thank you.", `This one is a made-up example of this practice copy, and the real one is number ${said.at + 1}. With a person’s own line-up you would not learn that now.`],
      sealed: ["Thank you.", "This is a real person’s line-up. Which one is theirs stays sealed until they end it."],
      late: ["Somebody was faster.", "This jury was completed while you looked. Nothing is lost; take the next one."] }[said.what];
    show(`<div class="verdict"><h2>${text[0]}</h2><p>${text[1]}</p><p>${eye} You have <b>${said.now.eyes}</b>. Tests right: ${said.now.hits} of ${said.now.checks}.</p><div class="acts"><button type="button" id="next">Next line-up</button>${said.now.eyes >= 12 ? `<a class="button plain" href="#/mine">Use a jury</a>` : ""}</div></div>${sheetOf(got.sheet, { chosen, real: said.at })}`);
    on("#next", "click", () => bench(stay));
    scrollTo(0, 0); main.querySelector("#next").focus();
  });
}

async function ticketPage(stay) {
  const p = await ask("purse", { ticket: ticket() });
  if (!stay()) return;
  const late = p.back.map((b) => `<li>${b.amount} XMR ${b.state === "sent" ? "went back to" : "will go back to"} <span class="address">${esc(b.address)}</span>${b.note ? " " + esc(b.note) : ""}${b.state === "sent" ? ` <span class="soft small">Transaction ${esc(b.tx)}</span>` : ""}</li>`).join("");
  show(`<h1>${p.eyes} ${p.eyes === 1 ? "eye" : "eyes"} on your ticket</h1><p class="lead">An eye is one look by a stranger at your line-up. Twelve make a jury. You get them by looking at the line-ups of others, or you buy them.</p>
    <div class="two"><section class="box"><h3>Buy</h3><p>A jury of twelve costs <b>${p.price} XMR</b>${p.practice ? ", an example price in worthless practice coins" : ""}. XMR is Monero, money on the internet that does not tell who paid whom. So nobody learns from your bank or from us that you wanted something looked into.</p>
      ${p.open ? (p.address ? `<img class="square" src="${p.square}" alt="Square code of the address below"><p class="address" id="addr">${p.address}</p><p>Send any amount to this address. A little is kept until it is enough, more buys more juries, and it may come late: it all lands on this ticket, about two minutes after you send it.</p>
        ${p.coming ? `<p class="warn">${p.coming} XMR are on their way.</p>` : ""}` : `<div class="acts"><button type="button" id="address">Show me where to pay</button></div>`)
        + (p.practice ? `<div class="acts"><button type="button" id="pay">Pay for one jury with practice coins</button></div>` : "") : `<p class="warn">${esc(p.trouble)}</p>`}
      <p>Bought and not used: <b>${p.coins} XMR</b>. ${p.earned ? `Earned: ${p.earned} ${p.earned === 1 ? "eye" : "eyes"}, used first.` : ""}</p>
      ${late ? `<ul>${late}</ul>` : ""}
      ${p.open && p.coins !== "0" ? `<details><summary>Send back what I did not use</summary><label for="to">Your Monero address</label><input id="to" autocomplete="off"><div class="acts">${p.purse ? `<button type="button" class="plain" id="purse">Fill in the practice purse</button>` : ""}<button type="button" class="plain" id="leave">Send it back</button></div><p class="soft small">The fee of the Monero network is taken from it. Earned eyes stay.</p></details>` : ""}</section>
    <section><h3>Your ticket</h3><p class="code">${esc(S.ticket.match(/.{1,6}/g).join(" "))}</p><p>No account, no name. Whoever has these 24 letters has the eyes on it, so write them down if you bought some. On another computer you can enter them here.</p>
      <form><label for="other">Use another ticket</label><input id="other" autocomplete="off" maxlength="40"><div class="acts"><button class="plain">Change ticket</button></div></form></section></div>`);
  const again = (what, extra) => async () => { await ask(what, { ticket: ticket(), ...extra?.() }); await ticketPage(stay); };
  on("#address", "click", again("address"));
  on("#pay", "click", again("practice-pay"));
  on("#purse", "click", () => { main.querySelector("#to").value = p.purse; });
  on("#leave", "click", again("leave", () => ({ address: main.querySelector("#to").value })));
  main.querySelector("form").addEventListener("submit", (e) => {
    e.preventDefault();
    const code = main.querySelector("#other").value.toUpperCase().replace(/[^A-Z2-9]/g, "");
    if (code.length !== 24) return say("A ticket has 24 letters and digits. Check whether one is missing.");
    S.ticket = code; save(); ticketPage(stay);
  });
  clearTimeout(timer);
  const state = JSON.stringify(p);
  const watch = async () => {
    if (!stay()) return;
    const now = await ask("purse", { ticket: ticket() }).catch(() => p);
    if (stay() && JSON.stringify(now) !== state && !["INPUT"].includes(document.activeElement?.tagName)) return ticketPage(stay);
    timer = setTimeout(watch, 2500);
  };
  timer = setTimeout(watch, 2500);
}

function how() {
  show(`<h1>How it works</h1>
    <p class="lead">In a police line-up the suspect stands among people who have certainly done nothing. If a witness who knows nothing else points at the suspect, that means something. Here your record is the suspect.</p>
    <h2>Why twenty</h2><p>Nineteen pictures are made from your own record by luck: the same number of bad days, thrown onto the calendar blindly. If your suspicion is wrong, yours is just one more of those, and it comes out on top in one line-up out of twenty. That is true however the jurors look, sharp or lazy, one or a hundred. More jurors help to notice a true pattern; they never make a false one likelier.</p>
    <p>It also means: of twenty suspicions with nothing in them, about one will stand out. Keep that in mind if you test many.</p>
    <h2>What “luck” means for each question</h2>
    <ul><li><b>Weekdays, bunches, more and more, streaks, up or down:</b> your days or numbers in shuffled order.</li><li><b>One follows another:</b> the second thing is slid along the calendar. Each keeps its own rhythm, only their meeting changes. If both have a weekly rhythm of their own, they can meet without having to do with each other.</li><li><b>One is better:</b> your numbers dealt anew to the two sides.</li><li><b>Always the same one:</b> as many turns as you wrote down, given out by an honest die with one side for each name.</li></ul>
    <h2>What it cannot do</h2><ul><li>It does not say why. Ice cream and sunburn come together, too.</li><li>“Did not stand out” is not “is not there”. With few days only strong things show.</li><li>If the notes gave you the idea, they will agree with you. Start counting today.</li><li>If you mark only the days you remember, you test your memory.</li></ul>
    <h2>Who knows what</h2><ul><li><b>Only you</b> have your words, names, dates and real numbers. They stay in this browser.</li><li><b>Whoever runs this site</b> gets twenty pictures and a sealed note. They can see what kind of question it is, how many days it covers and how many are marked, and they could guess with arithmetic which picture is real. They see when you come and your internet address while you are here; this program writes neither down. They can tell which ticket called a jury while it is sitting.</li><li><b>Jurors</b> see the pictures. If you send the link yourself, your friends know it is from you.</li><li>After 90 days a line-up is thrown away.</li></ul>
    <h2>Where the idea comes from</h2><p>Statisticians have tested pictures in line-ups since 2009, when Andreas Buja, Dianne Cook and others proposed it; their tool nullabor is for researchers who write programs. A look decides nothing that arithmetic could not. But everybody can check a line-up with their own eyes, and that is worth something when two people disagree.</p>`);
}

function lost(text = "There is no such page.") {
  show(`<h1>Not here</h1><p class="lead">${esc(text)}</p><div class="acts"><a class="button" href="#/">To the start</a></div>`);
}

const PAGES = { "": home, mine, how, bench, ticket: ticketPage, see, case: casePage, hall: (stay, id) => (id ? hallCase(stay, id) : hall(stay)), new: (stay, id) => (id ? setUp(stay, id) : choose()) };

async function go() {
  clearTimeout(timer);
  const mineNow = ++page, [name, id] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const stay = () => page === mineNow, section = { new: "mine", case: "mine", ticket: "bench" }[name] || name;
  document.querySelectorAll("nav a").forEach((a) => (a.hash === "#/" + section ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  show(`<p class="lead">One moment…</p>`);
  try { await (Object.hasOwn(PAGES, name) ? PAGES[name] : () => lost())(stay, id); } catch (error) { if (stay()) lost(error.message); }
  if (!stay()) return;
  const head = main.querySelector("h1")?.textContent;
  document.title = name && head ? `${head} · The Line-Up` : "The Line-Up: is it real, or is it luck?";
  scrollTo(0, 0);
  if (page > 1) main.focus({ preventScroll: true });
}
addEventListener("hashchange", go);
go();
