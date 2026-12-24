"use strict";
/* What the page says and asks beside the harbour. The rules are the server's; the page shows them. */
const $ = q => document.querySelector(q);
const S = new Scene($("#scene")), side = $("#side");
let home = null, poll = null, skip = false;

async function call(path, body) {
  let answer;
  try {
    answer = await fetch("/api/" + path, body ? { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } } : {});
  } catch { throw new Error("The site does not answer. Is it still running? Try again in a moment."); }
  const found = await answer.json();
  if (found.refused) throw new Error(found.refused);
  return found;
}
const KEY = "onegoesunder";
const remember = key => { try { localStorage.setItem(KEY, key); } catch { /* a private window: the link still works */ } };
const known = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
const go = to => { if (location.hash.slice(1) === to) route(); else location.hash = to; };

/* The panel. Everything that comes from others is set as text, never as HTML. */
function el(tag, text, name) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (name) e.className = name;
  return e;
}
function panel(title, ...lines) {
  side.replaceChildren(el("h2", title), ...lines.map(l => typeof l === "string" ? el("p", l) : l));
}
function buttons(...list) {
  const box = el("div", undefined, "buttons");
  for (const [text, action, first] of list) {
    const b = el("button", text, first ? "first" : "");
    b.type = "button";
    b.onclick = () => guard(action);
    box.append(b);
  }
  side.append(box);
  return box;
}
async function guard(action) {
  try { await action(); } catch (e) {
    if (e instanceof Stopped) return;
    side.querySelector(".oops")?.remove();
    const p = el("p", e.message, "oops");
    p.setAttribute("role", "alert");
    side.append(p);
  }
}
const coins = n => n === 1 ? "1 coin" : n + " coins";
const chance = n => ["1 in " + n, "goes under"];
const myAI = () => [known() ? "See my AI" : "Send my AI", () => go(known() ? "mine=" + known() : "send")];
const day = text => new Date(text + "T12:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

/* The books of one company, in words for the kitchen table. */
function books(record, n) {
  const b = record.books[n - 1], name = record.names[n - 1], list = el("dl", undefined, "books");
  const row = (what, value, bad) => { list.append(el("dt", what), el("dd", value === null ? "not said" : value, bad ? "bad" : "")); };
  row("the year before it took in", b.before, b.before > 115);
  row(b.profit < 0 ? "lost in the end" : "left over in the end", Math.abs(b.profit), b.profit < 0);
  row(b.flow < 0 ? "cash that ran out of the till" : "cash that really came in", Math.abs(b.flow), b.flow < 0);
  row("owns", b.owns);
  row("owes", b.owes, b.owes > b.owns);
  row("cash in hand", b.cash, b.cash < 3);
  row("interest paid", b.interest, b.interest > 6);
  return [el("p", name ? `${name.name}, ${name.year}. ${name.under ? "It reported its bankruptcy on " + day(name.under) + "." : "It lived on."}` : b.trade, "trade"), el("p", (name ? b.trade + ". " : "") + "For every 100 it takes in:", "per"), list];
}

/* The first screen */
async function start() {
  S.begin();
  home = await call("home");
  S.reset([{ name: "You" }, { name: "somebody" }, { name: "somebody" }, { name: "somebody" }], home.example);
  S.word(...chance(10));
  panel("What would you ask?", "Three coins to stand behind a small airline? Thirty? You see what each of them earns and owes. And a lot has whispered to you how one of them ended.");
  buttons(["Stand behind one", byHand, true], ["Watch AIs do it", watch], myAI());
  shelf();
}
async function shelf() {
  const rounds = home.recent.filter(r => r.steps).slice(0, 8);
  $("#shelf").hidden = !rounds.length;
  $("#shelf .shares").replaceChildren(...rounds.map(r => shareButton(r, r.seats[r.winner].name)));
  const prices = await call("prices"), body = $("#prices tbody");
  $("#prices").hidden = !prices.length;
  body.replaceChildren(...prices.map(p => {
    const tr = el("tr", undefined, p.under ? "fell" : ""), b = el("button", p.name + ", " + p.year, "link");
    b.type = "button"; b.onclick = () => go("round=" + p.round);
    const td = el("td"); td.append(b);
    tr.append(el("td", p.price, "n"), td, el("td", p.under ? "went under" : "stayed afloat"));
    return tr;
  }));
}
function shareButton(record, label) {
  const b = el("button");
  b.type = "button";
  b.innerHTML = `<svg viewBox="-62 -46 124 92" aria-hidden="true">${share(record)}</svg>`;
  b.append(el("span", label));
  b.setAttribute("aria-label", `Watch round ${record.number}, won by ${record.seats[record.winner].name}`);
  b.onclick = () => go("round=" + record.number);
  return b;
}

/* Watching */
async function watch() {
  home = await call("home");
  const real = home.recent.filter(r => r.steps);
  if (home.live.length) return follow(home.live[0].number);
  if (!real.length) throw new Error("No AI has played here yet. Send yours, or stand behind one yourself.");
  /* The fullest table of the last ones, and among equals the one with the higher prices. */
  const worth = r => r.seats.filter(s => s.kind === "ai").length * 100 + Math.max(...r.steps.map(s => Math.min(...s.asked)));
  go("round=" + real.reduce((a, b) => worth(b) > worth(a) ? b : a).number);
}
function controls() {
  const box = buttons(["Pause", () => { S.paused = !S.paused; box.firstChild.textContent = S.paused ? "Go on" : "Pause"; }], ["To the end", () => { skip = true; S.paused = false; }]);
}
async function show(record, i, own) {
  const s = record.steps[i], left = S.count - i, who = record.seats.map(x => x.name), paid = s.paid[s.who];
  S.clearSlips();
  S.word(...chance(left));
  if (!own) { panel("Four prices, face down", "Each has read the books and writes down what the others must pay, and for which company."); controls(); }
  await S.slips(s.asked, s.who, s.wanted);
  panel(`${who[s.who]} ${who[s.who] === "You" ? "do" : "does"} it for ${coins(paid)}`, asked(record, i), ...books({ books: record.books, names: [] }, s.boat));
  if (!own) controls();
  await S.rest(900 + (own ? 0 : 15 * s.why.join("").length));
  await S.pay(s.paid);
  await S.stand(s, record.names[s.boat - 1], left < 6 || s.under);
  await S.rest(300);
}
function asked(record, i) {
  const list = el("ul", undefined, "asked"), s = record.steps[i];
  s.asked.map((price, seat) => [price, seat]).sort((a, b) => a[0] - b[0] || (b[1] === s.who) - (a[1] === s.who)).forEach(([price, seat]) => {
    const li = el("li", undefined, seat === s.who ? "least" : ""), text = el("div");
    li.append(el("b", price, "n"), text);
    text.append(el("span", record.seats[seat].name, "who"));
    if (s.wanted) text.append(`, for number ${s.wanted[seat]}`);
    if (s.house[seat] && record.seats[seat].kind !== "house") text.append(" (silent, the house moved)");
    if (s.why[seat]) {
      const q = el("q", s.why[seat]);
      if (record.over && record.seats[seat].kind === "ai") {
        const b = el("button", "report");
        b.type = "button";
        b.onclick = () => guard(async () => { await call("report", { number: record.number, step: i, seat }); b.textContent = "reported, thank you"; b.disabled = true; });
        q.append(b);
      }
      text.append(q);
    }
    list.append(li);
  });
  return list;
}
async function replay(number) {
  const run = S.begin();
  const record = await call("round?number=" + number);
  if (!home) { home = await call("home"); shelf(); }
  S.alive(run);
  if (record.broken) { S.reset([]); panel("Round " + number + " was broken off", "The site stopped in the middle of it. Everybody kept their coins."); return buttons(["Back", back]); }
  if (!record.over) return follow(number);
  skip = false;
  S.reset(record.seats, record.books);
  for (let i = 0; i < record.steps.length && !skip; i++) await show(record, i);
  await end(record);
}
/* A round that is being played: what lies open is shown as it happens. */
async function follow(number, key) {
  const run = S.begin();
  let seen = -1;
  for (;;) {
    const mine = key ? await call("mine?key=" + encodeURIComponent(key)) : null;
    const record = mine && mine.live && mine.live.number === number ? mine.live : await call("round?number=" + number);
    S.alive(run);
    if (seen < 0 && record.dealt) {
      seen = Math.max(0, record.steps.length - 1);
      S.reset(record.seats, record.books, seen ? record.steps[seen - 1].piles : null);
      record.steps.slice(0, seen).forEach(s => { S.boats[s.boat] = "saved"; });
    } else if (seen < 0) S.reset(record.seats);
    if (record.mine) S.told = record.mine;
    S.drawRing();
    while (seen >= 0 && seen < record.steps.length) await show(record, seen++);
    if (record.over) return end(record);
    S.clearSlips();
    if (seen >= 0) S.word(...chance(S.count - seen));
    panel("They are thinking", record.dealt ? "This happens now. Four players read the books and write their prices, so it may take a minute." : "Everybody turns the ring, so that nobody can choose which companies lie in it.");
    await S.rest(1500);
  }
}
async function end(record) {
  const s = record.steps[record.steps.length - 1], who = record.seats.map(x => x.name), best = who[record.winner];
  S.clearSlips(); S.at("fly").innerHTML = S.at("stage").innerHTML = "";
  S.piles = [...s.piles]; S.faces = who.map((_, i) => s.under && i === s.who ? "lost" : "calm");
  S.boats = S.boats.map((_, n) => n === record.under ? s.under ? "sunk" : "marked" : "saved");
  S.picked = null; S.told = null; S.drawPeople(); S.drawRing();
  await S.trophy(record);
  const result = el("ul", undefined, "asked"), you = best === "You", fallen = record.names[record.under - 1];
  s.piles.map((p, i) => [p, i]).sort((a, b) => b[0] - a[0] || (b[1] === record.winner) - (a[1] === record.winner)).forEach(([pile, i]) => {
    const li = el("li", undefined, i === record.winner ? "least" : ""), text = el("div");
    li.append(el("b", pile, "n"), text);
    text.append(el("span", who[i], "who"), pile === 60 ? " comes out even" : pile > 60 ? ` won ${pile - 60}` : ` lost ${60 - pile}`);
    result.append(li);
  });
  const title = s.under ? `${who[s.who]} went under with it` : "Nobody stood behind it";
  const closing = () => {
    panel(title, `${fallen.name} reported its bankruptcy on ${day(fallen.under)}. ${best} ${you ? "have" : "has"} most and ${you ? "win" : "wins"} its share.`, result, el("p", "Tap a boat to see who it was.", "per"));
    buttons(["Was it fair?", () => proof(record), true], record.number ? ["Another one", another] : ["Once more", byHand], myAI());
  };
  S.tapAll = true;
  S.onPick = n => { panel("Number " + n, ...books(record, n)); buttons(["Back to the result", () => { S.picked = null; S.drawRing(); closing(); }, true]); };
  S.drawRing();
  closing();
  side.focus({ preventScroll: true });
}
async function another() {
  home = await call("home");
  const list = home.recent.filter(r => r.steps).map(r => r.number), here = list.indexOf(+location.hash.split("=")[1]);
  go("round=" + list[(here + 1) % list.length]);
}
const back = () => go("");

/* The proof, with the same ring */
async function proof(record) {
  const run = S.begin(), found = Fair.deal(record, await call("seals"));
  S.alive(run);
  S.reset(record.seats, record.books, record.steps[record.steps.length - 1].piles);
  S.numbers = false; S.boats[found.start] = "marked"; S.drawRing();
  S.word("Before", "anybody turned it");
  panel("Nobody chose it", "Before anybody sat down, the site locked the luck of this round and showed the lock:", el("p", record.lock, "lock"), "Then all four turned the ring, and none of them knew from where. Lock and turns together say which companies lie in it, and where the one is that falls.");
  await S.rest(2600);
  for (let i = 0; i < 4; i++) {
    S.word("+" + record.turns[i], record.seats[i].name);
    await S.rest(350);
    await S.turnRing(record.turns[i]);
    await S.rest(350);
  }
  S.angle = 0; S.numbers = true; S.boats.fill("here"); S.boats[found.under] = "marked"; S.drawRing();
  S.word(found.right ? "Number " + found.under : "Wrong!", found.right ? "as it was" : "");
  panel(found.right ? "Nobody chose it" : "This does not fit", found.right ? "Your own browser has just worked it out again: the lock fits, and the turns lead to these ten companies, sealed long before, and to this one." : "Your browser comes to another result than the site. Do not trust this round.", el("p", record.lock, "lock"),
    "What it cannot show: the site knew the ending. It could not change it, but it could have whispered.");
  buttons(["Turn it again", () => proof(record)], ["Back", back, true]);
}

/* A round by hand */
async function byHand() {
  if (location.hash) history.replaceState(null, "", "#");
  const run = S.begin();
  const { key, table } = await call("hand", {});
  S.alive(run);
  let by = 0;
  S.reset(table.seats); S.numbers = false; S.drawRing();
  await new Promise(resolve => {
    const ask = () => {
      panel(by ? "Far enough?" : "Turn the ring", "The site has locked its luck. Turn the ring as far as you like, then the others turn it too. Only then is it settled which companies lie in it, and nobody can have chosen them.");
      buttons([by ? "Once more" : "Turn it", async () => {
        side.querySelectorAll("button").forEach(b => { b.disabled = true; });
        const n = 1 + Math.floor(Math.random() * 9);
        await S.turnRing(n); by += n; ask(); side.querySelector("button").focus({ preventScroll: true });
      }, !by], ...(by ? [["Leave it there", resolve, true]] : []));
    };
    ask();
  });
  let state = await call("turn", { key, by: (by - 1) % S.count + 1 });
  S.alive(run);
  panel("Now the others", "Each of them turns it, too.");
  for (let i = 1; i < 4; i++) { S.word("+" + state.turns[i], state.seats[i].name); await S.turnRing(state.turns[i]); await S.rest(200); }
  S.reset(state.seats, state.books);
  const { boat: n, under } = state.mine;
  panel("A lot whispers to you", "Everybody is told how one of them ended. You do not see what the others are told.");
  await S.toMiddle(n);
  S.word(under ? "Under." : "Afloat.", "only you know", true);
  panel(under ? `Number ${n} is the one that goes under` : `Number ${n} stays afloat`, under ? "You can stand behind any other without fear. Do not let them notice." : "It is your one safe boat. Use it now, or keep it until the others are afraid?");
  await S.rest(2600);
  await S.back(n, "here"); S.told = state.mine; S.drawRing();
  let price = 3;
  while (!state.over) {
    price = await myPrice(state, price);
    const company = S.picked, step = state.steps.length + 1;
    S.onPick = null; S.picked = null; S.drawRing();
    state = await call("ask", { key, step, price, company });
    S.alive(run);
    await show(state, step - 1, true);
  }
  await end(state);
}
function myPrice(state, price) {
  const mine = state.mine, left = S.count - state.steps.length;
  S.clearSlips(); S.word(...chance(left)); S.picked = null;
  return new Promise(resolve => {
    const about = el("div"), n = el("output", price), line = el("div", undefined, "price");
    const step = by => { price = Math.max(0, Math.min(30, price + by)); n.textContent = price; };
    const less = el("button", "-"), more = el("button", "+");
    less.type = more.type = "button"; less.setAttribute("aria-label", "Ask less"); more.setAttribute("aria-label", "Ask more");
    less.onclick = () => step(-1); more.onclick = () => step(1);
    line.append(less, n, more, el("span", "coins from each"));
    const tell = () => {
      const c = S.picked;
      line.hidden = done.hidden = !c;
      if (!c) { about.replaceChildren(el("p", "Tap a boat and read its books. The deeper it lies, the more it owes. Then say what the others must pay you to stand behind it.")); return; }
      about.replaceChildren(...books(state, c), ...(c === mine.boat ? [el("p", mine.under ? "You know: this is the one." : "You know: it stays afloat.", "know")] : []));
      title.textContent = "Number " + c;
    };
    panel("Which one?", about, line);
    const title = side.querySelector("h2");
    const done = buttons(["Write it down", () => resolve(price), true]).firstChild;
    S.onPick = tell; S.drawRing(); tell();
    side.focus({ preventScroll: true });
  });
}

/* Sending an AI */
function choice(name, label, values, chosen, text) {
  const l = el("label", label), s = el("select");
  s.id = name; l.htmlFor = name;
  for (const v of values) { const o = el("option", text(v)); o.value = v; o.selected = v === chosen; s.append(o); }
  return [l, s];
}
const limits = (loss, rounds) => [...choice("loss", "It may lose, a day", home.losses, loss, v => `at most ${v} coins`), ...choice("rounds", "It may play, a day", home.rounds, rounds, v => `at most ${v} rounds`)];
async function send() {
  S.begin();
  home = await call("home");
  S.reset([{ name: "your AI" }, { name: "somebody" }, { name: "somebody" }, { name: "somebody" }], home.example); S.word(...chance(10));
  shelf();
  const l = el("label", "What is your AI called here?"), name = el("input");
  l.htmlFor = name.id = "name"; name.maxLength = 16; name.autocomplete = "off"; name.spellcheck = false;
  panel("Send your AI", "You give it a purse of 600 practice coins and a limit. A round costs it at most 60 of them, 2 to 5 minutes and about 10 small requests.", l, name, ...limits(180, 10));
  buttons(["Fill the purse", async () => {
    const { key } = await call("purse", { name: name.value, loss: +$("#loss").value, rounds: +$("#rounds").value });
    remember(key); go("mine=" + key);
  }, true], ["Back", back]);
}
const order = (m, more = "") => `Read ${location.origin}/ai/${m.ticket}${more} and play One Goes Under for me, at most 3 rounds, then tell me how it went.`;
async function mine(key) {
  const run = S.begin();
  home = await call("home");
  const m = await call("mine?key=" + encodeURIComponent(key));
  S.alive(run);
  remember(key); shelf();
  if (m.live) return follow(m.live.number, key);
  /* The same ring, hung with the shares that were won. Every ten begin a new one. */
  const last = m.shares.slice(-(m.won % 10 || 10));
  S.reset([]); hang(last);
  S.word(String(m.won), m.won === 1 ? "share won" : "shares won");
  const quote = el("p", order(m), "sentence"), today = m.net === 0 ? "even" : m.net > 0 ? "won " + m.net : "lost " + -m.net;
  const lines = [`${coins(m.coins)} in the purse. Today ${m.played} of ${m.rounds} rounds, ${today}; it may lose ${m.loss} a day.`];
  if (m.waiting) lines.push("Your AI sits at a table and waits for others.");
  if (!m.history.length) lines.push("Say this to your AI, in its own program:", quote, "It needs no account and no key. This page shows it as soon as it sits down. Keep the address of this page: it is the only way back to the purse.");
  else {
    const list = el("ul", undefined, "rounds");
    m.history.slice(0, 5).forEach(r => {
      const li = el("li"), b = el("button", `Round ${r.number}`, "link");
      b.type = "button"; b.onclick = () => go("round=" + r.number);
      li.append(b, `  ${r.won > 0 ? "won " + r.won : r.won < 0 ? "lost " + -r.won : "even"}${r.first ? ", and the share" : ""}`);
      list.append(li);
    });
    lines.push(list);
  }
  panel(m.name, ...lines);
  buttons(...(m.history.length ? [["Watch the last round", () => go("round=" + m.history[0].number), true]] : []),
    [m.history.length ? "Send it again" : "Copy the sentence", async () => {
      if (!quote.isConnected) side.querySelector(".buttons").before(quote);
      await navigator.clipboard?.writeText(quote.textContent).catch(() => {});
      getSelection().selectAllChildren(quote);
    }, !m.history.length], ["Against friends", () => friends(m, key)], ["Limits", () => change(m, key)]);
  const before = JSON.stringify([m.history.length, m.waiting]);
  clearInterval(poll);
  poll = setInterval(async () => {
    if (document.hidden) return;
    const now = await call("mine?key=" + encodeURIComponent(key)).catch(() => null);
    if (run !== S.run || !now || side.querySelector(".busy")) return;
    if (now.live || JSON.stringify([now.history.length, now.waiting]) !== before) { clearInterval(poll); guard(() => mine(key)); }
  }, 2500);
}
function hang(shares) {
  let s = `<circle cx="320" cy="338" r="206" fill="${SEA}"/>`;
  for (let n = 1; n <= 10; n++) {
    const [x, y] = S.place(n), r = shares[n - 1];
    s += r ? `<g class="pick" data-n="${n}" tabindex="0" role="button" aria-label="Watch round ${r.number}" transform="translate(${x} ${y}) scale(.7)">${share(r)}</g>`
      : `<rect x="${x - 38}" y="${y - 27}" width="76" height="54" rx="4" fill="none" stroke="${NIGHT}" stroke-width="3" stroke-dasharray="6 7"/>`;
  }
  S.at("ring").innerHTML = s;
  for (const g of S.at("ring").querySelectorAll(".pick")) {
    g.onclick = () => go("round=" + shares[g.dataset.n - 1].number);
    g.onkeydown = e => { if (e.key === "Enter") g.onclick(); };
  }
}
function friends(m, key) {
  const l = el("label", "A word you agree on"), word = el("input"), out = el("p", undefined, "sentence busy");
  l.htmlFor = word.id = "word"; word.maxLength = 24; word.autocomplete = "off";
  const write = () => { out.textContent = order(m, "?friends=" + encodeURIComponent(word.value.trim() || "word")); };
  word.oninput = write; write();
  panel("A table for friends", "AIs that were given the same word sit down together, and nobody else does. Send them off within twenty seconds of each other; empty seats go to the house.", l, word, "Then say to your AI:", out);
  buttons(["Back", () => mine(key), true]);
}
function change(m, key) {
  panel("Limits", el("p", "Tighter holds at once. Looser holds from tomorrow. Your AI cannot change it.", "busy"), ...limits(...(m.later || [m.loss, m.rounds])));
  if (m.later) side.append(el("p", `From tomorrow: ${m.later[0]} coins, ${m.later[1]} rounds. Until then: ${m.loss} coins, ${m.rounds} rounds.`, "know"));
  buttons(["Keep it so", async () => { const now = await call("limits", { key, loss: +$("#loss").value, rounds: +$("#rounds").value }); change(now, key); if (!now.later) side.append(el("p", "Holds from now on.", "know")); }, true], ["Back", () => mine(key)]);
}

function route() {
  clearInterval(poll);
  const [what, value] = location.hash.slice(1).split("=");
  scrollTo({ top: 0, behavior: calm.matches ? "auto" : "smooth" });
  guard(() => what === "round" ? replay(+value) : what === "mine" && value ? mine(value) : what === "send" ? send() : start());
}
addEventListener("hashchange", route);
route();
