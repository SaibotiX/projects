import { CATS, LATE, toObject, town, pick, queue, heldBonds, dollar, cover, fold, search, title } from "./model.js";
import { names, say, summary, list } from "./words.js";
import { street, person } from "./town.js";

const main = document.getElementById("main"), cache = new Map();
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const $ = (q, el = main) => el.querySelector(q), $$ = (q, el = main) => [...el.querySelectorAll(q)];

async function load(file) {
  if (!cache.has(file)) cache.set(file, (async () => {
    const r = await fetch("data/" + file);
    if (!r.ok) throw new Error("The file " + file + " is missing.");
    return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).json();
  })().catch(e => { cache.delete(file); throw e; }));
  return cache.get(file);
}

const MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"];
function day(d) { const s = String(d).replace(/-/g, ""); return +s.slice(6) + " " + MONTHS[+s.slice(4, 6) - 1] + " " + s.slice(0, 4); }
const whole = n => Math.round(n).toLocaleString("en-US");
function money(units, eu) { // American reports count in thousands, European ones in millions
  const v = units * (eu ? 1e6 : 1e3), a = Math.abs(v), sign = (v < 0 ? "−" : "") + (eu ? "€" : "$");
  for (const [k, n] of [[1e12, "trillion"], [1e9, "billion"], [1e6, "million"]]) if (a >= k) return sign + (a / k).toLocaleString("en-US", { maximumFractionDigits: a / k < 10 ? 2 : a / k < 100 ? 1 : 0 }) + " " + n;
  return sign + whole(a);
}
function period(d) { const y = Math.floor(d / 10000), m = Math.floor(d / 100) % 100; return m === 12 ? "in " + y : "in the first " + ({ 3: "three", 6: "six", 9: "nine" })[m] + " months of " + y; }

// ---------- banks
let entries = null;
async function index() {
  if (entries) return entries;
  const [us, eu] = await Promise.all([load("index.json.gz"), load("eu.json.gz")]);
  entries = us.map(b => ({ id: "us/" + b[0], cert: b[0], name: title(b[1]), place: b[2] + ", " + b[3], status: b[4], size: b[5], date: b[6],
    labels: [b[1], ...b[7], ...b[8], ...b[9]], former: b[9], keys: [b[1], ...b[7], ...b[8], ...b[9]].map(fold) }));
  for (const b of eu.banks) entries.push({ id: "eu/" + b.id, eu: true, name: b.name, place: b.country, status: 0, size: b.asset * 1000, date: 20250630, labels: [b.name], former: [], keys: [fold(b.name)] });
  return entries;
}
const byId = async id => (await index()).find(e => e.id === id);

async function bank(kind, id) {
  const all = await load("all.json.gz");
  if (kind === "all") return { kind, id: "all", name: "All American banks together", place: Object.values(all.banks).at(-1).toLocaleString("en-US") + " banks", rows: all.rows.map(r => toObject(all.columns, r)), status: 0 };
  if (kind === "eu") {
    const b = (await load("eu.json.gz")).banks.find(x => x.id === id);
    if (!b) return null;
    const row = { date: b.row[0] };
    CATS.forEach((c, i) => row[c] = b.row[1 + i]); LATE.forEach((c, i) => row["late_" + c] = b.row[21 + i]);
    return { kind, id, eu: true, name: b.name, place: b.country, rows: [row], status: 0, b };
  }
  const chunk = await load("us/" + (+id % 128) + ".json.gz"), b = chunk[id], e = await byId("us/" + id);
  if (!b || !e) return null;
  return { kind, id, name: e.name, place: e.place, status: e.status, rows: b.rows.map(r => toObject(all.columns, r)), b, labels: e.labels };
}
async function sameDay(date) {
  const all = await load("all.json.gz");
  const rows = all.rows.map(r => toObject(all.columns, r));
  return rows.find(r => r.date === date) || rows.findLast(r => r.date <= date) || rows[0];
}
function books(k, r) { // the same few amounts, from either source
  if (k.eu) { const b = k.b; return { asset: b.asset, deposits: b.deposits, cash: b.cash, overnight: b.overnight, securities: b.securities, held: 0, heldPrice: null, equity: b.equity, covered: null,
    year: { interest: b.earned, fees: b.net + b.paid - b.earned, toDepositors: b.paidDeposits, toLenders: b.paid - b.paidDeposits, staff: 0, running: b.staff, badLoans: b.badloans, profit: b.profit }, rate: b.deposits ? b.paidDeposits / b.deposits : null }; }
  return { asset: r.ASSET, deposits: r.DEP, cash: r.CHBAL, overnight: r.FREPO, securities: r.SC, ...heldBonds(r, k.kind === "all"), equity: r.EQTOT, covered: r.DEP && r.DEPINS ? r.DEPINS / r.DEP : null,
    year: { interest: r.INTINC, fees: r.NONII, toDepositors: r.EDEPDOM, toLenders: r.EINTEXP - r.EDEPDOM, staff: r.ESAL, running: r.NONIX - r.ESAL, badLoans: r.ELNATR, profit: r.NETINC }, rate: r.DEPDOM ? r.EDEPDOM / r.DEPDOM : null };
}

// ---------- search box
function finder(label, hint) { return '<div class="find"><label for="q">' + label + '</label><input id="q" type="search" autocomplete="off" spellcheck="false" placeholder="' + hint + '"><div class="found" aria-live="polite"></div></div>'; }
function wireFinder(choose, filter = () => true) {
  const q = $("#q"), found = $(".found"); let hits = [];
  const show = async () => {
    const text = q.value;
    if (fold(text).length < 2) { found.innerHTML = ""; return; }
    const list = await index();
    if (q.value !== text) return;
    hits = search(list.filter(filter), text);
    found.innerHTML = '<ul class="hits">' + (hits.map((e, i) => {
      const q = fold(text), exact = e.keys.indexOf(q), at = exact >= 0 ? exact : e.keys.findIndex(k => q.split(" ").every(w => k.includes(w))), by = at > 0 ? title(e.labels[at]) : "";
      const was = by && e.former.includes(e.labels[at]);
      return '<li><a href="#/' + e.id + '" data-n="' + i + '">' + (by ? "<b>" + esc(by) + "</b> " + (was ? "is now " : "is ") : "") + (by ? esc(e.name) : "<b>" + esc(e.name) + "</b>") + "<small>" + esc(e.place) + " · " + (e.status === 1 ? "closed; last report " : e.status === 2 ? "no longer a bank of its own; last report " : "report of ") + day(e.date) + "</small></a></li>";
    }).join("") || '<li class="none">No bank with this name. Is it an app? Its small print names the bank behind it: "banking services provided by …". Credit unions and European banks outside the 107 largest groups are not in here.</li>') + "</ul>";
    if (choose) $$("a[data-n]", found).forEach(a => a.onclick = ev => { ev.preventDefault(); choose(hits[+a.dataset.n], a.querySelector("b").textContent); found.innerHTML = ""; });
  };
  q.oninput = show;
  q.onkeydown = ev => {
    if (ev.key === "Escape") found.innerHTML = "";
    if (ev.key === "ArrowDown") { ev.preventDefault(); $("a", found)?.focus(); }
    if (ev.key === "Enter") $("a", found)?.click();
  };
  found.onkeydown = ev => {
    const li = document.activeElement.closest("li"), to = ev.key === "ArrowDown" ? li?.nextElementSibling : ev.key === "ArrowUp" ? li?.previousElementSibling : null;
    if (ev.key === "ArrowUp" && !to) { ev.preventDefault(); q.focus(); } else if (to) { ev.preventDefault(); $("a", to)?.focus(); }
    if (ev.key === "Escape") { found.innerHTML = ""; q.focus(); }
  };
}

// ---------- the street
function layout(k, r) {
  const t = town(r), places = []; let id = 0;
  const order = ["cash","own","house","bundles","flats","shops","business","farm","sites","cards","cars","people","overnight","otherloans","treasury","towns","bonds","trading","repossessed","rest"];
  for (const cat of order) if (t.n[cat]) {
    const ids = Array.from({ length: t.n[cat] }, () => id++), dark = new Set(ids.slice(ids.length - t.dark[cat]));
    places.push({ cat, ids, dark, name: names(k.eu)[cat][0], note: "" });
  }
  return { t, places };
}
function voice(k, r, places, i) {
  const p = places.find(p => i >= p.ids[0] && i <= p.ids.at(-1)), n = p.ids.length, at = i - p.ids[0], last = r === k.rows.at(-1);
  const spans = last && k.b?.spans, of = (list, all) => { const j = pick([...list.map(s => s[1]), Math.max(0, all - list.reduce((a, s) => a + s[1], 0))], at, n); return list[j]?.[0]; };
  const text = say(p.cat, p.dark.has(i), { eu: k.eu, year: Math.floor(r.date / 10000), spanHouse: spans ? pick(spans[0], at, n) : -1, spanBonds: spans ? pick(spans[1], at, n) : -1,
    state: k.eu ? of(k.b.states, k.b.statesAll) : "", trade: k.eu ? of(k.b.trades, 0) : "" });
  return { head: (k.eu ? "Euro" : "Dollar") + " no. " + (i + 1) + ", " + names(k.eu)[p.cat][1], text, amount: k.b || k.kind === "all" ? books(k, r).asset * r[p.cat] / 10000 : 0 };
}
function wireStreet(k, r) {
  const { places } = layout(k, r), el = $(".street"), box = $(".speech"); let now = -1;
  el.innerHTML = street(places);
  const ask = (i, scroll) => {
    now = (i + 100) % 100;
    $$(".win.on", el).forEach(w => w.classList.remove("on"));
    const w = $('.win[data-i="' + now + '"]', el), v = voice(k, r, places, now);
    w.classList.add("on");
    $("h3", box).textContent = v.head; $("p", box).textContent = "“" + v.text + "”";
    $("small", box).textContent = "Together with everything else of this kind: " + money(v.amount, k.eu) + ".";
    $(".next", box).textContent = "Ask the next one"; $(".prev", box).hidden = false;
    if (scroll) w.closest(".place").scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
  };
  el.onclick = ev => { const w = ev.target.closest(".win"), p = ev.target.closest(".place"); if (w) ask(+w.dataset.i); else if (p) ask(+$(".win", p).dataset.i); };
  el.onkeydown = ev => { const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key]; if (d) { ev.preventDefault(); ask(now + d, true); } };
  $(".next", box).onclick = () => ask(now + 1, true); $(".prev", box).onclick = () => ask(now - 1, true);
}
const SPEECH = eu => '<div class="speech" aria-live="polite"><div><h3>Touch a window</h3><p>Each of the hundred is one ' + (eu ? "euro" : "dollar") + " and tells you where it is. A dark window is one that nobody pays for at the moment.</p><small></small></div><div class=\"go\"><button class=\"quiet prev\" hidden>Back</button><button class=\"next\">Ask the first one</button></div></div>";
const STREET = '<div class="street" tabindex="0" role="group" aria-label="The town: a hundred windows. Arrow keys go from one to the next."></div>';

// ---------- screens
async function home() {
  const k = await bank("all"), r = k.rows.at(-1);
  main.innerHTML = "<h1>Your bank doesn't have your money.</h1><p>It is in Joe's house. And on a farm, in a hotel, with a government. Type the name on your card, put a hundred in, and ask every single one where it is now.</p>"
    + finder("Which bank is yours?", "Chase, Marcus, Commerzbank, the bank of your childhood…")
    + '<div class="chips"><a href="#/walks">Towns worth a walk</a><a href="#/us/29566">A bank closed four weeks before this was made</a><a href="#/all">34 years of all banks</a><a href="#/cover">Is mine covered?</a></div>'
    + "<h2>A hundred dollars, spread as all " + k.place + " of America had spread them on " + day(r.date) + "</h2>" + STREET + SPEECH(false);
  wireFinder(); wireStreet(k, r);
}

const TABS = [["", "Where it is"], ["queue", "The queue"], ["dollar", "What it earned"], ["six", "Six questions"]];
async function bankPage(kind, id, tab, date) {
  const k = await bank(kind, id);
  if (!k) return lost();
  let at = k.rows.findIndex(r => r.date === +date); if (at < 0) at = k.rows.length - 1;
  const base = "#/" + (kind === "all" ? "all" : kind + "/" + id), link = (t, d) => base + (t || d ? "/" + (t || "town") : "") + (d ? "/" + d : "");
  document.title = k.name + ", In Joe's House";
  let ending = "";
  if (k.status === 1) ending = '<p class="notice">This bank was closed on ' + day(k.b.end) + "." + (k.b.buyer && k.b.buyer !== "None" ? " Its accounts went to " + esc(k.b.buyer.replace(/\s*&\s*/g, " & ")) + "." : "") + (k.b.cost > 0 ? " The closing cost the insurance fund about " + money(k.b.cost) + "." : "") + " Its last report is of " + day(k.rows.at(-1).date) + ".</p>";
  if (k.status === 2) { const into = k.b.into && await byId("us/" + k.b.into); ending = '<p class="notice">This is no longer a bank of its own' + (k.b.end ? " since " + day(k.b.end) : "") + "." + (into ? ' It went into <a href="#/' + into.id + '">' + esc(into.name) + "</a>." : "") + "</p>"; }
  main.innerHTML = "<h1>" + esc(k.name) + "</h1><p>" + esc(k.place) + (k.b?.born ? " · open since " + k.b.born.slice(0, 4) : "") + "</p>" + ending
    + '<nav class="tabs" aria-label="Views"></nav>' + (k.rows.length > 1 ? '<div class="time"><button class="quiet play" aria-label="Play the years">Play</button><div><label for="t">Report of <output></output></label><input id="t" type="range" min="0" max="' + (k.rows.length - 1) + '" value="' + at + '"></div></div>' : "<p><small>Report of " + day(k.rows[0].date) + "</small></p>")
    + '<section class="view"></section>';
  const draw = async () => {
    const r = k.rows[at], d = at === k.rows.length - 1 ? "" : r.date;
    $(".tabs").innerHTML = TABS.map(([t, n]) => '<a href="' + link(t, d) + '"' + (t === (tab || "") ? ' aria-current="page"' : "") + ">" + n + "</a>").join("");
    if ($(".time")) { $(".time output").textContent = day(r.date); $("#t").setAttribute("aria-valuetext", day(r.date)); }
    await ({ queue: queueView, dollar: dollarView, six: sixView }[tab] || townView)(k, r, $(".view"));
    history.replaceState(null, "", link(tab || "", d));
  };
  if ($("#t")) {
    let timer = 0; const play = $(".play");
    const stop = () => { clearInterval(timer); timer = 0; play.textContent = "Play"; };
    $("#t").oninput = ev => { stop(); at = +ev.target.value; draw(); };
    play.onclick = () => {
      if (timer) return stop();
      if (at === k.rows.length - 1) at = -1;
      play.textContent = "Stop";
      timer = setInterval(() => { if (!play.isConnected) return clearInterval(timer); at++; $("#t").value = at; draw(); if (at >= k.rows.length - 1) stop(); }, 750);
    };
  }
  await draw();
}

function townView(k, r, el) {
  const { t } = layout(k, r), b = books(k, r), dark = Object.values(t.dark).reduce((a, x) => a + x, 0), n = names(k.eu);
  const late = LATE.reduce((a, c) => a + r["late_" + c], 0);
  el.innerHTML = "<h2>Of a hundred " + (k.eu ? "euros" : "dollars") + ", " + esc(summary(t.n, k.eu)) + ".</h2>" + STREET + SPEECH(k.eu)
    + "<p>" + (dark ? dark + (dark === 1 ? " window is dark: its borrower does" : " windows are dark: their borrowers do") + " not pay as agreed." : late ? "No window is dark. What is late comes to less than half of one in a hundred: " + (late / 100).toFixed(2) + "." : k.kind === "all" || k.eu || r.date ? "No window is dark: the report names no late loans." : "") + "</p>"
    + (t.small.length ? "<p><small>Too small for a window of their own: " + list(t.small.map(c => n[c][0])) + ".</small></p>" : "")
    + '<dl class="facts"><div><dt>All the money this town is made of</dt><dd>' + money(b.asset, k.eu) + "</dd></div>" + (r.NUMEMP ? "<div><dt>People who work here</dt><dd>" + whole(r.NUMEMP) + "</dd></div>" : "") + (r.OFFDOM ? "<div><dt>Branches</dt><dd>" + whole(r.OFFDOM) + "</dd></div>" : "") + "<div><dt>Belongs to the owners, not to depositors</dt><dd>" + (b.equity / b.asset * 100).toFixed(1) + " of 100</dd></div></dl>"
    + "<p><small>Money in a bank has no name on it. Yours is mixed with that of all other savers, of lenders and of the owners, and this is how the whole of it was spread on that day.</small></p>";
  wireStreet(k, r);
}

const STAGES = ["the till", "lent for a night, called back", "bonds sold, no surprise", "bonds sold, worth less than the books say", "the door is shut"];
function queueView(k, r, el) {
  const b = books(k, r), eu = k.eu;
  if (!(b.deposits > 0)) { el.innerHTML = "<h2>Nobody can queue here.</h2><p>The report of this day names no deposits.</p>"; return; }
  const q = queue(b), covered = b.covered === null ? 0 : Math.round(Math.min(1, b.covered) * 100), stages = STAGES.map((s, i) => [s, i]).filter(([, i]) => i === 4 ? q.ends[3] < 100 : q.ends[i] > (i ? q.ends[i - 1] : 0));
  const label = i => eu && i === 1 ? "lent to other banks, called back" : (i === 3 && b.heldPrice === null) || (eu && i === 2) ? "bonds sold, today's price not in the report" : STAGES[i];
  const svb = k.id === "24735" && r.date === 20221231;
  el.innerHTML = "<h2>Everybody wants it back on the same morning.</h2><p>A hundred people stand in the snow. Each has one hundredth of all deposits, " + money(b.deposits / 100, eu) + ", and wants it in cash. Choose your place.</p>"
    + '<label for="place">Your place: number <output class="no"></output></label><input id="place" type="range" min="1" max="100" value="' + Math.min(100, Math.max(1, q.ends[3] + (q.ends[3] < 100 ? 1 : 0))) + '">'
    + '<div class="answer" aria-live="polite"></div>'
    + '<div class="queue" aria-hidden="true">' + Array.from({ length: 100 }, (_, i) => '<button tabindex="-1" data-p="' + (i + 1) + '" class="s' + q.at(i + 1).stage + '" title="Number ' + (i + 1) + '">' + person(i, i >= 100 - covered) + "</button>").join("") + "</div>"
    + '<ul class="key">' + stages.map(([, i]) => '<li class="s' + i + '"><i></i>' + label(i) + "</li>").join("") + "</ul>"
    + (svb ? '<div class="notice"><h3>What really happened</h3><p>On 9 March 2023 over 40 billion dollars left this bank in one day, and it expected over 100 billion more the next morning: by the count of the Federal Reserve roughly 85 of a hundred. It was closed on 10 March. Two days later the government promised every depositor everything, covered or not.</p></div>' : "")
    + '<div class="shelter"><h3>Before you put on your coat</h3>' + (eu ? "<p>In the European Union up to €100,000 per person and bank are covered by law, and have to be paid out within seven working days. With less than that you need not queue. How much of this bank's deposits is covered, its report does not say.</p>"
      : "<p>" + (b.covered === null ? "" : "<b>" + covered + " of every hundred deposited dollars here are covered</b>, as the FDIC estimates from the report. They stand under an umbrella, and they need not queue at all. ") + (r.date < 20081003 ? "At the time the limit was $100,000 per person and bank for most accounts; today it is $250,000." : "Up to $250,000 per person, bank and kind of account are covered.") + " Since the insurance began in 1933, nobody has lost a cent of covered money.</p>")
    + '<p><a href="#/cover">Is mine covered?</a></p></div>'
    + "<p><small>Simplified: the bank pays with cash first, then with what it lent for a short time, then it sells bonds at the price of the report's day. Some bonds may already be pledged to somebody, then the door shuts earlier. In a real run a bank borrows from the central bank on its loans, then it shuts later or not at all. This is a picture of one day in a report, not a forecast, and hardly any bank could pay everybody at once.</small></p>";
  const set = p => {
    const a = q.at(p), e = q.ends;
    $("#place").value = p; $(".no").textContent = p;
    $$(".queue button").forEach((x, i) => { x.classList.toggle("me", i + 1 === p); x.classList.toggle("gone", i + 1 < p); });
    const before = a.stage === 0 ? "" : e[a.stage - 1] > 0 ? "after number " + e[a.stage - 1] : "from the start";
    const broke = q.broke && p >= q.broke ? "<p><b>At number " + q.broke + " the owners' own money, " + money(b.equity, eu) + ", is used up.</b> From there the bank has lost more than it had of its own. This is where an authority locks the door.</p>" : "";
    const loss = a.loss > 0 && !broke ? "<p>By now it has lost " + money(a.loss, eu) + " that way. Of the owners' own money, " + money(b.equity, eu) + ", " + money(a.ownersLeft, eu) + " is left.</p>" : "";
    $(".answer").innerHTML = '<p class="big">' + (a.stage < 4 ? "Number " + p + " is paid." : "Number " + p + ": the door is shut.") + "</p>" + [
      "<p>Out of cash. The till and the accounts at the central bank and at other banks are enough for the first " + e[0] + ".</p>",
      "<p>The cash was gone " + before + ". Now the bank takes back what it had lent " + (eu ? "to other banks" : "for a night or a few") + "; that reaches to number " + e[1] + ".</p>",
      "<p>There was nothing left in cash " + before + ". The bank sells bonds for you" + (eu ? "; what they bring today, this report does not say." : ". The books already count these at today's price, so it hurts nobody yet.") + "</p>",
      "<p>" + (r.date < 19940000 ? "The cash was gone " + before + ". The bank now sells its bonds. " : "The easy bonds were gone " + before + ". The bank now sells those it meant to keep to the end. ") + (b.heldPrice === null ? "What they would bring that day, this report does not say." : "Its books carry them at " + money(b.held, eu) + "; that day they would have brought " + money(b.heldPrice, eu) + ".") + "</p>",
      "<p>" + (e[3] ? "After number " + e[3] + " everything is gone that turns into money within days. " : "There is nothing here that turns into money within days. ") + "The money of the other " + (100 - e[3]) + " is not lost. It is " + esc(list(CATS.filter(c => !["cash","overnight","treasury","bundles","bonds","rest","trading","own"].includes(c)).sort((x, y) => r[y] - r[x]).filter(c => r[c] > 100).slice(0, 3).map(c => names(eu)[c][1])) || "tied up elsewhere") + ", and comes back in instalments, over years.</p>",
    ][a.stage] + loss + broke;
  };
  $("#place").oninput = ev => set(+ev.target.value);
  $(".queue").onclick = ev => { const x = ev.target.closest("button"); if (x) set(+x.dataset.p); };
  set(+$("#place").value);
}

function dollarView(k, r, el) {
  const b = books(k, r), eu = k.eu, d = dollar(b.year), coin = eu ? "euro" : "dollar", when = eu && k.b.yearend !== "31-Dec" ? "in the twelve months to June 2025" : period(r.date);
  if (!d) { el.innerHTML = "<h2>Nothing came in.</h2><p>The report of this day names no income.</p>"; return; }
  const N = { toDepositors: ["to depositors", "interest on savings and accounts"], toLenders: ["to others who lent to the bank", "other banks, bondholders" + (eu ? "" : ", depositors abroad")], staff: ["to the people who work there", "wages and benefits"], running: [eu ? "to staff, rent, computers" : "rent, computers, lawyers, adverts", eu ? "all costs of running the bank" : "everything else it takes to run it"],
    badLoans: ["for loans that go bad", "set aside or lost"], tax: ["taxes and what is left over", "all the rest"], profit: ["left for the owners", "the profit"] };
  const rows = Object.entries(d.parts).filter(([p]) => !(eu && p === "staff")).map(([p, v]) => {
    const c = Math.round(v);
    const text = p === "profit" && v < 0 ? ["missing: the owners' loss", "more went out than came in"] : p === "badLoans" && v < 0 ? ["back from loans thought bad", "set aside earlier, not needed"] : p === "tax" && v < 0 ? ["back from taxes and other places", "or gains from selling bonds"] : N[p];
    return '<li class="' + p + '"><div><b>' + (Math.abs(v) < 0.5 && v ? "under 1" : Math.abs(c)) + " ct</b> " + text[0] + "<br><small>" + text[1] + '</small></div><div class="row" aria-hidden="true">' + "<i></i>".repeat(Math.min(300, Math.abs(c))) + "</div></li>";
  }).join("");
  el.innerHTML = "<h2>Every " + coin + " that came in, and where it went</h2><p>Joe pays interest, card holders pay fees. " + when[0].toUpperCase() + when.slice(1) + " that made " + money(d.income, eu) + ". Out of each " + coin + ":</p><ul class=\"coins\">" + rows + "</ul>"
    + (b.rate !== null ? '<h2>And yours?</h2><p><label for="mine">If you had this much in the bank ' + when + ':</label></p><p style="max-width:220px"><input id="mine" type="number" min="0" step="100" value="1000" inputmode="numeric"></p><p class="big rate" aria-live="polite" style="font-size:1.4rem"></p><p><small>The average over all accounts, from empty current accounts to fixed savings. If you got much less, your money is among the cheapest the bank has.</small></p>' : "");
  const mine = $("#mine", el);
  if (mine) { const f = () => { const v = Math.max(0, +mine.value || 0), s = eu ? "€" : "$"; $(".rate", el).textContent = "The average depositor got " + s + (v * b.rate).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " for " + s + v.toLocaleString("en-US") + "."; }; mine.oninput = f; f(); }
}

async function sixView(k, r, el) {
  const eu = k.eu, all = eu ? null : await sameDay(r.date), mine = books(k, r), them = all && books({ kind: "all" }, all), t = town(r);
  const per = (a, b) => b > 0 ? (a / b * 100) : null, show = v => v === null ? "not said" : v.toFixed(1).replace(".0", "") + " of 100";
  const late = x => LATE.reduce((a, c) => a + x["late_" + c], 0) / 100;
  const hidden = b => b.heldPrice === null || !(b.equity > 0) ? null : Math.max(0, b.held - b.heldPrice) / b.equity * 100;
  const q = [
    ["Where is the money?", summary(t.n, eu).replace(/^(\d+) (is|are)/, "$1 of 100 $2").split(",")[0], "The biggest heap says what has to go right for this bank: that Joe keeps his job, that offices stay let, that a government pays. One big heap is a bet, many small ones are a mixture.", all && "All banks: " + summary(town(all).n, false), eu ? "“Loans by exposure class” in the Pillar 3 report" : "Schedules RC-B and RC-C"],
    ["How much could leave today?", show(per(mine.cash + mine.overnight, mine.deposits)), "Cash, and what was lent for a night, measured against all deposits. Much is calm but earns little; little means that the bank counts on nobody coming.", them && "All banks: " + show(per(them.cash + them.overnight, them.deposits)), eu ? "“Cash balances” and loans to banks in the balance sheet" : "Schedule RC, items 1 and 3"],
    ["Is there a loss that is only in the small print?", eu ? "not said" : hidden(mine) === null ? "not said" : show(hidden(mine)), "Bonds a bank means to keep may stand in the books at their old price. The difference to today's price, measured against the owners' own money. It hurts only if the bank has to sell.", them && "All banks: " + show(hidden(them)), eu ? "Fair value of “financial assets at amortised cost”, in the notes of the yearly report" : "Schedule RC-B, held to maturity: compare column A with column B"],
    ["How much of the money is covered?", eu ? "not said" : show(mine.covered === null ? null : Math.min(100, mine.covered * 100)), "Covered savers have no reason to run. Where most of the money is above the limit, a rumour is enough.", them && "All banks: " + show(them.covered * 100), eu ? "“Covered deposits” in the Pillar 3 report, if at all" : "Schedule RC-O, estimated uninsured deposits"],
    ["Who does not pay?", show(late(r)), "Loans that are 90 days late or that the bank no longer counts on, out of everything it has. These are the dark windows.", all && "All banks: " + show(late(all)), eu ? "“Non-performing loans”" : "Schedule RC-N"],
    ["Who loses first?", show(per(mine.equity, mine.asset)), "This much belongs to the owners. If loans go bad, their part melts first; only when it is gone are others touched.", them && "All banks: " + show(per(them.equity, them.asset)), eu ? "“Total equity” in the balance sheet" : "Schedule RC, total equity capital"],
  ];
  el.innerHTML = "<h2>Six questions that open the report of any bank</h2><p>Here they are answered for this bank on " + day(r.date) + ". None of them alone says whether a bank is good. Together they tell you what it lives on and what it is afraid of.</p><ol class=\"six\">"
    + q.map((x, i) => "<li><h3>" + (i + 1) + ". " + x[0] + '</h3><p class="big">' + esc(x[1]) + "</p><p>" + x[2] + "</p>" + (x[3] ? "<p>" + esc(x[3]) + ".</p>" : "") + "<small>Where to look: " + x[4] + "</small></li>").join("") + "</ol>"
    + '<p class="noprint"><button onclick="">Print this page</button></p><p><small>' + (eu ? "Source: European Banking Authority, EU-wide transparency exercise 2025. The figures of this exercise end with June 2025." : "Every American bank has to publish such a report each quarter, called the Call Report. Anybody can read it at cdr.ffiec.gov.") + "</small></p>";
  $("button", el).onclick = () => print();
}

async function walks() {
  const [w, list] = await Promise.all([load("walks.json.gz"), index()]), by = new Map(list.map(e => [e.cert, e]));
  const card = x => { const e = by.get(x.cert), last = e.date === x.date; return '<li><a href="#/us/' + x.cert + (last ? "" : "/town/" + x.date) + '"><h3>' + esc(x.title) + "</h3><p>" + esc(x.text.replace("{born}", x.born && x.born.slice(0, 4)).replace("{end}", x.end && day(x.end))) + "</p><small>" + esc(e.name) + "</small></a></li>"; };
  const shut = list.filter(e => e.status === 1), chunks = new Map();
  main.innerHTML = "<h1>Towns worth a walk</h1><p>Every bank builds a different town. These are the furthest from ordinary; each was found by reading all " + whole(list.filter(e => !e.eu).length) + " American banks of the last 34 years.</p>" + finder("Or look for one yourself", "a name, also of a bank that is gone")
    + '<ul class="cards">' + w.living.map(card).join("") + "</ul><h2>Towns where the light went out</h2><ul class=\"cards\">" + w.closed.map(card).join("") + "</ul>"
    + "<h2>All " + shut.length + " closings since 1993</h2><p>Banks are nearly always closed on a Friday evening, so that the counter opens under a new name on Monday. Choose a year.</p><div class=\"years\"></div><div class=\"closed\" aria-live=\"polite\"></div>"
    + "<h2>Large banks of Europe</h2><p>As they were on 30 June 2025.</p><ul class=\"cards\">" + list.filter(e => e.eu).sort((a, b) => b.size - a.size).slice(0, 12).map(e => '<li><a href="#/' + e.id + '"><h3>' + esc(e.name) + "</h3><small>" + esc(e.place) + "</small></a></li>").join("") + "</ul>";
  wireFinder();
  const ends = await load("closings.json.gz"), years = {};
  for (const c of ends) (years[c.end.slice(0, 4)] ||= []).push(c);
  const span = []; for (let y = 1993; y <= +ends.at(-1).end.slice(0, 4); y++) span.push(y);
  const top = Math.max(...span.map(y => (years[y] || []).length));
  $(".years").innerHTML = span.map(y => { const n = (years[y] || []).length; return '<button data-y="' + y + '" aria-pressed="false" aria-label="' + y + ": " + n + ' closings">' + (n || "") + '<i style="height:' + n / top * 120 + 'px"></i>’' + String(y).slice(2) + "</button>"; }).join("");
  const show = y => { $$(".years button").forEach(b => b.setAttribute("aria-pressed", b.dataset.y === String(y)));
    const list = years[y] || []; $(".closed").innerHTML = "<h3>" + y + ": " + (list.length ? list.length + (list.length === 1 ? " closing" : " closings") : "none") + "</h3>" + (list.length ? '<table class="table"><tr><th>Closed on</th><th>Bank</th><th class="num hide">Money in it</th><th class="num">Dark of 100</th></tr>' + list.map(c => "<tr><td>" + new Date(c.end + "T12:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) + '</td><td><a href="#/us/' + c.cert + '">' + esc(by.get(c.cert).name) + "</a><br><small>" + esc(by.get(c.cert).place) + '</small></td><td class="num hide">' + money(c.asset) + '</td><td class="num">' + Math.round(c.dark / 100) + "</td></tr>").join("") + "</table>" : ""); };
  $(".years").onclick = ev => { const b = ev.target.closest("button"); if (b) show(b.dataset.y); };
  show(span.at(-1)); $(".years").scrollLeft = 9999;
}

const purse = { eu: false, rows: [] };
async function coverPage() {
  main.innerHTML = "<h1>Is mine covered?</h1><p>If a bank closes, the law covers your money up to a limit <b>per bank</b>, not per card. Two names can be one bank, and then they share one limit. Nothing you type here leaves this page, and it is forgotten when you close it.</p>"
    + '<div class="switch" role="group" aria-label="Where are your accounts?"><button data-eu="">United States</button><button data-eu="1">European Union</button></div><section></section>';
  const el = $("section");
  const draw = () => {
    const eu = purse.eu, s = eu ? "€" : "$";
    $$(".switch button").forEach(b => b.setAttribute("aria-pressed", !!b.dataset.eu === eu));
    el.innerHTML = (eu ? '<div class="find"><label for="q">Name of the bank, as it stands in the imprint of its website, not on the card</label><input id="q" type="text" autocomplete="off"></div>' : finder("Which bank? The name on the card or its website will do", "Marcus, Chase, jpmorgan.com…"))
      + '<form class="row3"><div><small>Chosen</small><div class="chosen"><b>none yet</b></div></div><div><label for="amount">Amount in ' + s + '</label><input id="amount" type="number" min="1" step="any" inputmode="decimal" required></div><div><label for="owners">Whose is it?</label><select id="owners"><option value="1">mine alone</option><option value="2">two of us</option><option value="3">three of us</option><option value="4">four of us</option></select></div><button>Add</button></form><p class="say" role="alert"></p><div class="result" aria-live="polite"></div>';
    let chosen = null;
    if (eu) $("#q").oninput = ev => { const v = ev.target.value.trim(); chosen = v ? { bank: "eu:" + fold(v), name: v, full: v } : null; $(".chosen b").textContent = v || "none yet"; };
    else wireFinder((e, by) => { chosen = { bank: e.id, name: by, full: e.name }; $(".chosen b").textContent = by === e.name ? by : by + " (" + e.name + ")"; $("#q").value = ""; $("#amount").focus(); }, e => !e.eu && e.status === 0);
    $("form").onsubmit = ev => { ev.preventDefault(); if (!chosen) { $(".say").textContent = eu ? "Type the name of the bank first." : "Choose a bank from the list first."; return $("#q").focus(); }
      purse.rows.push({ ...chosen, eu, amount: +$("#amount").value, owners: +$("#owners").value }); draw(); };
    const rows = purse.rows.filter(r => r.eu === eu), groups = cover(rows, eu ? 100000 : 250000, !eu), f = v => s + v.toLocaleString("en-US", { maximumFractionDigits: 2 });
    const full = id => rows.find(r => r.bank === id).full, open = groups.reduce((a, g) => a + g.open, 0);
    $(".result").innerHTML = rows.length ? '<p class="big" style="font-size:1.5rem">' + (open ? f(open) + " of your money stands in the rain." : "All of it is under the umbrella.") + "</p>"
      + groups.filter(g => g.names.length > 1).map(g => '<p class="notice"><b>' + esc(list(g.names)) + "</b> are names of one and the same bank" + (g.names.includes(full(g.bank)) ? "" : ", " + esc(full(g.bank))) + ". They share one limit.</p>").join("")
      + '<table class="table"><tr><th>Bank</th><th class="num">Your part</th><th class="num">Covered</th><th class="num">Not covered</th></tr>' + groups.map(g => "<tr><td>" + esc(full(g.bank)) + (g.joint ? "<br><small>shared accounts, counted apart</small>" : "") + '</td><td class="num">' + f(g.mine) + '</td><td class="num">' + f(g.covered) + '</td><td class="num">' + f(g.open) + "</td></tr>").join("") + '</table><p><button class="quiet clear">Start again</button></p>' : "";
    if ($(".clear")) $(".clear").onclick = () => { purse.rows = purse.rows.filter(r => r.eu !== eu); draw(); };
    $(".result").insertAdjacentHTML("beforeend", "<p><small>" + (eu ? "Limit: €100,000 per person and bank, all accounts added up; shared accounts are split equally unless agreed otherwise. Money from selling a home and some other events is covered higher for at least three months. Brands of one bank share the limit, and the bank must say so. Groups of savings and cooperative banks often protect each other beyond the law. Source: Directive 2014/49/EU, articles 6 to 8." : "Limit: $250,000 per person, per bank, for each kind of account. This page knows two kinds, yours alone and shared ones, and splits shared ones equally. Pension accounts, trusts and firms have limits of their own. Shares, funds and coins are never covered. Source: FDIC, Your Insured Deposits.") + "</small></p>");
  };
  $(".switch").onclick = ev => { const b = ev.target.closest("button"); if (b) { purse.eu = !!b.dataset.eu; draw(); } };
  draw();
}

function about() {
  main.innerHTML = "<h1>How this works</h1><p>In a film of 1946 people storm a small savings bank, and the man behind the counter tells them that their money is not there: it is in Joe's house, right next to theirs. That is true of nearly every bank, and banks in America and the large ones in Europe have to publish roughly where it is. Hardly anybody reads it. This page turns those reports into towns.</p>"
    + "<h2>The hundred windows</h2><p>All the money a bank works with, from savers, lenders and owners, is mixed. So one hundred of yours is spread like the whole. Each window is one of the hundred, rounded so that they always add up. In American towns loans are counted after what the bank has already written off.</p><p>What a window says about itself, how long until its interest can change for example, is dealt out in the proportions of the report. No window is a real person. Joe is all of them.</p>"
    + "<h2>What it does not do</h2><p>It gives no marks and predicts nothing. A dark window is not a scandal, and a short queue is not a warning: a bank that lends to Joe cannot have the money in the till as well. That is what a bank is for, and why the cover exists.</p>"
    + "<h2>Where the reports come from</h2><p>American banks: the public data service of the FDIC, the agency that insures deposits; every December from 1992 to 2025, 30 September 2026, and the last report of each closed bank. Credit unions report elsewhere and are not in here.</p><p>European banks: the EU-wide transparency exercise 2025 of the European Banking Authority, as of 30 June 2025. It covers the large groups, not every savings bank in town, and it was the last of its kind. Fewer things are said there, and this page then writes “not said”.</p>"
    + "<h2>What this page learns about you</h2><p>Nothing is stored and nothing is asked. The reports lie in 128 parcels of about 130 banks each; whoever runs this site could see which parcel you fetch, not which bank you open. What you type under “Is mine covered?” never leaves your browser.</p>"
    + "<h2>Not advice</h2><p>This explains reports. It does not know your life, and it is no recommendation for or against any bank.</p><p>The people who made it have no training in banking, finance or law. The banks are named only because the figures come from their own published reports. The windows and the queue are arithmetic, the same for every bank, and do not say that any bank is unsafe or about to fail. There may be mistakes; only the original reports count. Nobody here is liable for what you do because of this page.</p>";
}
function lost() { main.innerHTML = '<h1>There is no such house.</h1><p>The address leads to no bank in these reports.</p><p><a class="btn" href="#/">To the beginning</a></p>'; }

async function route(first) {
  const [a, b, c, d] = location.hash.replace(/^#\/?/, "").split("/");
  document.title = "In Joe's House: who has your money?";
  try {
    if (!a) await home(); else if (a === "all") await bankPage("all", "all", b === "town" ? "" : b, c);
    else if (a === "us" || a === "eu") await bankPage(a, b, c === "town" ? "" : c, d);
    else if (a === "walks") await walks(); else if (a === "cover") await coverPage(); else if (a === "about") about(); else lost();
  } catch (e) {
    console.error(e);
    main.innerHTML = '<h1>The reports did not arrive.</h1><p>Is the program still running? Start it again with <b>python3 start.py</b> and load this page anew.</p><p><small>' + esc(e.message) + "</small></p>";
  }
  if (first !== true) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
}
addEventListener("hashchange", route);
route(true);
