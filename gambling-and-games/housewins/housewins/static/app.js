"use strict";
const main = document.getElementById("main"), PICO = 1e12;
const ORDER = [0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5, 24, 16, 33, 1,
  20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26];
const RED = new Set([1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36]);
const LAYERS = ["#c8321f", "#f3c44b", "#2f6b4f", "#e58a4e", "#3f5fa8", "#b9567a"];
const OUT = {
  red: ["Red", 1, (n) => RED.has(n)], black: ["Black", 1, (n) => n > 0 && !RED.has(n)],
  even: ["Even", 1, (n) => n > 0 && n % 2 === 0], odd: ["Odd", 1, (n) => n % 2 === 1],
  low: ["1 to 18", 1, (n) => n >= 1 && n <= 18], high: ["19 to 36", 1, (n) => n >= 19],
  dozen1: ["1st twelve", 2, (n) => n >= 1 && n <= 12], dozen2: ["2nd twelve", 2, (n) => n > 12 && n <= 24],
  dozen3: ["3rd twelve", 2, (n) => n > 24],
  column1: ["2 to 1", 2, (n) => n > 0 && n % 3 === 1], column2: ["2 to 1", 2, (n) => n > 0 && n % 3 === 2],
  column3: ["2 to 1", 2, (n) => n > 0 && n % 3 === 0],
};
let s = null, drawn = "", busy = false, game = "roulette", chip = 5, bets = {}, before = {}, stake = 10;
let news = "", hand = null, turned = 0, lastHit = null, slip = null, checked = {}, form = {}, seenEnd = null;

const esc = (t) => String(t).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const xmr = (p) => (p / PICO).toFixed(5).replace(/0+$/, "").replace(/\.$/, "");
const day = (iso) => new Date(iso + "T12:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const chips = (n) => n + (n === 1 ? " chip" : " chips");
const val = (id, or = "") => form[id] ?? or;
const plus = (days) => { const d = new Date((s ? s.today : new Date().toISOString().slice(0, 10)) + "T12:00");
  d.setDate(d.getDate() + days); return d.toISOString().slice(0, 10); };
const jarOf = (id) => s.jars.find((j) => j.id === id);
const now = () => s.nights.find((n) => n.state === "waiting" || n.state === "playing");

let sayTimer;
function say(text) {
  document.getElementById("say").textContent = text;
  clearTimeout(sayTimer);
  sayTimer = setTimeout(() => { document.getElementById("say").textContent = ""; }, 3000 + text.length * 60);
}
async function call(name, body = {}) {
  const answer = await fetch("/api/" + name, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body) }).catch(() => null);
  if (!answer) throw new Error("The program is not running. Start it again with python3 start.py; nothing is lost.");
  const got = await answer.json();
  if (!answer.ok) throw new Error(got.error);
  return got;
}
async function load() {
  const answer = await fetch("/api/state").catch(() => null);
  if (!answer || !answer.ok) return say("The program is not running. Start it again with python3 start.py; nothing is lost.");
  s = await answer.json();
}

/* Pictures */
function jarPicture(jar) {
  const nights = s.nights.filter((n) => n.jar === jar.id && n.house > 0 && ["done", "sending"].includes(n.state));
  const parts = nights.map((n) => n.house * n.unit), sum = parts.reduce((a, b) => a + b, 0);
  const full = jar.state === "opened" ? 0 : 150 * sum / (sum + s.limits.amount * 1.2);
  let y = 232, layers = "";
  nights.forEach((n, i) => {
    const high = full * parts[i] / sum;
    y -= high;
    layers += `<rect x="22" y="${y.toFixed(1)}" width="156" height="${(high + 0.5).toFixed(1)}" fill="${LAYERS[i % 6]}"><title>${esc(day(n.day))}: ${xmr(parts[i])} XMR</title></rect>`;
  });
  const label = jar.name.length > 17 ? jar.name.slice(0, 16) + "…" : jar.name;
  const open = jar.state === "opened";
  return `<svg class="jar" viewBox="0 0 200 250" role="img" aria-label="Jar ${esc(jar.name)}, ${xmr(jar.saved)} XMR inside">
    <defs><clipPath id="c${jar.id}"><rect x="22" y="48" width="156" height="184" rx="24"/></clipPath></defs>
    <g transform="${open ? "translate(26 2) rotate(9 100 24)" : ""}"><rect x="42" y="12" width="116" height="26" rx="4" fill="#1d2440"/>
    <path d="M52 16v18M64 16v18M76 16v18M88 16v18M100 16v18M112 16v18M124 16v18M136 16v18M148 16v18" stroke="#fffaf0" stroke-opacity=".35" stroke-width="2"/></g>
    <rect x="22" y="48" width="156" height="184" rx="24" fill="#fff"/>
    <g clip-path="url(#c${jar.id})">${layers}</g>
    <path d="M50 38v10M150 38v10" stroke="#1d2440" stroke-width="3"/>
    <rect x="22" y="48" width="156" height="184" rx="24" fill="none" stroke="#1d2440" stroke-width="4"/>
    <path d="M36 74v96" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-opacity=".8"/>
    <rect x="34" y="104" width="132" height="54" fill="#fffaf0" stroke="#1d2440" stroke-width="2"/>
    <text x="100" y="128" text-anchor="middle" font-family="Young, serif" font-size="15" fill="#1d2440">${esc(label)}</text>
    <text x="100" y="147" text-anchor="middle" font-family="Fig, sans-serif" font-size="12" fill="#1d2440">${open ? "opened" : "opens " + esc(jar.date.split("-").reverse().join("."))}</text></svg>`;
}
function wheel() {
  const at = (r, a) => { const t = (a - 90) * Math.PI / 180; return (120 + r * Math.cos(t)).toFixed(2) + " " + (120 + r * Math.sin(t)).toFixed(2); };
  const step = 360 / 37;
  const parts = ORDER.map((n, i) => {
    const a = (i - 0.5) * step, b = (i + 0.5) * step;
    return `<path d="M${at(108, a)}A108 108 0 0 1 ${at(108, b)}L${at(70, b)}A70 70 0 0 0 ${at(70, a)}Z" fill="${n === 0 ? "#2f6b4f" : RED.has(n) ? "#c8321f" : "#1d2440"}" stroke="#fffaf0"/>
      <text transform="rotate(${i * step} 120 120)" x="120" y="27" text-anchor="middle" font-family="Fig" font-weight="700" font-size="11.5" fill="#fff">${n}</text>`;
  }).join("");
  return `<div class="wheel"><svg viewBox="0 0 240 240" aria-hidden="true"><circle cx="120" cy="120" r="117" fill="#f3c44b" stroke="#1d2440" stroke-width="3"/>
    <g class="turn" id="turn">${parts}<circle cx="120" cy="120" r="70" fill="#fffaf0" stroke="#1d2440" stroke-width="2"/>
    <path d="M120 74v92M74 120h92" stroke="#1d2440" stroke-width="5" stroke-linecap="round"/><circle cx="120" cy="120" r="15" fill="#f3c44b" stroke="#1d2440" stroke-width="3"/></g>
    <circle cx="120" cy="45" r="7" fill="#fff" stroke="#1d2440" stroke-width="2"/></svg></div>`;
}

/* Pages */
function welcome() {
  return `<section class="sheet"><h1>The house always wins.<br>So be the house.</h1>
    <p>Play roulette and blackjack at your own table. What you lose goes into a jar with your name on it. You can see
    into the jar whenever you like, but nobody can open it before the day on its label. Not even you.</p>
    <h3>What does an evening usually cost you?</h3>
    <div class="sum"><label for="cost">I lose about</label><input id="cost" type="number" min="0" inputmode="decimal" value="${esc(val("cost", 40))}">
      <label for="often">an evening,</label><input id="often" type="number" min="0" max="31" value="${esc(val("often", 2))}">
      <label for="until">times a month, until</label><input id="until" type="date" value="${esc(val("until", plus(182)))}"></div>
    <div class="result" id="result"></div>
    <div class="row"><button class="main" data-do="go" data-to="jars">Label a jar</button><a class="button" href="#help">How it works</a></div></section>
  <section class="half">
    <div class="sheet"><h3>You bring both piles</h3><p>Half of what you bring is in your hand, half is the house's pile. Win, and the house
      pays you. Lose, and you pay the house.</p></div>
    <div class="sheet"><h3>Afterwards both are yours</h3><p>Your hand goes back to your pocket tonight. The house's pile goes into the jar, for the
      day you chose.</p></div>
    <div class="sheet"><h3>What it is not</h3><p>It cannot make you richer: nobody else's money is on the table. If gambling has hurt you, this is
      still gambling's cousin. Leave it, and talk to a helpline in your country. For adults only.</p></div></section>`;
}
function calc() {
  const box = document.getElementById("result");
  if (!box) return;
  const cost = Number(document.getElementById("cost").value), often = Number(document.getElementById("often").value);
  const until = document.getElementById("until").value, months = (new Date(until) - new Date(s.today)) / 2629800000;
  if (!(cost > 0 && often > 0 && months > 0)) { box.textContent = "Fill in the three fields with numbers above zero and a day to come."; return; }
  const all = Math.round(cost * often * months).toLocaleString("en-GB");
  box.innerHTML = `In a casino, that is <b>${all}</b> gone by ${esc(day(until))}. Lost at your own table, the same ${all} is in your jar that morning.`;
}
function jarForm() {
  return `<section class="sheet"><h2>Label a new jar</h2><p>One jar holds many evenings.</p>
    <label for="name">What is it for?</label><input id="name" maxlength="40" placeholder="A week in Lisbon" value="${esc(val("name"))}">
    <label for="date">When may it be opened?</label><input id="date" type="date" min="${plus(1)}" max="${plus(366)}" value="${esc(val("date", val("until", plus(182))))}">
    <p class="small">Choose with care: the day cannot be moved, by anyone.</p>
    <label class="tick"><input type="checkbox" id="friend" ${val("friend", true) ? "checked" : ""}><span>Give a friend a slip for emergencies. With the slip, and only
      together with you, the jar opens sooner. Without a slip there is no way at all.</span></label>
    <div class="row"><button class="main" data-do="jar">Close the lid</button></div></section>`;
}
function jarSheet(jar) {
  if (slip && slip.id === jar.id || !jar.paper) return paperSheet(jar);
  let text;
  if (jar.state === "opened") text = `<p>Opened${jar.early ? " early, with the slip" : ""}. <b>${xmr(jar.paid)} XMR</b> went to your own wallet.</p>${jar.due ? `<button data-do="open" data-id="${jar.id}">Look for late coins</button>` : ""}`;
  else if (jar.due) text = `<p><b>The day has come.</b> ${xmr(jar.saved)} XMR are waiting for you.</p>
    <button class="main" data-do="open" data-id="${jar.id}">Open the jar</button>`;
  else text = `<p><b>${xmr(jar.saved)} XMR</b> inside. Opens in ${jar.days} ${jar.days === 1 ? "day" : "days"}, on ${esc(day(jar.date))}.</p>
    ${s.practice && s.clock === "practice" ? `<button data-do="jump" data-to="${jar.id}">Practice: jump to that day</button>` : ""}
    ${jar.friend ? `<details><summary>Emergency: open it with the slip</summary><label for="slip${jar.id}">The 64 letters and digits on your friend's slip</label>
      <input id="slip${jar.id}" autocomplete="off" value="${esc(val("slip" + jar.id))}"><div class="row"><button data-do="early" data-id="${jar.id}">Open it today</button></div></details>` : ""}`;
  return `<section class="sheet"><div class="half"><div class="jarbox">${jarPicture(jar)}</div><div><h2>${esc(jar.name)}</h2>${text}
    <details><summary>Look into it from anywhere</summary><p>This address and this key show the jar in any Monero wallet, as a "view-only wallet". They cannot take
      anything out. Whoever has them sees what is inside.</p><p>Address<code class="block">${esc(jar.address)}</code></p><p>View key<code class="block">${esc(jar.view)}</code></p>
      <p>Restore height <code>${jar.height}</code></p><p>Anyone may also put coins in, by paying that address.</p></details>
    <a href="/paper/${jar.id}">Download the paper again</a></div></div></section>`;
}
function paperSheet(jar) {
  return `<section class="sheet"><h2>The lid of "${esc(jar.name)}" is closed</h2><p>${jar.friend || slip && slip.id === jar.id ? "Two things" : "One thing"} before the first evening:</p>
    <h3>1. Keep the paper</h3><p>If this computer breaks, the paper is what opens the jar on ${esc(day(jar.date))}. Put a copy somewhere else, such as a USB stick.</p>
    <a class="button" href="/paper/${jar.id}">Download the paper</a>
    ${slip && slip.id === jar.id ? `<br><br><h3>2. Hand over the slip</h3><p>Copy this and send it to somebody you trust, who would ask you why. It is shown only now. On its own it opens nothing.</p>
      <code class="block">${esc(slip.slip)}</code>` : jar.friend ? "<br><br><p>The friend's slip was shown when the jar was made and is not kept here.</p>" : ""}
    <div class="row"><button class="main" data-do="kept" data-id="${jar.id}">Done, both are safe</button></div></section>`.replace("both are safe", jar.friend ? "both are safe" : "it is safe");
}
function jarsPage() { return s.jars.map(jarSheet).reverse().join("") + (slip ? "" : jarForm()); }

function homeForm() {
  return `<section class="sheet"><h2>Where is your pocket?</h2><p>What is left in your hand goes home to your own Monero wallet. Copy an address from its page "Receive".</p>
    <label for="address">Your address</label><input id="address" autocomplete="off" value="${esc(val("address", s.home || ""))}">
    <div class="row"><button class="main" data-do="home">Keep it</button></div></section>`;
}
function startSheet() {
  const jars = s.jars.filter((j) => j.state === "locked" && !j.due && j.paper);
  if (!s.home) return homeForm();
  if (s.jars.some((j) => !j.paper) || slip) return s.jars.filter((j) => !j.paper || slip && slip.id === j.id).map(paperSheet).join("");
  if (!jars.length) return `<section class="sheet"><h2>No jar is waiting</h2><p>Label one, and the table is yours.</p><button class="main" data-do="go" data-to="jars">Label a jar</button></section>`;
  if (s.why_not) return `<section class="sheet"><h2>Not tonight</h2><p>${esc(s.why_not)}</p>${s.practice && s.clock === "practice" ? '<button data-do="jump" data-to="tomorrow">Practice: jump to tomorrow evening</button>' : ""}</section>`;
  const most = s.limits.amount / PICO, bring = Number(val("bring", most));
  return `<div class="two"><section class="sheet"><h2>Start an evening</h2>
    <label for="for">Which jar does the house save for?</label><select id="for">${jars.map((j) => `<option value="${j.id}" ${val("for") === j.id ? "selected" : ""}>${esc(j.name)}</option>`).join("")}</select>
    <label for="bring">How much do you bring? (XMR)</label><input id="bring" type="number" min="0.01" max="${most}" step="0.01" value="${esc(bring)}">
    <p class="small">Your own limit is ${most} XMR. Half becomes your 100 chips, half the house's 100. The most you can lose to the jar is all of it.
      The most you can win is all of it back.</p>
    <div class="row"><button class="main" data-do="night">Set the table</button></div></section>
    <aside class="sheet jarbox">${jarPicture(jars.find((j) => j.id === val("for")) || jars[0])}</aside></div>`;
}
function paySheet(n) {
  return `<section class="sheet"><h2>Put ${xmr(n.asked)} XMR on the table</h2><div class="pay"><img src="/qr/${esc(n.address)}.svg" alt="Address as a picture to scan"><div>
    <p>Pay from your own Monero wallet to this address. You can play as soon as it is on its way.</p><code class="block">${esc(n.address)}</code>
    ${s.practice ? `<div class="row"><button class="main" data-do="pay">Pay from the practice pocket (${xmr(s.pocket)} XMR)</button></div>` : ""}
    <button class="plain" data-do="cancel">Call the evening off</button></div></div></section>${cutSheet(n)}`;
}
function cutSheet(n) {
  return `<section class="sheet"><h3>Cut the cards</h3><p>Every result of tonight is already fixed by a secret number and a word from you. The promise below was made first, so the
    secret cannot change any more. Afterwards you can check all of it on the page Evenings.</p><p class="small">Promise <code>${esc(n.promise)}</code></p>
    <label for="word">Your word (you may leave it out)</label><input id="word" maxlength="60" value="${esc(val("word", n.word))}"><div class="row"><button data-do="cut">Cut</button>
    ${n.word ? `<span>Cut with "${esc(n.word)}".</span>` : ""}</div></section>`;
}
const odds = (spot) => OUT[spot] ? { pays: OUT[spot][1], wins: OUT[spot][2] } : { pays: 35, wins: (n) => n === Number(spot) };
function chances(put) {
  const list = Object.entries(put);
  let ahead = 0, best = 0;
  for (let n = 0; n < 37; n++) {
    let gain = 0;
    for (const [spot, chips] of list) { const o = odds(spot); gain += o.wins(n) ? chips * o.pays : -chips; }
    if (gain > 0) ahead++;
    best = Math.max(best, gain);
  }
  return { ahead, best, down: list.reduce((a, b) => a + b[1], 0) };
}
function outlook() {
  if (!Object.keys(bets).length) return "Choose a chip, then a place. A number pays 35 to 1, a twelve or a column 2 to 1, the rest 1 to 1. On average the house keeps 2.7 of 100 chips staked. The house is you.";
  const { ahead, best, down } = chances(bets);
  return `${chips(down)} down. Chance to come out ahead: ${ahead} in 37. Best case: plus ${best}.`;
}
function spot(id, text, cls) {
  const put = bets[id];
  return `<button class="spot ${cls}${lastHit !== null && String(lastHit) === id ? " hit" : ""}" id="p${id}" data-do="put" data-spot="${id}" ${busy ? "disabled" : ""} aria-label="${esc(OUT[id] ? (id.startsWith("column") ? "Column " + id[6] : text) : "Number " + id)}${put ? ", " + chips(put) : ""}">${text}${put ? `<i>${put}</i>` : ""}</button>`;
}
function roulette(n) {
  const nums = Array.from({ length: 36 }, (_, i) => spot(String(i + 1), i + 1, RED.has(i + 1) ? "r" : "b")).join("");
  const past = n.spins.slice(0, busy ? -1 : undefined);
  return `<div class="game"><div>${wheel()}<p class="news" id="news">${esc(news)}</p><div class="last" aria-label="Last numbers">${past.map((k) => `<span class="${k === 0 ? "z" : RED.has(k) ? "r" : ""}">${k}</span>`).join("")}</div></div>
    <div><div class="felt"><div class="numbers">${spot("0", "0", "zero")}${nums}${["column1", "column2", "column3"].map((c) => spot(c, "2:1", "")).join("")}</div>
    <div class="wide">${["dozen1", "dozen2", "dozen3"].map((c) => spot(c, OUT[c][0], "dozen")).join("")}${["low", "even", "red", "black", "odd", "high"].map((c) =>
      spot(c, OUT[c][0], "even " + (c === "red" ? "r" : c === "black" ? "b" : ""))).join("")}</div></div>
    <div class="row chips" role="group" aria-label="Chip">${[1, 2, 5, 10].map((c) => `<button class="chip" data-do="chip" data-n="${c}" aria-pressed="${chip === c}">${c}</button>`).join("")}</div>
    <p class="small"><br>${esc(outlook())}</p>
    <div class="row"><button class="main" data-do="spin" ${busy || !Object.keys(bets).length ? "disabled" : ""}>Spin</button>
    <button data-do="clear" ${busy || !Object.keys(bets).length ? "disabled" : ""}>Take back</button>
    ${Object.keys(before).length && !Object.keys(bets).length ? `<button data-do="again" ${busy ? "disabled" : ""}>Same again</button>` : ""}</div></div></div>`;
}
function card(c) {
  if (!c) return '<div class="card none"></div>';
  if (c === "back") return '<div class="card back" role="img" aria-label="Face down"></div>';
  const suit = { S: "♠", H: "♥", D: "♦", C: "♣" }[c.slice(-1)];
  return `<div class="card ${"HD".includes(c.slice(-1)) ? "red" : ""}"><span>${c.slice(0, -1)}</span><b>${suit}</b></div>`;
}
function blackjack(n) {
  const h = n.deal || hand;
  return `<div class="half"><div><h3>The house${h ? `, ${h.over ? h.against : "showing " + h.against}` : ""}</h3><div class="cards">${h ? h.dealer.map(card).join("") + (h.over ? "" : card("back")) : card() + card()}</div>
    <h3>You${h ? `, ${h.value}${h.soft && !h.over ? " with a soft ace" : ""}` : ""}</h3><div class="cards">${h ? h.player.map(card).join("") : card() + card()}</div></div>
    <div><p class="news">${esc(news)}</p>
    ${n.deal ? `<p>${chips(n.deal.stake)} on this hand.</p><div class="row"><button class="main" data-do="move" data-m="hit">Hit</button><button class="main" data-do="move" data-m="stand">Stand</button>
      <button data-do="move" data-m="double" ${n.deal.double ? "" : "disabled"}>Double</button></div>`
      : `<div class="row chips" role="group" aria-label="Stake">${[2, 6, 10, 20].map((c) => `<button class="chip" data-do="stake" data-n="${c}" aria-pressed="${stake === c}">${c}</button>`).join("")}</div>
      <div class="row"><button class="main" data-do="deal">Deal for ${chips(stake)}</button></div>`}
    <p class="small"><br>Closest to 21 wins. The house stands on 17. A blackjack pays 3 to 2. One fresh pack every hand, no splitting. Of 100 chips staked the house keeps about half a chip against careful play, more against careless.</p></div></div>`;
}
function tableSheet(n) {
  const jar = jarOf(n.jar);
  const show = busy && busy.hand !== undefined ? busy : n;
  return `<div class="two table"><section class="sheet"><div class="piles"><div class="pile"><span>In your hand</span><strong>${show.hand}</strong><span>${xmr(show.hand * n.unit)} XMR, goes to your pocket</span></div>
    <div class="pile house"><span>The house (also you)</span><strong>${show.house}</strong><span>${xmr(show.house * n.unit)} XMR, goes into the jar</span></div></div>
    <div class="bar" aria-hidden="true"><i id="share"></i></div>
    <div class="tabs"><button data-do="game" data-g="roulette" aria-pressed="${game === "roulette"}" ${n.deal || busy ? "disabled" : ""}>Roulette</button><button data-do="game" data-g="blackjack" aria-pressed="${game === "blackjack"}" ${busy ? "disabled" : ""}>Blackjack</button></div>
    ${game === "roulette" && !n.deal ? roulette(n) : blackjack(n)}</section>
    <aside class="sheet jarbox">${jarPicture(jar)}<p>${xmr(jar.saved)} XMR so far</p><p>The table closes in <b id="left"></b></p>
    <button data-do="close" ${n.deal || busy ? "disabled" : ""}>Close the table</button><p class="small"><br>One table a day. When it closes, it stays closed until tomorrow.</p></aside></div>
    ${n.count || n.deal ? "" : cutSheet(n)}`;
}
function endSheet(n) {
  const lost = n.house - 100, jar = jarOf(n.jar);
  const head = { house: "You broke the bank", hand: "The house has it all" }[n.ended] || (n.ended === "time" ? "Time. The table is closed" : "The table is closed");
  const line = lost > 0 ? `You lost ${chips(lost)}. In a casino that would be gone. Here it is on its way into "${esc(jar.name)}", with the 100 the house brought.`
    : lost < 0 ? `You won ${chips(-lost)} from the house. They go home with you, and "${esc(jar.name)}" gets ${n.house ? "the " + n.house + " that are left" : "nothing tonight"}.`
    : `You are even. "${esc(jar.name)}" gets the 100 chips of the house.`;
  const where = { closing: "The coins must rest on the network for about twenty minutes first" + (s.practice ? " (under a minute in practice)" : "") + ". The network's small fee comes off the larger pile. You can leave; keep the program running, or it finishes the next time you start it.",
    sending: "Both payments are on their way, as one.", done: "Both have arrived. The network's fee was " + xmr(n.fee || 0) + " XMR" + (s.practice ? "; on the practice network it is far higher than on the real one." : ".") }[n.state];
  return `<section class="sheet"><h2>${head}</h2><p>${line}</p><div class="piles"><div class="pile"><span>To your pocket</span><strong>${n.hand}</strong><span>${xmr(n.hand * n.unit)} XMR</span></div>
    <div class="pile house"><span>Into the jar</span><strong>${n.house}</strong><span>${xmr(n.house * n.unit)} XMR</span></div></div><p class="small"><br>${where}</p></section>`;
}
function tablePage() {
  if (!s.jars.length) return welcome();
  const n = now();
  if (n) return n.state === "waiting" ? paySheet(n) : tableSheet(n);
  const last = s.nights[s.nights.length - 1];
  const due = s.jars.filter((j) => j.due && j.state === "locked").map(jarSheet).join("");
  return due + (last && (last.day === s.today || last.state !== "done") ? endSheet(last) : "") + startSheet();
}
function eveningsPage() {
  const over = s.nights.filter((n) => ["closing", "sending", "done"].includes(n.state));
  if (!over.length) return '<section class="sheet"><h2>No evenings yet</h2><p>Every evening is written down here, with what a casino would have kept.</p></section>';
  const net = over.reduce((a, n) => a + (n.house - 100) * n.unit, 0);
  const saved = over.reduce((a, n) => a + n.house * n.unit, 0);
  return `<section class="sheet"><h2>${over.length} ${over.length === 1 ? "evening" : "evenings"}</h2><p>${net > 0 ? `At somebody else's table you would be <b>${xmr(net)} XMR</b> poorer for good.` : net < 0 ? `You are <b>${xmr(-net)} XMR</b> ahead of the house.` : "You and the house are even."}
    Into your jars went <b>${xmr(saved)} XMR</b>.</p><div class="scroll"><table><thead><tr><th>Evening</th><th>Jar</th><th>Hand</th><th>House</th><th>Fair?</th></tr></thead><tbody>
    ${[...over].reverse().map((n) => `<tr><td>${esc(day(n.day))}<br><span class="small">${n.count} rounds</span></td><td>${esc(jarOf(n.jar).name)}</td><td>${n.hand}</td><td>${n.house}</td><td>${checked[n.id] ? esc(checked[n.id]) : `<button data-do="check" data-id="${n.id}">Check</button>`}</td></tr>`).join("")}</tbody></table></div>
    <p class="small"><br>"Check" works out every round again from the secret number and your word. The full record opens at <code>/api/record/0</code> and onward, for checking with other tools.</p></section>`;
}
function limitsPage() {
  const l = s.limits, wait = Object.entries(s.loosen).map(([k, c]) => `<li>${{ amount: "Amount", evenings: "Evenings", minutes: "Minutes" }[k]} rises to ${k === "amount" ? xmr(c.to) + " XMR" : c.to} on ${esc(day(new Date(c.from * 1000).toISOString().slice(0, 10)))}.</li>`).join("");
  return `<section class="sheet"><h2>Your limits</h2><p>Lowering a limit counts at once. Raising one counts a week later, so the you of a bad evening cannot do it.</p>
    <label for="amount">Most I bring to an evening (XMR)</label><input id="amount" type="number" step="0.01" min="0.01" max="100" value="${esc(val("amount", l.amount / PICO))}">
    <label for="evenings">Evenings in seven days</label><input id="evenings" type="number" min="1" max="7" value="${esc(val("evenings", l.evenings))}">
    <label for="minutes">Minutes until the table closes by itself</label><input id="minutes" type="number" min="10" max="180" value="${esc(val("minutes", l.minutes))}">
    ${wait ? "<br><br><ul>" + wait + "</ul>" : ""}<div class="row"><button class="main" data-do="limits">Keep these</button></div></section>` + (s.practice ? "" : homeForm());
}
function helpPage() {
  return `<section class="sheet"><h2>How it works</h2><ol><li>Label a jar: what for, and the day it opens.</li><li>Bring some coins. Half is your hand, half is the house's pile.</li>
    <li>Play until you have had enough, a pile is empty or the time is up.</li><li>Your hand goes home. The house's pile goes into the jar.</li><li>On the day, open the jar.</li></ol></section>
  <section class="sheet"><h2>Questions</h2>
    <details><summary>What are these coins?</summary><p>Monero (XMR) is digital cash: you hold it yourself, in a program on your phone or computer, without a bank. ${s.practice ? "The coins here are practice coins on a private network. They are worth nothing." : "This table uses Monero's public test network, whose coins are worth nothing."}</p></details>
    <details><summary>Why not just a savings account?</summary><p>A bank can lock your money, but it will not sit in a game at your kitchen table, and an app that held it for you would be a stranger with your savings.
      Here nobody holds it. And no bank statement shows an evening of roulette, because no bank is part of it.</p></details>
    <details><summary>Why can nobody open the jar early?</summary><p>A Monero wallet has two keys: one to look, one to spend. The program makes a wallet for the jar, keeps the key to look, and locks the key to spend with a date.
      It is locked against a public clock run by about twenty organisations, called drand, which publishes a new signature every three seconds. The signature of your day is what opens the lock, and it does not exist before.
      ${s.clock === "practice" ? "In practice the clock is one inside this program, so that you can jump." : ""}</p></details>
    <details><summary>What can go wrong?</summary><p>If you lose this computer and the paper, the jar is lost. If the public clock stopped for ever, only the friend's slip would open it. The price of Monero moves: the jar keeps coins, not their value.
      And until the table closes, the coins lie on the table of your own computer: somebody who knows computers could take them back before they reach the jar.</p></details>
    <details><summary>Can I win more than I bring?</summary><p>No. The house's pile is yours too. The best evening brings everything home, the worst puts everything into the jar.</p></details>
    <details><summary>Is this gambling?</summary><p>The games are the same, and so is the pull. Nobody can win your money, but if you have trouble stopping, do not start here. Helplines are free and discreet; search for "gambling helpline" and your country.</p></details></section>`;
}

/* Drawing */
const PAGES = { table: tablePage, jars: jarsPage, evenings: eveningsPage, limits: limitsPage, help: helpPage };
const page = () => PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "table";
function draw() {
  if (!s) return;
  const html = PAGES[page()]();
  if (html !== drawn) {
    const focus = document.activeElement, key = focus && main.contains(focus) && (focus.id ? "#" + CSS.escape(focus.id)
      : focus.dataset.do ? `[data-do="${focus.dataset.do}"]` + ["n", "g", "m", "id"].filter((k) => focus.dataset[k]).map((k) => `[data-${k}="${focus.dataset[k]}"]`).join("") : null);
    const open = [...main.querySelectorAll("details[open] summary")].map((e) => e.textContent);
    main.innerHTML = drawn = html;
    main.querySelectorAll("details").forEach((d) => { d.open = open.includes(d.firstElementChild.textContent); });
    if (key) main.querySelector(key)?.focus({ preventScroll: true });
    calc();
  }
  const turn = document.getElementById("turn");
  if (turn && !busy) { turn.classList.remove("go"); turn.style.transform = `rotate(${turned}deg)`; }
  const n = now(), share = document.getElementById("share");
  if (share && n) share.style.width = (busy && busy.hand !== undefined ? busy : n).hand / 2 + "%";
  clock();
  document.querySelectorAll("nav a").forEach((a) => { if (a.hash.slice(1) === page()) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  const bar = document.getElementById("practice");
  bar.hidden = !s.practice && !s.trouble;
  bar.textContent = s.trouble ? "The money part is not answering just now. Nothing is lost; it tries again by itself." :
    `Practice: these coins are worth nothing. Today is ${day(s.today)}. In your practice pocket: ${xmr(s.pocket)} XMR.`;
}
function clock() {
  const n = now(), left = document.getElementById("left");
  if (n && left) left.textContent = Math.floor(n.left / 60) + ":" + String(n.left % 60).padStart(2, "0");
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const HOW = { "push": "Even. Your chips come back.", "blackjack": "Blackjack!", "house blackjack": "The house has blackjack.", "bust": "Over 21.", "house bust": "The house went over 21.", "win": "You win.", "lose": "The house wins." };
function tell(h) {
  hand = h.over ? h : null;
  news = !h.over ? "" : HOW[h.how] + (h.gain > 0 ? ` ${chips(h.gain)} to you.` : h.gain < 0 ? ` ${chips(-h.gain)} to the jar's side.` : "");
}
const ACTIONS = {
  go: (d) => { location.hash = d.to; },
  jar: async () => {
    const get = (id) => document.getElementById(id);
    say("Closing the lid. This takes some ten seconds.");
    const made = await call("jar", { name: get("name").value, date: get("date").value, friend: get("friend").checked });
    slip = made.slip ? made : null; form = {};
    say(""); scrollTo(0, 0);
  },
  kept: async (d) => { await call("paper", { id: d.id }); slip = null; location.hash = "table"; },
  open: async (d) => { say("Opening. This takes some ten seconds."); await call("open", { id: d.id }); say("The jar is open. Whatever was in it is on its way to your own wallet."); },
  early: async (d) => { say("Trying the slip."); await call("open", { id: d.id, slip: document.getElementById("slip" + d.id).value }); say("The jar is open. The coins are on their way to your own wallet."); },
  jump: async (d) => { await call("jump", { to: d.to }); form = {}; },
  home: async () => { await call("home", { address: document.getElementById("address").value }); form = {}; say("Kept."); },
  night: async () => {
    const get = (id) => document.getElementById(id);
    await call("night", { jar: get("for").value, amount: Math.round(Number(get("bring").value) * 1e8) * 1e4 });
    bets = {}; before = {}; news = ""; hand = null; lastHit = null; form = {}; scrollTo(0, 0);
  },
  pay: async () => { say("Paying."); await call("pay"); say("Paid. The table is ready in a moment."); },
  cancel: () => call("cancel"),
  cut: async () => { await call("cut", { word: document.getElementById("word").value }); say("Cut."); },
  game: (d) => { game = d.g; news = ""; hand = null; },
  chip: (d) => { chip = Number(d.n); },
  stake: (d) => { stake = Number(d.n); },
  put: (d) => {
    const more = { ...bets, [d.spot]: (bets[d.spot] || 0) + chip }, n = now(), { best, down } = chances(more);
    if (down > n.hand) throw new Error(`You hold ${chips(n.hand)}. That is one stake too many.`);
    if (best > n.house) throw new Error(`If that wins, the house owes you ${best} chips and has ${n.house}. Use a smaller chip here.`);
    bets = more; news = ""; lastHit = null;
  },
  clear: () => { bets = {}; },
  again: () => {
    const n = now(), { best, down } = chances(before);
    if (down > n.hand || best > n.house) throw new Error("The piles no longer cover the same bet. Choose a smaller one.");
    bets = { ...before }; news = ""; lastHit = null;
  },
  spin: async () => {
    const n = now(), old = { hand: n.hand, house: n.house }, got = await call("spin", { bets });
    busy = old; news = "The wheel turns."; lastHit = null; draw();
    const target = -ORDER.indexOf(got.number) * 360 / 37, at = ((turned % 360) + 360) % 360;
    turned += 360 * 4 + (((target - at) % 360) + 360) % 360;
    const turn = document.getElementById("turn");
    turn.closest(".wheel").scrollIntoView({ block: "nearest", behavior: "smooth" });
    turn.getBoundingClientRect(); turn.classList.add("go"); turn.style.transform = `rotate(${turned}deg)`;
    await wait(matchMedia("(prefers-reduced-motion: reduce)").matches ? 200 : 3500);
    news = `${got.number}${got.number ? RED.has(got.number) ? ", red" : ", black" : ""}. ` + (got.gain > 0 ? `The house pays you ${chips(got.gain)}.` : got.gain < 0 ? `${chips(-got.gain)} to the jar's side.` : "Even.");
    before = bets; bets = {}; lastHit = got.number; busy = false;
  },
  deal: async () => tell(await call("deal", { stake })),
  move: async (d) => tell(await call("move", { move: d.m })),
  close: async () => { await call("close"); scrollTo(0, 0); },
  limits: async () => {
    const num = (id) => Number(document.getElementById(id).value);
    await call("limits", { amount: Math.round(num("amount") * 1e8) * 1e4, evenings: num("evenings"), minutes: num("minutes") });
    form = {}; say("Kept. What you raised counts in a week.");
  },
  check: async (d) => {
    const got = await (await fetch("/api/record/" + d.id)).json();
    checked[d.id] = got.wrong.length ? "No: " + got.wrong.join(" ") : `Yes. All ${got.record.rounds.length} rounds follow from the promise.`;
  },
};
const LOCAL = new Set(["go", "game", "chip", "stake", "put", "clear", "again"]);
let acting = false;
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-do]");
  if (!button) return;
  // What only changes the page never waits, or quick fingers would lose chips.
  if (LOCAL.has(button.dataset.do)) {
    if (busy) return;
    say("");
    try { ACTIONS[button.dataset.do](button.dataset); } catch (error) { say(error.message); }
    return draw();
  }
  if (acting) return;
  acting = true;
  try { await ACTIONS[button.dataset.do](button.dataset); }
  catch (error) { busy = false; say(error.message); }
  try { await load(); draw(); } finally { acting = false; }
});
main.addEventListener("input", (event) => {
  const field = event.target;
  form[field.id] = field.type === "checkbox" ? field.checked : field.value;
  if (["cost", "often", "until"].includes(field.id)) calc();
  if (field.id === "for") draw();
});
addEventListener("hashchange", () => { drawn = ""; draw(); scrollTo(0, 0); });
setInterval(async () => { if (!acting && !document.hidden) { await load(); if (!acting) draw(); } }, 2000);
setInterval(() => { const n = s && now(); if (n && n.left > 0) { n.left--; clock(); } }, 1000);
load().then(draw);
