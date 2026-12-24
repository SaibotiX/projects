"use strict";
const $ = q => document.querySelector(q), XMR = 1e12, FEW = 30, MANY = 730;
const S = {page: null, from: null, facts: null, all: {}, list: [], checked: {}, shown: null, days: null, giving: null, feed: null};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// Small helpers. Whatever strangers wrote goes in as text, never as HTML.
function el(tag, props, ...inside) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) k === "class" ? e.className = v : k in e ? e[k] = v : e.setAttribute(k, v);
  e.append(...inside.filter(x => x !== null && x !== undefined));
  return e;
}
const xmr = (n, places = 4) => (Number(n) / XMR).toFixed(places);
const short = n => String(+(Number(n) / XMR).toFixed(6));
const plural = (n, one, many) => n + " " + (n === 1 ? one : many || one + "s");
const day = d => +d.slice(8) + " " + MONTHS[+d.slice(5, 7) - 1];
const long = d => day(d) + " " + d.slice(0, 4);
const span = n => n < 730 ? plural(n, "day") : Math.floor(n / 365) + " years " + plural(n % 365, "day");
const later = (d, n) => new Date(Date.parse(d) + n * 864e5).toISOString().slice(0, 10);
const bytes = h => Uint8Array.from(h.match(/../g) || [], x => parseInt(x, 16));
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, "0")).join("");
const names = list => list.length < 2 ? list.join("") : list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
const sha = async t => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(t)));
function remember(key, value) {
  try {
    if (value === undefined) return JSON.parse(localStorage.getItem("ownrent " + key));
    localStorage.setItem("ownrent " + key, JSON.stringify(value));
  } catch { return null; }
}
async function ask(url, body, wait = 8000) {
  const answer = await fetch(url, {signal: AbortSignal.timeout(wait), ...(body ? {method: "POST", body: JSON.stringify(body)} : {})});
  const data = await answer.json();
  if (!answer.ok) { const e = new Error(data.error || "That did not work."); e.told = true; throw e; }
  return data;
}
function say(text) {
  clearTimeout(S.quiet);
  if ($("#sa").textContent !== text) $("#sa").textContent = text;
  if (text) S.quiet = setTimeout(() => say(""), 30000);
}

// Is it genuine? The page's address is the fingerprint of its terms, and the terms name the pens and the hosts.
async function signed(by, text, sig) {
  const key = await crypto.subtle.importKey("raw", bytes(by), "Ed25519", false, ["verify"]);
  return crypto.subtle.verify("Ed25519", key, bytes(sig), new TextEncoder().encode(text));
}
async function check(facts) {
  const name = [facts.version && facts.version.hash, facts.purse && facts.purse.address].join();
  if (S.checked[name]) return S.checked[name];
  const out = {terms: false, text: null, purse: null};
  try {
    const terms = JSON.parse(facts.terms);
    out.terms = await sha(facts.terms) === facts.page;
    if (facts.text) {
      const says = JSON.parse(facts.text.body);
      out.text = out.terms && terms.pens.includes(facts.text.pen) && await signed(facts.text.pen, facts.text.body, facts.text.sig)
        && (says.n === 1 ? await sha(facts.text.body) === terms.first : says.page === facts.page);
    }
    if (facts.purse) {
      const says = JSON.parse(facts.purse.body);
      out.purse = out.terms && says.page === facts.page && says.address === facts.purse.address && new Set(says.keepers).size === 3;
      for (const k of says.keepers) out.purse = out.purse && terms.hosts.includes(k) && !!facts.purse.sigs[k] && await signed(k, facts.purse.body, facts.purse.sigs[k]);
    }
  } catch (e) { out.cannot = !(window.crypto && crypto.subtle) || e.name === "NotSupportedError"; }
  return S.checked[name] = out;
}
// A gift's address may carry a number for its word. Its two keys must still be those of the purse.
function keysOf(address) {
  const alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz", sizes = {11: 8, 7: 5, 6: 4, 5: 3, 3: 2, 2: 1, 9: 6, 10: 7};
  let out = "";
  for (let i = 0; i < address.length; i += 11) {
    const part = address.slice(i, i + 11);
    let n = 0n;
    for (const c of part) n = n * 58n + BigInt(alphabet.indexOf(c));
    out += n.toString(16).padStart(sizes[part.length] * 2, "0");
  }
  return out.slice(2, 130);
}

// Asking the hosts
const WORTH = {awake: 9, asleep: 9, unborn: 8, waiting: 7, unread: 6, standby: 5, dropped: 2, forgotten: 3};
async function lookAll() {
  const page = S.page;
  await Promise.all(FACTS.hosts.map(async url => {
    try { S.all[url] = await ask(url + "/api/page/" + page); }
    catch (e) { S.all[url] = e.told ? {state: "unknown"} : null; }
  }));
  if (page !== S.page) return;
  const living = FACTS.hosts.filter(u => S.all[u]), worth = u => WORTH[(S.all[u] || {}).state] || 0;
  const best = living.sort((a, b) => worth(b) - worth(a) || (S.all[b].version || {n: 0}).n - (S.all[a].version || {n: 0}).n)[0];
  const here = S.from && S.all[S.from];
  if (!best) { S.from = null; S.facts = null; return draw(); }
  if (!here || worth(S.from) < worth(best) || (here.version && S.all[best].version && here.version.n < S.all[best].version.n)) {
    if (S.from && !here) S.moved = (S.lastname || "The host") + " does not answer any more. " + (S.all[best].name || "Another host") + " gives you the same page.";
    S.from = best;
  }
  S.facts = S.all[S.from];
  S.lastname = S.facts.name;
  if (S.facts.state !== "unknown") S.ok = await check(S.facts);
  draw();
}
async function lookAtList() {
  // A host lists only pages whose purse it can see, so all of them are asked.
  const found = {};
  for (const list of await Promise.allSettled(FACTS.hosts.map(u => ask(u + "/api/pages")))) for (const p of list.value || []) found[p.page] = p;
  S.list = Object.values(found).sort((a, b) => b.days - a.days || (a.page < b.page ? -1 : 1));
  drawOthers();
}

// Drawing
function flame(asleep, days) {
  const h = Math.min(1, .35 + days / 400);
  // Fixed drawing, no text of others in it.
  $("#fl").innerHTML = '<path d="M30 58h90v72H30z" fill="' + (asleep ? "#4b2c7c" : "#ffd84a") + '" stroke="#26123a" stroke-width="6"/><path d="M20 58h110L112 34H38zM24 130h102v14H24zM75 34V18" fill="#26123a" stroke="#26123a" stroke-width="6" stroke-linejoin="round"/><circle cx="75" cy="12" r="8" fill="none" stroke="#26123a" stroke-width="6"/>' + (asleep
    ? '<path d="M62 106q13 8 26 0M56 88q7 6 14 0M80 88q7 6 14 0" stroke="#cdbbe3" stroke-width="4" fill="none" stroke-linecap="round"/><text x="108" y="30" fill="#cdbbe3" font-size="26" font-weight="800">z z</text>'
    : '<g class="flick"><path transform="translate(75 126) scale(' + h.toFixed(3) + ')" d="M0 0q-26 0-24-24 2-18 16-28 0 14 8 16 2-18-4-34 34 22 30 50Q24 0 0 0Z" fill="#ff7f6b" stroke="#26123a" stroke-width="5"/></g>');
}
function count(to) {
  const box = $("#dy"), from = +box.textContent;
  clearInterval(S.count);
  if (!Number.isFinite(from) || Math.abs(to - from) < 2 || matchMedia("(prefers-reduced-motion:reduce)").matches) { box.textContent = to; return; }
  let i = 0;
  S.count = setInterval(() => { i++; box.textContent = Math.round(from + (to - from) * i / 14); if (i >= 14) clearInterval(S.count); }, 40);
}
function blocks(says, where) {
  let table = null, words = [];
  const flush = () => { if (words.length) where.append(el("p", {}, words.join(" "))); words = []; };
  for (const raw of says.text.split("\n")) {
    const line = raw.trim(), picture = /^\[picture (\d)\]$/.exec(line), row = line.indexOf(" | ");
    if (row < 0) table = null;
    if (!line) flush();
    else if (line.startsWith("# ")) { flush(); where.append(el("h3", {}, line.slice(2))); }
    else if (picture) {
      flush();
      const p = says.pictures[picture[1] - 1];
      if (p && /^image\/(png|jpeg)$/.test(p.type)) where.append(el("img", {alt: p.alt, src: "data:" + p.type + ";base64," + p.data}));
    } else if (row > 0) {
      flush();
      if (!table) where.append(table = el("table"));
      table.append(el("tr", {}, el("th", {scope: "row", class: row < 14 ? "one" : ""}, line.slice(0, row)), el("td", {}, line.slice(row + 3))));
    } else words.push(line);
  }
  flush();
}
function others(facts) { return FACTS.hosts.filter(u => u !== S.from && (S.all[u] || {}).version && S.all[u].state === facts.state); }
function drawText(f) {
  const tx = $("#tx"), same = others(f).filter(u => S.all[u].version.hash === (f.version || {}).hash).map(u => S.all[u].name);
  const older = others(f).filter(u => f.version && S.all[u].version.n < f.version.n).map(u => S.all[u].name);
  const key = JSON.stringify([f.page, f.state, f.version, f.unread, same, older, f.name, S.ok, f.hosts && f.hosts.map(h => [h.read, h.left]), !!f.purse]);
  if (S.shown === key) return;
  S.shown = key;
  tx.replaceChildren();
  if (f.state === "awake" && f.text && S.ok.text === false && !S.ok.cannot) {
    tx.append(el("h2", {}, "This is not the page"), el("p", {}, f.name + " handed out something that no pen of this page has signed. It is not shown here. Another host may have the right one."));
    return;
  }
  if (f.state === "awake" && f.text) {
    const says = JSON.parse(f.text.body);
    document.title = says.title;
    tx.append(el("h2", {}, says.title), el("p", {}, el("small", {}, "Last change: " + long(f.version.day) + ".")));
    blocks(says, tx);
    const seal = S.ok.cannot
      ? el("p", {class: "seal bad"}, el("b", {}, "Not checked. "), "This browser cannot check signatures. A newer one can.")
      : el("p", {class: "seal"}, el("b", {}, "✓ Genuine. "), "Version " + f.version.n + ", signed with one of its pens. You have it from " + f.name + (same.length ? "; " + names(same) + (same.length > 1 ? " show" : " shows") + " the same." : "."),
        older.length ? " " + names(older) + " still " + (older.length > 1 ? "show" : "shows") + " an older version." : "", f.unread ? " A newer version waits to be read by the hosts." : "");
    tx.append(seal);
  } else if (f.state === "asleep") {
    document.title = f.title + " (asleep)";
    const veil = el("div", {class: "veil", "aria-hidden": "true"});
    for (let i = 0; i < 8; i++) veil.append(el("i"));
    tx.append(el("h2", {}, f.title), el("p", {}, "Asleep since " + long(f.since || f.date) + "."), veil);
  } else if (["unread", "waiting", "unborn"].includes(f.state)) {
    const took = f.hosts.filter(h => h.read), no = f.hosts.filter(h => h.left !== null);
    const step = (ok, text) => el("li", ok ? {class: "ok"} : {}, text);
    tx.append(el("h2", {}, f.title || "A page on its way"), el("p", {}, "Nobody can read it yet. What happens before it lives:"),
      el("ol", {class: "steps"}, step(true, "It lies with its hosts, " + names(f.hosts.map(h => h.name)) + "."),
        step(took.length >= 3, took.length ? "Read and taken by " + names(took.map(h => h.name)) + ". Three are needed." : "The people who run the hosts read it first. Three must take it."),
        step(!!f.purse, f.purse ? "Three hosts have made its purse. None of them can open it alone." : "Three hosts make a purse that opens only with two keys."),
        step(false, "The first coin lights the lantern.")));
    if (no.length) tx.append(el("p", {}, names(no.map(h => h.name + (h.left ? " (“" + h.left + "”)" : ""))) + " did not take it."));
  } else if (f.state === "forgotten") {
    tx.append(el("h2", {}, "This page was let go"), el("p", {}, "It slept for longer than its hosts had promised to keep it, and nobody woke it. Please send no coins to its old address."));
  } else if (f.state === "dropped") {
    tx.append(el("h2", {}, "No host shows this page any more"), el("p", {}, "Each host decides for itself what it keeps, and these gave the page up:"));
    for (const h of f.hosts.filter(h => h.left !== null)) tx.append(el("p", {}, el("b", {}, h.name + ": "), h.left || "no reason given"));
  } else tx.append(el("h2", {}, "This page is not here"), el("p", {}, "The hosts that answer do not know this address. Check it, or look at the others below."));
}
function drawPurse(f) {
  const feedable = f.purse && S.ok.purse && ["awake", "asleep", "unborn"].includes(f.state);
  const asleep = f.state !== "awake", box = $("#dy");
  $("#pg").className = "pg" + (f.state === "asleep" ? " zz" : "");
  flame(asleep, f.days);
  box.classList.toggle("word", asleep);
  if (asleep) { clearInterval(S.count); box.textContent = {asleep: "asleep", forgotten: "let go", dropped: "dropped"}[f.state] || "not yet"; } else count(f.days);
  const left = f.state === "asleep" ? later(f.since || f.date, Math.min(...f.hosts.filter(h => h.keeper).map(h => h.promise))) : "";
  $("#un").textContent = f.coming ? "Coins are on their way: " + short(f.coming) + " XMR." : asleep
    ? {asleep: "The page is kept, but not shown. One coin wakes it. Its hosts promise to keep it until " + long(left || f.date) + ".",
       unborn: "Everything is ready. It waits for its first coin.", waiting: "Its hosts are making the purse.", unread: "Its hosts are reading."}[f.state] || ""
    : f.days < FEW ? (f.days === 1 ? "day" : "days") + " of light left. It is getting hungry." : "days of light left";
  const key = JSON.stringify([feedable, f.page, f.rent, f.state === "unborn", f.days > MANY, f.purse && !S.ok.purse]);
  if (S.feed === key) return;
  S.feed = key;
  const fe = $("#fe");
  fe.replaceChildren();
  if (f.purse && !S.ok.purse) fe.append(el("p", {class: "wide"}, S.ok.cannot ? "This browser cannot check the purse. Use a newer one to give." : "This purse is not signed by the page’s hosts. Please give nothing."));
  if (!feedable) return;
  const first = f.state === "unborn" && remember("first " + f.page);
  if (first) fe.append(el("button", {class: "wide", onclick: () => give("The first rent", first, f)}, "Pay the first rent", el("small", {}, short(first) + " XMR, " + plural(Math.floor(first / f.rent), "day"))));
  for (const [name, n] of [["A coin", 10], ["A month", 30], ["A year", 365]])
    fe.append(el("button", {onclick: () => give(name, f.rent * n, f)}, name, el("small", {}, short(f.rent * n) + (n === 10 ? ", 10 days" : ""))));
  if (f.days > MANY) fe.append(el("small", {class: "wide", style: "grid-column:1/-1;background:none"}, "It has enough for more than two years. Perhaps one of the others below is hungrier."));
}
function drawBook(f) {
  const bk = $("#bk"), old = new Set([...bk.children].map(x => x.dataset.id)), t = f.totals;
  const key = JSON.stringify([f.book, t, f.page]);
  if (S.book === key) return;
  const same = S.bookOf === f.page;
  S.book = key; S.bookOf = f.page;
  if (!t || !f.book.length) { bk.replaceChildren(el("li", {}, el("span"), el("span", {}, "Nothing has come in yet."), el("span"))); $("#exact").replaceChildren(); $("#locked").replaceChildren(); return; }
  const lines = f.book.map(b => {
    const text = el("span"), li = el("li", same && !old.has(b.txid) ? {class: "new"} : {}, el("span", {}, day(b.day)), text, el("span", {title: b.amount + " of the smallest unit"}, (b.what === "gift" ? "+" : "-") + xmr(b.amount)));
    li.dataset.id = b.txid;
    if (b.what === "gift") {
      text.append(b.word ? "Somebody, “" + b.word + "”" : "Somebody without a word");
      if (b.word) text.append(" ", el("button", {class: "link", onclick: e => report(b, e.target)}, "report"));
    } else if (b.what === "rent") {
      const m = MONTHS[+b.through.slice(5, 7) - 1];
      text.append(f.state === "asleep" && f.since && later(b.through, 1) >= f.since ? "Rent, down to the last coin" : "Rent up to " + day(b.through),
        el("small", {}, b.to.map(x => x.name + " " + plural(x.days, "day")).join(", ") + ". Network fee " + xmr(b.fee)));
    } else if (b.what === "move") { li.lastChild.textContent = "-" + xmr(b.fee); text.append("Moved to a new purse, because its keepers changed", el("small", {}, xmr(b.amount) + " went across; only the network fee is gone")); }
    else text.append("Everything that was left went to another page, because this one has no hosts any more");
    return li;
  });
  const shown = lines.slice(0, 7), rest = lines.slice(7);
  shown.push(el("li", {class: "sum"}, el("span"), el("span", {}, "In the purse now"), el("span", {}, xmr(t.left))));
  if (rest.length) shown.splice(7, 0, el("li", {}, el("span"), el("button", {class: "link", style: "text-align:left", onclick: e => e.target.closest("li").replaceWith(...rest)}, plural(rest.length, "older line")), el("span")));
  bk.replaceChildren(...shown);
  const row = (a, b) => el("tr", {}, el("td", {}, a), el("td", {}, xmr(b, 12)));
  const open = $("#exact details") && $("#exact details").open;
  $("#exact").replaceChildren(el("details", {open: !!open}, el("summary", {}, "To the last unit, and how to check it"), el("table", {class: "facts"},
    row("Came in", t.in), row("Paid to hosts" + (f.book.some(b => b.what === "will") ? " and passed on" : ""), -t.paid), row("Fees of the Monero network", -t.fees), row("In the purse", t.left), row("Of that, earned by hosts but not yet paid", t.owed), row("Kept back for the next network fee", Math.min(t.reserve, t.left))),
    f.purse ? el("div", {}, el("p", {}, "With these two lines any Monero wallet can watch what comes into the present purse. They open nothing."), el("p", {class: "code"}, f.purse.address), el("p", {class: "code"}, f.purse.view)) : null));
  $("#locked").replaceChildren(...(t.locked > 0 ? [el("p", {class: "warn"}, el("b", {}, xmr(t.locked) + " XMR are locked in an older purse. "), "Two of its three keepers fell silent at the same time. Nobody can pay or take these coins until one of them is back; then they come here by themselves.")] : []));
}
function drawHosts(f) {
  const key = JSON.stringify([f.hosts, f.page, f.totals && f.totals.left, FACTS.hosts.map(u => !!S.all[u])]);
  if (S.hosts === key) return;
  S.hosts = key;
  $("#ho").replaceChildren(...f.hosts.map(h => {
    const on = !!S.all[h.url], took = h.left !== null;
    const role = took ? "Gave the page up" + (h.left ? ": “" + h.left + "”" : "") : !on ? "Does not answer now" + (h.keeper && h.missing ? ", no proof for " + plural(h.missing, "day") : "") : h.keeper ? "Keeps the page" : h.read ? "Waits its turn, has read the page" : "Has not taken the page";
    const lights = el("div", {class: "lights", role: "img", "aria-label": h.proofs.filter(Boolean).length + " of the last 14 days proved"}, ...h.proofs.map(p => el("i", p ? {class: "on"} : {})));
    return el("div", {class: on && h.keeper && !took ? "" : on && h.read ? "wait" : "z"}, el("h3", {}, h.name), el("p", {}, role), h.keeper || h.proofs.some(Boolean) ? lights : null,
      el("small", {}, h.earned ? "Rent so far " + xmr(h.earned) : ""), el("small", {}, "Keeps a sleeping page " + plural(h.promise, "day")), el("small", {}, h.contact));
  }));
  const keepers = f.hosts.filter(h => h.keeper).map(h => h.name), t = f.totals;
  const line = (who, what) => el("li", {}, el("b", {}, who), el("span", {}, what));
  $("#who").replaceChildren(
    line("One host alone", "Nothing. One key does not open it."),
    line("Two keepers together", "Everything that is in it" + (t ? ", today " + xmr(t.left) + " XMR" : "") + ". No program can prevent that. It is why the hosts are different people with names, and why it is wise to keep a purse small."),
    line("Those with a pen", "Nothing. A pen changes the page, not the purse. Not even the founder can take coins back."),
    line("If one keeper vanishes", "Nothing is lost. The page stays up, and after three days the next host takes its place" + (keepers.length ? " beside the other two" : "") + "."),
    line("If two vanish at once", "The coins are locked, for thieves too, until one of the two is back. The page stays up with the third. After 14 days the third starts a new purse with other hosts, and it lives from new coins."),
    line("If a host drops the page", "Its key is worth nothing alone. The other two take the coins to a new purse without it. If all hosts drop the page, what is left goes to another page that the founder named, never to a host."),
    line("What nobody knows yet", "Monero itself calls shared purses experimental: a fault in them could still lose the coins."));
}
function drawOthers() {
  $("#ot").replaceChildren(...S.list.filter(p => p.page !== S.page).map(p => el("button", {class: p.state === "awake" ? "" : "z", onclick: () => { location.hash = "/" + p.page; scrollTo({top: 0}); }},
    el("b", {}, p.title), el("small", {}, p.state === "awake" ? span(p.days) + " left. " + (p.days < FEW ? "Hungry." : "Fed " + plural(p.gifts, "time") + ".") : "Asleep since " + day(p.since || "2000-01-01") + ". One coin wakes it."))));
  if (!$("#ot").children.length) $("#ot").append(el("p", {}, "None at these hosts at the moment."));
}
function draw() {
  const f = S.facts;
  if (!f) {
    S.shown = S.feed = null;
    $("#tx").replaceChildren(el("h2", {}, "No host answers"), el("p", {}, "None of the hosts this door knows can be reached. Check your connection. If only the hosts are gone, try again tomorrow: the page is not lost as long as one of them comes back."));
    $("#dy").textContent = "?"; $("#dy").classList.add("word"); $("#un").textContent = ""; $("#fe").replaceChildren(); flame(true, 0);
    return hook();
  }
  if (S.moved) { say(S.moved); S.moved = null; }
  drawText(f);
  if (f.state === "unknown") { $("#dy").textContent = "?"; $("#fe").replaceChildren(); return hook(); }
  drawPurse(f); drawBook(f); drawHosts(f);
  $("#pens").textContent = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}[JSON.parse(f.terms).pens.length] || "several";
  $("#plain").href = S.from + "/read/" + f.page;
  if (S.waiting) S.waiting(f);
  hook();
}
function hook() { if (typeof practiceDraw === "function") practiceDraw(S.facts); }

// Giving
function give(name, amount, f) {
  const box = $("#give"), err = el("p", {class: "err", role: "alert"}), word = el("input", {type: "text", maxLength: 80, placeholder: "the beech is dry", id: "wd"});
  const go = el("button", {class: "b", type: "submit"}, typeof practicePay === "function" ? "Pay with practice coins" : "Show me where to send it");
  const close = () => { box.hidden = true; $("#fe").hidden = false; };
  const form = el("form", {onsubmit: async e => {
    e.preventDefault(); err.textContent = ""; go.disabled = true;
    try {
      const got = await ask(S.from + "/api/word", {page: f.page, text: word.value}, 30000);
      if (keysOf(got.address) !== keysOf(S.facts.purse.address)) throw Object.assign(new Error(f.name + " named an address that is not the page’s purse. Nothing was paid. Close this and try again: another host may answer."), {told: true});
      const before = S.facts.days, slept = S.facts.state !== "awake", gifts = S.facts.totals.in;
      S.waiting = now => {
        if (!now.totals || now.totals.in <= gifts) return;
        S.waiting = null; close();
        if (slept) $("#dy").scrollIntoView({block: "center"});  // the text above it has just come back
        say(slept ? (now.state === "awake" ? (f.state === "unborn" ? "It lives. " : "It is awake again, with everything where it was. ") + plural(now.days, "day") + " of light; a small sum stays aside for the network’s fee." : "Thank you. That is not quite a day’s rent yet; it stays in the purse and counts.")
          : "Thank you. " + plural(now.days - before, "more day") + " for everybody who needs it. The purse does not know your name.");
      };
      if (typeof practicePay === "function") { await practicePay(got.address, amount); go.textContent = "On its way"; }
      else {
        const copy = el("button", {class: "b s", type: "button", onclick: async () => { try { await navigator.clipboard.writeText(got.address); copy.textContent = "Copied"; } catch { copy.textContent = "Mark it and copy by hand"; } }}, "Copy the address");
        form.replaceChildren(el("b", {}, "Send " + short(amount) + " XMR, or what you like, to:"), el("p", {class: "code"}, got.address), el("div", {class: "row"}, copy, el("a", {href: "monero:" + got.address + "?tx_amount=" + short(amount), style: "color:#5a2aa0"}, "Open my wallet")),
          el("p", {}, "It shows here after about two minutes. You may close this window; the coins arrive all the same. The address holds only for this purse, so take a new one from here next time."), el("button", {class: "b o s", type: "button", onclick: close}, "Close"));
      }
    } catch (x) { err.textContent = x.told ? x.message : "That did not work. Try again in a moment."; go.disabled = false; }
  }}, el("b", {}, name + ": " + short(amount) + " XMR, " + plural(Math.floor(amount / f.rent), "day")),
    el("label", {}, "A short word for the book, if you like. Everybody can read it.", word), err,
    el("div", {class: "row"}, go, el("button", {class: "b o", type: "button", onclick: () => { S.waiting = null; close(); $("#fe button").focus(); }}, "Back")));
  box.replaceChildren(form); box.hidden = false; $("#fe").hidden = true; word.focus();
}
async function report(line, button) {
  button.disabled = true;
  const done = await Promise.allSettled(S.facts.hosts.filter(h => h.keeper).map(h => ask(h.url + "/api/report", {page: S.page, pid: line.pid})));
  button.textContent = done.some(d => d.status === "fulfilled") ? "reported to its hosts" : "could not report";
}

// Writing: a new page, or a new version with a pen
const DER = "302e020100300506032b657004220420";
async function pen(seed) {
  const key = await crypto.subtle.importKey("pkcs8", bytes(DER + seed), "Ed25519", true, ["sign"]);
  const id = hex(Uint8Array.from(atob((await crypto.subtle.exportKey("jwk", key)).x.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0)));
  return {id, seed, sign: async t => hex(await crypto.subtle.sign("Ed25519", key, new TextEncoder().encode(t)))};
}
const newPen = () => pen(hex(crypto.getRandomValues(new Uint8Array(32))));
function dialog(title, ...inside) {
  const dg = $("#dg");
  dg.replaceChildren(el("h2", {id: "dgh"}, title), ...inside);
  if (!dg.open) dg.showModal();
  dg.scrollTop = 0;
  return dg;
}
async function shrink(file) {
  const picture = await createImageBitmap(file);
  for (const [side, quality] of [[1000, .85], [800, .75], [600, .65], [420, .55]]) {
    const k = Math.min(1, side / Math.max(picture.width, picture.height)), c = el("canvas", {width: Math.max(1, picture.width * k), height: Math.max(1, picture.height * k)}), g = c.getContext("2d");
    g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(picture, 0, 0, c.width, c.height);
    const data = c.toDataURL("image/jpeg", quality).split(",")[1];
    if (data.length < 195000) return {alt: "", type: "image/jpeg", data};
  }
  throw new Error("too large");
}
function editor(says, title, send, go, ...more) {
  const pictures = says.pictures.map(p => ({...p})), err = el("p", {class: "err", role: "alert"}), view = el("div", {class: "tx"}), shelf = el("div", {class: "pics"});
  const name = el("input", {type: "text", maxLength: 80, value: says.title}), text = el("textarea", {rows: 12, maxLength: 40000, value: says.text});
  const now = () => ({title: name.value.trim(), text: text.value, pictures});
  const look = () => { view.replaceChildren(el("h2", {}, name.value)); blocks(now(), view); };
  const shelve = () => { shelf.replaceChildren(...pictures.map((p, i) => el("figure", {}, el("img", {alt: "", src: "data:" + p.type + ";base64," + p.data}), el("label", {}, "[picture " + (i + 1) + "] shows", el("input", {type: "text", maxLength: 200, value: p.alt, oninput: e => { p.alt = e.target.value; }})), el("button", {class: "link", type: "button", onclick: () => { pictures.splice(i, 1); shelve(); look(); }}, "take it out")))); };
  name.oninput = text.oninput = look; shelve(); look();
  const file = el("input", {type: "file", accept: "image/*", onchange: async () => {
    err.textContent = "";
    try { if (pictures.length >= 4) throw 0; pictures.push(await shrink(file.files[0])); text.value += "\n\n[picture " + pictures.length + "]\n"; shelve(); look(); }
    catch { err.textContent = pictures.length >= 4 ? "A page holds four pictures at most." : "This picture cannot be read. Try a PNG or JPEG."; }
    file.value = "";
  }});
  const button = el("button", {class: "b", type: "submit"}, go);
  dialog(title, el("form", {onsubmit: async e => {
    e.preventDefault(); err.textContent = ""; button.disabled = true;
    try { await send(now()); } catch (x) { err.textContent = x.told ? x.message : "That did not work: " + x.message; button.disabled = false; }
  }}, el("label", {}, "Name of the page", name), el("label", {}, "Its text", text),
    el("p", {}, el("small", {}, "An empty line begins a new paragraph. “# ” begins a heading. “left | right” makes a line of a table. Links are shown as text and cannot be clicked. Scripts are not possible.")),
    el("label", {}, "Add a small picture. It is made smaller, and what the camera wrote into it is removed. ", file), shelf, ...more, err,
    el("div", {class: "row"}, button, el("button", {class: "b o", type: "button", onclick: () => $("#dg").close()}, "Not now")),
    el("h3", {style: "margin-top:1rem"}, "How it will look"), view));
  (name.value ? text : name).focus();
}
function amount() { const v = parseFloat($("#nm").value.replace(",", ".")); return v > 0 && v <= 50 ? Math.round(v * XMR) : 0; }
const rentNow = () => (S.facts && S.facts.rent) || XMR / 100;
$("#nb").onclick = () => {
  const n = Math.floor(amount() / rentNow()), t = $("#nt").value.trim();
  $("#nr").textContent = !amount() ? "Write a sum in XMR, for example " + short(rentNow() * 100) + "." : n < 1 ? "That is not even a day. Try " + short(rentNow() * 10) + "."
    : (t ? "“" + t + "”" : "It") + " would live " + (n > 730 ? "about " + Math.round(n / 365) + " years" : plural(n, "day")) + " without anybody else. After that it depends on whether somebody needs it.";
};
$("#nf").onsubmit = async e => {
  e.preventDefault();
  const t = $("#nt").value.trim(), first = amount();
  if (t.length < 3) { $("#nr").textContent = "Give it a name first, so that others know what they feed."; $("#nt").focus(); return; }
  if (first < rentNow()) { $("#nb").click(); $("#nm").focus(); return; }
  $("#nr").textContent = "";
  let hosts = [];
  for (const u of FACTS.hosts) { try { hosts = await ask(u + "/api/hosts"); if (hosts.length >= 3) break; } catch {} }
  if (hosts.length < 3) { $("#nr").textContent = "Three hosts are needed, and so many do not answer now. Try again later."; return; }
  const rent = Math.max(...hosts.map(h => h.rent)), heirs = S.list.filter(p => p.state === "awake");
  const heir = el("select", {}, ...heirs.map(p => el("option", {value: p.page}, p.title)), el("option", {value: ""}, "nobody: then they stay locked for ever"));
  const boxes = hosts.map(h => el("label", {style: "display:inline-block;margin-right:1rem"}, el("input", {type: "checkbox", checked: true, value: h.host}), " " + h.name));
  editor({title: t, text: "", pictures: []}, "Write it, then let it go", async says => {
    const chosen = boxes.map(b => b.firstChild).filter(b => b.checked).map(b => b.value);
    if (chosen.length < 3) throw Object.assign(new Error("Choose at least three hosts. More is safer: the others wait until they are needed."), {told: true});
    const pens = [await newPen(), await newPen(), await newPen()];
    const body = JSON.stringify({page: "", n: 1, before: "", ...says});
    const terms = JSON.stringify({pens: pens.map(p => p.id), hosts: chosen, rent, heir: heir.value || null, made: S.facts ? S.facts.day : Math.floor(Date.now() / 864e5), first: await sha(body)});
    const page = await sha(terms), parcel = {terms, body, pen: pens[0].id, sig: await pens[0].sign(body)};
    const sent = await Promise.allSettled(hosts.filter(h => chosen.includes(h.host)).map(h => ask(h.url + "/api/page", parcel, 20000)));
    if (sent.filter(s => s.status === "fulfilled").length < 3) throw (sent.find(s => s.status === "rejected" && s.reason.told) || {}).reason || Object.assign(new Error("Fewer than three hosts answered. Your text is still here; try again later."), {told: true});
    remember("first " + page, first);
    penBox(page, says.title, pens);
  }, "Set it free", el("fieldset", {style: "border:0;padding:0;margin:.8rem 0"}, el("legend", {}, el("b", {}, "Who may keep it. "), "The first three keep it; the others wait their turn."), ...boxes),
    el("label", {}, "If every host drops it, what is left in its purse goes to", heir),
    el("p", {}, "Rent: " + short(rent) + " XMR a day, for three hosts together. Pens, hosts and rent can never be changed afterwards. Nor can you take the page or its coins back."));
};
function penBox(page, title, pens) {
  const text = "Pens of the page “" + title + "”\nIts address: " + page + "\n\nWhoever has one of these lines can change the page. Keep one, give the others to people you trust.\nLost pens cannot be replaced.\n\n" + pens.map((p, i) => "pen " + (i + 1) + ":  pen-" + p.seed).join("\n") + "\n";
  const link = URL.createObjectURL(new Blob([text], {type: "text/plain"}));
  dialog("Take its pens with you", el("p", {}, "Three pens were made on this device. No host has seen them, and nobody can make new ones. Without a pen the page still lives, but nobody can change it."),
    ...pens.map((p, i) => el("p", {class: "code"}, "pen-" + p.seed)),
    el("div", {class: "row"}, el("a", {class: "b", href: link, download: "pens.txt", style: "text-decoration:none;color:#2b0700"}, "Save them as a file"), el("button", {class: "b o", onclick: () => { $("#dg").close(); $("#nt").value = ""; location.hash = "/" + page; scrollTo({top: 0}); }}, "I have them. Show me the page")));
}
$("#usepen").onclick = () => {
  if (!S.facts || !S.from) return;
  const box = el("input", {type: "text", autocomplete: "off", spellcheck: false, placeholder: "pen-…"}), err = el("p", {class: "err", role: "alert"});
  const lend = typeof practicePen === "function" ? el("button", {class: "b o", type: "button", onclick: async () => { try { box.value = "pen-" + (await practicePen(S.page)).pen; } catch (x) { err.textContent = x.message; } }}, "Lend me a pen (practice)") : null;
  dialog("Change the page", el("form", {onsubmit: async e => {
    e.preventDefault(); err.textContent = "";
    const seed = (/^\s*pen-([0-9a-f]{64})\s*$/i.exec(box.value) || [])[1];
    if (!seed) { err.textContent = "A pen looks like “pen-” and 64 letters and digits."; return; }
    try {
      const mine = await pen(seed.toLowerCase()), page = S.page, at = Math.floor(Date.now() / 1000);
      const now = await ask(S.from + "/api/pen", {page, pen: mine.id, at, sig: await mine.sign("let me change " + page + " at " + at)});
      editor(JSON.parse(now.body), "Change the page", async says => {
        const body = JSON.stringify({page, n: now.n + 1, before: now.hash, ...says}), sig = await mine.sign(body);
        const sent = await Promise.allSettled(S.facts.hosts.filter(h => h.left === null).map(h => ask(h.url + "/api/page", {body, pen: mine.id, sig}, 20000)));
        if (!sent.some(s => s.status === "fulfilled")) throw (sent.find(s => s.reason && s.reason.told) || {}).reason || new Error("no host answered");
        $("#dg").close();
        say("Your change lies with " + plural(sent.filter(s => s.status === "fulfilled").length, "host") + ". Each shows it as soon as the person who runs it has read it.");
        lookAll();
      }, "Send the change");
    } catch (x) { err.textContent = x.told ? x.message : "That did not work. " + x.message; }
  }}, el("p", {}, "The pen stays on this device. It only signs what you write."), el("label", {}, "Your pen", box), err, el("div", {class: "row"}, el("button", {class: "b", type: "submit"}, "Open the page with it"), lend, el("button", {class: "b o", type: "button", onclick: () => $("#dg").close()}, "Not now"))));
  box.focus();
};

// Complaints: to every host by itself, because each decides for itself
$("#complain").onclick = () => {
  if (!S.facts || !S.facts.hosts) return;
  const text = el("textarea", {maxLength: 2000, minLength: 10, required: true}), err = el("p", {class: "err", role: "alert"});
  const to = S.facts.hosts.filter(h => h.left === null && (h.keeper || h.read) && S.all[h.url]);
  dialog("Complain to its hosts", el("p", {}, "Your words go to " + names(to.map(h => h.name)) + ", each by itself. The person who runs a host reads them and answers; one may drop the page while another keeps it. Give no name unless you want to."),
    el("form", {onsubmit: async e => {
      e.preventDefault();
      const page = S.page, sent = await Promise.allSettled(to.map(async h => ({name: h.name, url: h.url, ticket: (await ask(h.url + "/api/complaint", {page, text: text.value})).ticket})));
      const kept = sent.filter(s => s.status === "fulfilled").map(s => s.value);
      if (!kept.length) { err.textContent = (sent.find(s => s.reason && s.reason.told) || {reason: {message: "No host answered. Try again later."}}).reason.message; return; }
      remember("complaint " + page, kept); $("#dg").close(); say("Your complaint lies with " + names(kept.map(k => k.name)) + ". Their answers will appear on this page, in this browser."); drawAnswers();
    }}, el("label", {}, "What is wrong?", text), err, el("div", {class: "row"}, el("button", {class: "b", type: "submit"}, "Send it"), el("button", {class: "b o", type: "button", onclick: () => $("#dg").close()}, "Not now")),
      el("p", {}, "Or write to a host directly: "), el("ul", {}, ...S.facts.hosts.map(h => el("li", {}, h.name + ": " + h.contact)))));
  text.focus();
};
async function drawAnswers() {
  const kept = remember("complaint " + S.page) || [], page = S.page;
  const lines = await Promise.all(kept.map(async k => { try { const a = await ask(k.url + "/api/complaint/" + k.ticket); return el("p", {}, el("b", {}, k.name + ": "), a.answer || "has not answered yet"); } catch { return el("p", {}, el("b", {}, k.name + ": "), "cannot be asked now"); } }));
  if (page === S.page) $("#answers").replaceChildren(...(lines.length ? [el("p", {}, "Your complaint:"), ...lines] : []));
}
$("#save").onclick = async () => {
  let text = "<!doctype html>\n" + document.documentElement.outerHTML;
  try { if (location.protocol.startsWith("http")) text = await (await fetch(location.pathname)).text(); } catch {}
  text = text.replace("const FACTS = {", () => 'const FACTS = {"page": "' + S.page + '", ');
  el("a", {href: URL.createObjectURL(new Blob([text], {type: "text/html"})), download: "door.html"}).click();
};

async function open() {
  const wanted = (/[0-9a-f]{64}/.exec(location.hash) || /[0-9a-f]{64}/.exec(location.pathname) || [])[0] || FACTS.page;
  let page = wanted;
  while (!page) {
    if (typeof practiceFirst === "function") page = await practiceFirst();
    if (!page) { await lookAtList(); page = (S.list.find(p => p.state === "awake") || S.list[0] || {}).page; }
    if (!page) { $("#tx").replaceChildren(el("h2", {}, "No page yet"), el("p", {}, "The hosts that answer keep nothing at the moment. You can set the first page free below.")); await new Promise(r => setTimeout(r, 3000)); }
  }
  if (page !== S.page) { say(""); Object.assign(S, {page, from: null, facts: null, all: {}, shown: null, feed: null, book: null, hosts: null, waiting: null}); $("#give").hidden = true; $("#fe").hidden = false; }
  await lookAll(); lookAtList(); drawAnswers();
}
addEventListener("hashchange", open);
async function loop() {
  let n = 0;
  await open();
  if (!$("#nm").value) $("#nm").value = short(rentNow() * 100);
  for (;;) {
    await new Promise(r => setTimeout(r, document.hidden ? 8000 : 1500));
    try { await lookAll(); if (++n % 4 === 0) lookAtList(); if (n % 8 === 0) drawAnswers(); } catch (e) { console.error(e); }
  }
}
setTimeout(loop);  // after whatever follows in this script
