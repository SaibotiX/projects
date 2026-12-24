// The interface: one page, driven by the state the table sends.

import * as hand from "./hand.js";
import { addressText, coins, received, secretText } from "./coins.js";
import { limits } from "./limits.js";
import { candle, fist, markName, markPicture, purse, tableWords } from "./pictures.js";

const $ = id => document.getElementById(id);
const COIN = 10 ** 12;
const safe = text => String(text).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const plural = n => `${n} coin${n === "1" ? "" : "s"}`;

let seat = JSON.parse(sessionStorage.getItem("seat") ?? "null"); // this tab's chair and its secrets
let table = null, stream = null, record = [], checks = [], asked = 0, reading = Promise.resolve(), deadline = null, span = 1, mine = null;
let openPocket = false;

const keepSeat = () => sessionStorage.setItem("seat", JSON.stringify(seat));
const secret = () => BigInt("0x" + seat.secret);

async function ask(path, body) {
  let answer;
  try {
    answer = await fetch(path, body && {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("The house does not answer. Is the program still running?");
  }
  const said = await answer.json();
  if (!answer.ok) throw new Error(said.error);
  return said;
}
async function act(what, more = {}) {
  try {
    await ask(`/api/tables/${seat.code}/do`, { token: seat.token, act: what, ...more });
  } catch (error) {
    $("whisper").textContent = error.message;
  }
}

// Coming in.

function odds(stake, players) {
  const purseSize = stake * players / 5, others = (stake * players - purseSize) / players;
  const n = value => plural(coins(Math.round(value * COIN)));
  return `<table><caption>If you stake ${plural(String(stake))} and ${players} sit at the table</caption>
    <tr><td>Nobody ever steals</td><td>you get ${n(stake)}</td></tr>
    <tr><td>You take one purse and get away</td><td>${n(purseSize + others)}</td></tr>
    <tr><td>Someone else takes one and gets away</td><td>${n(others)}</td></tr>
    <tr><td>You are caught</td><td>0 coins</td></tr>
    <tr><td>The house takes</td><td>nothing</td></tr></table>
    <p class="small">You can lose your whole stake, never more. In 150 trial suppers of five computer guests, a
    purse was stolen in 37 of 100 rounds, and 42 of 100 stolen purses came back.</p>`;
}
const chosenStake = () => Number(document.querySelector("[name=stake]:checked").value);
function showOdds() { $("odds").innerHTML = odds(chosenStake(), 5); }

async function takeSeat(name, stake, path, more) {
  const refusal = limits.refusal(stake);
  if (refusal) throw new Error(refusal);
  const own = hand.newKey(), share = hand.newAddress();
  const given = await ask(path, {
    name, key: hand.hex(hand.publicKey(own)), address: hand.hex(share.address), ...more,
  });
  localStorage.setItem("name", name);
  seat = { ...given, stake, name, secret: own.toString(16), share: share.spend.toString(16), takes: {}, slips: {},
    choice: null, counted: false, paid: null };
  keepSeat();
  record = []; checks = []; asked = 0;
  location.hash = given.code;
  watch(given.code);
}
$("lay").addEventListener("submit", async event => {
  event.preventDefault();
  const alone = event.submitter?.value !== "friends";
  $("door-error").textContent = "";
  try {
    await takeSeat($("name").value, chosenStake(), "/api/tables", { stake: chosenStake(), ...(alone && { guests: 4, start: true }) });
  } catch (error) { $("door-error").textContent = error.message; }
});
$("sit").addEventListener("submit", async event => {
  event.preventDefault();
  $("sit-error").textContent = "";
  try {
    await takeSeat($("sit-name").value, table.stake, `/api/tables/${table.code}/sit`, {});
  } catch (error) { $("sit-error").textContent = error.message; }
});
$("join").addEventListener("submit", event => {
  event.preventDefault();
  location.hash = $("code").value.trim().toUpperCase();
});
document.querySelectorAll("[name=stake]").forEach(radio => radio.addEventListener("change", showOdds));

function show(place) {
  for (const id of ["door", "lobby", "supper"]) $(id).hidden = id !== place;
  document.body.className = place;
  if (place !== "supper") $("dark").hidden = true;
}
function toDoor(message = "") {
  stream?.close();
  stream = table = null;
  history.replaceState(null, "", location.pathname);
  $("name").value ||= localStorage.getItem("name") ?? "";
  $("door-error").textContent = message;
  showOdds();
  show("door");
}
function watch(code) {
  stream?.close();
  stream = new EventSource(`/api/tables/${code}/events`);
  stream.onmessage = event => arrived(JSON.parse(event.data));
  stream.onerror = () => {
    if (stream?.readyState === EventSource.CLOSED) toDoor("That table does not exist any more. Lay a new one, or check the code.");
  };
}
function enter() {
  const code = location.hash.slice(1).toUpperCase();
  if (!code) return toDoor();
  if (!/^[A-Z]{5}$/.test(code)) return toDoor("A table code has five letters.");
  if (table?.code === code) return;
  if (seat && seat.code !== code) seat = null;
  record = []; checks = []; asked = 0; table = null;
  watch(code);
}
window.addEventListener("hashchange", enter);

// What the table says.

function arrived(view) {
  const before = table;
  table = view;
  mine = seat && seat.code === view.code ? seat.seat : null;
  if (view.phase === "lobby" && mine !== null) {
    mine = view.seats.findIndex(s => s.key === hand.hex(hand.publicKey(secret())));
    if (mine < 0) { seat = null; sessionStorage.removeItem("seat"); return toDoor("The host cleared your chair."); }
    seat.seat = mine;
  }
  if (view.trouble) { stream.close(); }
  if (view.phase === "lobby") { drawLobby(); return show("lobby"); }
  if (mine === null) return toDoor("That supper has already begun. Ask for the code of the next one.");
  const turned = !before || before.phase !== view.phase || before.round !== view.round || before.attempt !== view.attempt;
  if (turned) {
    span = view.left || 1;
    if (view.phase === "dark") sound("puff");
    if (before && view.phase === "talk") sound("gone");
  }
  deadline = view.left === null ? null : performance.now() + view.left * 1000;
  show("supper");
  play(turned);
  draw(turned);
  if (view.lit && (view.lit > asked || turned)) readRecord();
}

/** The part of the game this browser plays by itself. It must look the same whatever its owner did. */
function play(turned) {
  const { phase, round, attempt } = table;
  if (phase === "dark" && seat.choice?.round !== round) {
    seat.choice = null;
    keepSeat();
  }
  if (phase === "sealing" && table.ring.includes(mine)) {
    const name = `${round}.${attempt}`;
    if (!seat.slips[name]) {
      const choice = seat.choice ?? (seat.choice = { round, take: false, note: "" });
      const ring = table.ring.map(i => hand.bytes(table.seats[i].key));
      const context = hand.roundContext(hand.bytes(table.evening), round, attempt, ring);
      const fresh = hand.newAddress(); // made either way, so that both choices take equally long
      if (choice.take) seat.takes[round] = { spend: fresh.spend.toString(16) };
      const slip = hand.writeSlip(secret(), ring, context, choice.take ? fresh.address : null, choice.note);
      const salt = hand.random(32);
      seat.slips = { [name]: { slip: hand.hex(slip), salt: hand.hex(salt), seal: hand.hex(hand.seal(slip, salt)) } };
      keepSeat();
    }
    if (turned) act("seal", { attempt, seal: seat.slips[name].seal });
  }
  if (phase === "opening" && turned && table.ring.includes(mine)) {
    const made = seat.slips[`${round}.${attempt}`];
    if (made) act("slip", { attempt, slip: made.slip, salt: made.salt });
  }
  if (phase === "search" && turned && table.searched === mine) {
    const proof = hand.showMark(secret(), hand.bytes(table.evening), round);
    setTimeout(() => act("show", { proof: hand.hex(proof) }), 1800);
  }
  if (phase === "over" && !seat.counted) settle();
}

/** Every browser reads the slips again instead of believing the server. One read waits for the other,
 *  so that what is asked follows from the table alone and not from how fast answers come. */
function readRecord() {
  const { code, lit } = table;
  asked = lit;
  reading = reading.then(async () => {
    if (table?.code !== code) return;
    const from = Math.max(0, record.length - 1);
    const fresh = await ask(`/api/tables/${code}/record?from=${from}`).catch(() => []);
    if (table?.code !== code) return;
    record.splice(from, fresh.length, ...fresh);
    for (const [i, entry] of fresh.entries()) checks[from + i] = check(entry);
    asked = Math.min(asked, record.length); // after a failed read the next news asks again
    draw(false);
  }).catch(console.error);
}
function check(entry) {
  const evening = hand.bytes(table.evening);
  const same = hand.hex(hand.eveningContext(table.code, table.stake, table.seats)) === table.evening;
  const ring = entry.ring.map(i => hand.bytes(table.seats[i].key));
  const slips = entry.slips.map(hand.bytes);
  const sealed = slips.every((slip, i) => hand.hex(hand.seal(slip, hand.bytes(entry.salts[i]))) === entry.seals[i]);
  const own = seat.slips[`${entry.round}.${entry.attempt}`], at = entry.ring.indexOf(mine);
  const unchanged = !own || at < 0 || own.slip === entry.slips[at];
  const found = hand.readSlips(slips, ring, hand.roundContext(evening, entry.round, entry.attempt, ring));
  const read = found.what === entry.what && found.mark === entry.mark && found.note === entry.note;
  let searched = true;
  if (entry.search) {
    const { seat: who, proof } = entry.search;
    searched = hand.shownMark(hand.bytes(proof), hand.bytes(table.seats[who].key), evening, entry.round) === table.seats[who].mark;
  }
  return same && sealed && unchanged && read && searched;
}

/** After supper: find our own coins in the one payment, without asking anybody. */
function settle() {
  const payment = table.payment, got = [];
  const share = received(payment, BigInt("0x" + seat.share));
  if (share) got.push({ what: "your share", amount: String(share), spend: seat.share });
  for (const [round, take] of Object.entries(seat.takes)) {
    const amount = received(payment, BigInt("0x" + take.spend));
    if (amount) got.push({ what: `the purse of round ${round}`, amount: String(amount), spend: take.spend });
  }
  seat.paid = got;
  seat.counted = true;
  keepSeat();
  const total = got.reduce((sum, coin) => sum + BigInt(coin.amount), 0n);
  const pocket = JSON.parse(localStorage.getItem("pocket") ?? "[]");
  pocket.unshift({ day: new Date().toISOString().slice(0, 10), name: seat.name, code: table.code, stake: table.stake, got });
  localStorage.setItem("pocket", JSON.stringify(pocket.slice(0, 100)));
  limits.finished(table.stake, Number(total) / COIN);
}

// Drawing.

function drawLobby() {
  const host = mine === 0;
  $("lobby-code").textContent = table.code;
  $("chairs").innerHTML = table.seats.map((s, i) => `<li>${safe(s.name)}${s.computer ? ' <span class="tag">computer</span>' : ""}${i === mine ? " (you)" : ""}${i === 0 ? " · host" : ""}
    ${host && i ? `<button class="link" data-remove="${i}" aria-label="Clear the chair of ${safe(s.name)}">Clear chair</button>` : ""}</li>`).join("");
  $("lobby-stake").innerHTML = odds(table.stake, Math.max(3, table.seats.length))
    + (table.seats.some(s => !s.computer && s !== table.seats[0]) ? `<p>Table words, once everyone sits: <strong>${tableWords(table)}</strong>.<br><span class="small">Read them to each other. They must be the same for all.</span></p>` : "");
  $("sit").hidden = mine !== null;
  if (mine === null) $("sit-name").value ||= localStorage.getItem("name") ?? "";
  $("add-guest").hidden = $("start").hidden = !host;
  $("add-guest").disabled = table.seats.length >= 8;
  $("start").disabled = table.seats.length < 3;
  $("lobby-leave").hidden = mine === null;
  $("lobby-wait").textContent = host
    ? (table.seats.length < 3 ? "A secret needs at least three at the table." : "")
    : mine === null ? "" : "Waiting for the host to light the candle.";
}
$("chairs").addEventListener("click", event => {
  const number = event.target.dataset.remove;
  if (number) act("remove", { seat: Number(number) });
});
$("add-guest").addEventListener("click", () => act("guest"));
$("start").addEventListener("click", () => act("start"));
$("lobby-leave").addEventListener("click", leave);
$("leave").addEventListener("click", leave);
$("copy").addEventListener("click", async () => {
  const link = `${location.origin}/#${table.code}`;
  try { await navigator.clipboard.writeText(link); $("copied").textContent = "Copied."; }
  catch { $("copied").textContent = link; }
});
async function leave() {
  if (table && !["lobby", "over"].includes(table.phase)
    && !confirm("Leave the supper? Your stake stays on the table. You get your share only if this tab stays open until the end.")) return;
  await act("leave");
  seat = null;
  sessionStorage.removeItem("seat");
  toDoor();
}

function draw(turned) {
  $("course").innerHTML = Array.from({ length: table.rounds }, (_, i) =>
    `<i class="${i + 1 < table.round || table.phase === "over" ? "past" : i + 1 === table.round ? "present" : ""}"></i>`).join("")
    + `<span>${["settling", "over"].includes(table.phase) ? "After supper" : `Round ${table.round} of ${table.rounds}`}</span>`;
  drawPlates();
  drawMiddle();
  drawDark(turned);
  drawNow(turned);
  drawMarks();
  drawTalk();
  $("after").hidden = table.phase !== "over";
  $("supper").classList.toggle("ended", table.phase === "over");
  if (table.phase === "over") drawAfter();
}

function drawPlates() {
  const count = table.seats.length, voting = table.phase === "talk";
  const focused = document.activeElement?.dataset?.seat;
  $("plates").innerHTML = table.seats.map((s, i) => {
    const angle = Math.PI / 2 + (i - mine) * 2 * Math.PI / count; // you sit at the near side
    const votes = voting ? table.seats.map((from, j) => from.vote === i ? j : -1).filter(j => j >= 0) : [];
    const canPoint = voting && i !== mine && !s.mark;
    const tag = canPoint ? "button" : "div";
    const state = s.caught ? "caught" : s.mark ? "clean" : "";
    const words = [s.caught ? "thief" : s.mark ? "clean" : "", s.present ? "" : "left"].filter(Boolean).join(", ");
    return `<${tag} class="seat ${state} ${table.searched === i ? "searched" : ""} ${s.present ? "" : "away"} ${voting && table.seats[mine].vote === i ? "aimed" : ""}"
      style="--x:${Math.cos(angle).toFixed(3)};--y:${Math.sin(angle).toFixed(3)}" ${canPoint ? `data-seat="${i}" aria-label="Point at ${safe(s.name)}, ${votes.length} pointing so far"` : ""}>
      <span class="plate">${s.mark ? markPicture(s.mark) : ""}${votes.length ? `<span class="votes">${fist}${votes.length}</span>` : ""}</span>
      <span class="card">${safe(s.name)}${i === mine ? " (you)" : ""}${words ? `<small>${words}</small>` : s.computer ? "<small>computer</small>" : ""}</span></${tag}>`;
  }).join("");
  if (focused !== undefined) document.querySelector(`[data-seat="${focused}"]`)?.focus();
}
$("plates").addEventListener("click", event => {
  const number = event.target.closest("[data-seat]")?.dataset.seat;
  if (number) act("point", { seat: Number(number) });
});

function drawMiddle() {
  const dark = ["dark", "sealing", "opening"].includes(table.phase);
  $("middle").innerHTML = `<div class="candle">${candle(!dark)}</div>
    <div class="purse ${table.purse ? "" : "gone"}">${purse}<b>${table.purse ? coins(table.purse) : "gone"}</b></div>
    <div class="pot">Common pot <b>${coins(table.pot)}</b></div>`;
  if (!table.purse && record.at(-1)?.what !== "theft") $("middle").querySelector(".purse").hidden = true;
}

function drawDark(turned) {
  const dark = ["dark", "sealing", "opening"].includes(table.phase);
  const wasDark = !$("dark").hidden;
  $("dark").hidden = !dark || Boolean(table.trouble);
  if (!dark) return;
  const chosen = seat.choice?.round === table.round || table.phase !== "dark";
  if (!wasDark) $("note").value = "";
  $("dark-text").textContent = `Round ${table.round}. The purse holds ${plural(coins(table.purse))}. ${table.seats.filter(s => !s.computer).length > 2 ? "Nobody can see your hands, and this game cannot either." : "Nobody at the table can see your hands."}`;
  if (table.seats[mine].mark) $("dark-text").textContent += " But everyone knows your mark: if you take it, they will know it was you.";
  $("take").textContent = `Take the purse (${coins(table.purse)})`;
  $("dark-choice").hidden = chosen;
  $("dark-wait").textContent = chosen ? "You have decided. Wait for the light." : "Do nothing, and you keep still.";
  if (!wasDark && !chosen) $("dark-title").focus?.();
}
function decide(take) {
  if (table.phase !== "dark" || seat.choice) return;
  seat.choice = { round: table.round, take, note: $("note").value };
  keepSeat();
  act("choose");
  draw(false);
}
$("still").addEventListener("click", () => decide(false));
$("take").addEventListener("click", () => decide(true));

function drawNow(turned) {
  const { phase, seats, searched } = table, last = record.at(-1), current = last?.round === table.round ? last : null;
  const took = seat.choice?.round === table.round && seat.choice.take;
  let say = "", whisper = "", acts = "";
  if (table.trouble) {
    say = table.trouble;
    acts = '<button data-act="door">Back to the door</button>';
  } else if (phase === "talk") {
    const vote = seats[mine].vote;
    say = `${table.talk.findLast(line => line.kind === "theft").text} Who? Point at a plate.`;
    if (took) whisper = "Only you see this: it was you. You have it. Look innocent.";
    if (vote !== null) say = vote === -1 ? "You point at nobody. Waiting for the others." : `You point at ${seats[vote].name}. You can still change your mind.`;
    acts = `<button data-act="nobody" ${vote === -1 ? 'aria-pressed="true"' : ""}>Point at nobody</button>`;
  } else if (phase === "search") {
    say = searched === mine ? "They want to search you. Your browser shows your mark." : `${seats[searched].name} is being searched.`;
  } else if (phase === "calm") {
    say = table.talk.findLast(line => line.kind && line.kind !== "away" && line.kind !== "note" && line.kind !== "torn")?.text ?? "";
    if (took && current?.what === "clash") whisper = "Only you see this: one of those hands was yours.";
    if (took && current?.what === "theft" && !seats[mine].caught) whisper = "Only you see this: the purse of this round is in your pocket.";
    acts = `<button class="main" data-act="on">${table.round < table.rounds ? "Next round" : "Finish supper"}</button>`;
  } else if (phase === "settling") {
    say = "Supper is over. The coins are being paid out, all in one transaction.";
  } else if (phase === "over") {
    say = "Supper is over.";
  }
  if (turned || $("say-now").textContent !== say) $("say-now").textContent = say;
  if (turned || whisper) $("whisper").textContent = whisper;
  if ($("acts").dataset.html !== acts) { $("acts").innerHTML = acts; $("acts").dataset.html = acts; }
}
$("acts").addEventListener("click", event => {
  const what = event.target.dataset.act;
  if (what === "nobody") act("point", { seat: -1 });
  if (what === "on") { event.target.disabled = true; act("on"); }
  if (what === "door") { seat = null; sessionStorage.removeItem("seat"); toDoor(); }
});

function drawMarks() {
  $("marks").innerHTML = table.loot.length ? `<h2>Stolen purses</h2><ul>${table.loot.map(l => {
    const owner = table.seats.find(s => s.mark === l.mark);
    return `<li>${markPicture(l.mark)}<span>Round ${l.round}: <b>${coins(l.amount)}</b><br><small>mark "${markName(l.mark)}"${owner ? `, ${safe(owner.name)}` : ""}${l.returned ? ", brought back" : ""}</small></span></li>`;
  }).join("")}</ul>` : "";
}

let drawnTalk = "";
function drawTalk() {
  const html = table.talk.map(line => {
    if (line.kind === "note") return `<p class="note"><small>An unsigned note lay on the table:</small> ${safe(line.text)}</p>`;
    if (line.kind) return `<p class="event ${line.kind}">${safe(line.text)}</p>`;
    const name = table.seats[line.who].name, emote = line.text.match(/^\*(.+)\*$/);
    return emote ? `<p class="emote">${safe(name)} ${safe(emote[1])}.</p>` : `<p><b>${safe(name)}</b> ${safe(line.text)}</p>`;
  }).join("") || '<p class="emote">Say good evening while you can still trust each other.</p>';
  if (html === drawnTalk) return;
  drawnTalk = html;
  $("talk").innerHTML = html;
  $("talk").scrollTop = $("talk").scrollHeight;
}
$("speak").addEventListener("submit", event => {
  event.preventDefault();
  if ($("line").value.trim()) act("say", { text: $("line").value });
  $("line").value = "";
});

function drawAfter() {
  const away = table.loot.filter(l => !l.returned), total = (seat.paid ?? []).reduce((sum, c) => sum + Number(c.amount), 0);
  const unsolved = away.filter(l => !table.seats.some(s => s.mark === l.mark));
  const good = checks.length >= table.lit && checks.every(Boolean), bad = checks.includes(false);
  const known = table.seats[mine].mark;
  const html = `
    <h2>${unsolved.length ? `${unsolved.length === 1 ? "One purse was" : `${unsolved.length} purses were`} never found` : away.length ? "The thief has spoken" : "Nothing is missing"}</h2>
    <p>${unsolved.length ? "Someone at this table knows more. They may prove it now, or you may never find out."
      : away.length ? "The loot is gone all the same." : table.loot.length ? "Every stolen purse was brought back." : "Either you are honest people, or timid thieves."}</p>
    <ul class="shares">${table.seats.map(s => `<li><span>${safe(s.name)}</span><span>${s.caught ? "caught, no share" : `share ${coins(table.share)}`}</span></li>`).join("")}
      ${away.map(l => { const who = table.seats.find(s => s.mark === l.mark); return `<li class="lost"><span>Purse of round ${l.round}</span><span>${coins(l.amount)} to ${who ? safe(who.name) : "someone"}</span></li>`; }).join("")}</ul>
    <button data-after="peek" aria-expanded="${openPocket}">${openPocket ? "Close your pocket" : "Peek into your pocket"}</button>
    ${openPocket ? `<div class="peek">${seat.paid.length ? seat.paid.map(c => `<p>${coins(c.amount)} · ${c.what}</p>`).join("") : "<p>Empty.</p>"}
      <p><b>You staked ${table.stake} and take home ${coins(total)}.</b></p></div>` : ""}
    <div class="truth">${known ? "" : `<button data-after="prove">Prove what your hand did</button><p class="small">This shows everyone your mark, with proof, for good. Or say nothing.</p>`}</div>
    <p class="small ${bad ? "error" : ""}">${bad ? "Your browser could not confirm at least one round. Do not trust this table."
      : good ? `Your browser checked all ${table.lit} rounds itself, and looked for your coins in the payment without telling anyone.` : "Your browser is checking the rounds."}</p>
    <details><summary>The payment on the chain</summary><p class="small">${table.payment.outputs.length} sealed amounts in transaction <code>${table.payment.id}</code>, block ${table.payment.height}. Nobody can see which is whose or how much is in it.</p></details>
    <button class="main" data-after="again">Another supper</button>`;
  if ($("after").dataset.html !== html) { $("after").innerHTML = html; $("after").dataset.html = html; }
}
$("after").addEventListener("click", event => {
  const what = event.target.dataset.after;
  if (what === "peek") { openPocket = !openPocket; drawAfter(); }
  if (what === "prove" && confirm("Show everyone your mark? You cannot take this back.")) {
    act("show", { proof: hand.hex(hand.showMark(secret(), hand.bytes(table.evening), hand.CONFESSION)) });
  }
  if (what === "again") { openPocket = false; seat = null; sessionStorage.removeItem("seat"); toDoor(); }
});

// Dialogs.

function drawPocket() {
  const pocket = JSON.parse(localStorage.getItem("pocket") ?? "[]");
  $("pocket-list").innerHTML = (pocket.length ? "" : "<p>Empty so far. What you bring home from a supper appears here.</p>") + pocket.map(supper => {
    const total = supper.got.reduce((sum, c) => sum + Number(c.amount), 0);
    return `<details><summary>${supper.day}, as ${safe(supper.name)}: staked ${supper.stake}, brought home ${coins(total)}</summary>
      ${supper.got.map(c => { const spend = BigInt("0x" + c.spend); return `<p>${coins(c.amount)} · ${c.what}</p><p class="small">Address <code>${addressText(spend)}</code><br>Secret spend key <code>${secretText(spend)}</code></p>`; }).join("")}</details>`;
  }).join("") + (pocket.length ? '<p class="small">Each line is a Monero wallet of its own. With the secret key you could open it in a Monero wallet program connected to this private chain.</p>' : "");
}
document.addEventListener("click", event => {
  const open = event.target.dataset?.open;
  if (open) {
    if (open === "pocket") drawPocket();
    if (open === "limits") limits.draw($("limits-form"));
    $(open).showModal();
  }
  if (event.target.dataset?.close !== undefined) event.target.closest("dialog").close();
});

// Clock and sound.

setInterval(() => {
  const left = deadline === null ? 0 : Math.max(0, deadline - performance.now()) / 1000;
  $("clock").hidden = deadline === null;
  $("clock").firstElementChild.style.width = `${Math.min(100, 100 * left / span)}%`;
}, 250);

let loud = localStorage.getItem("sound") !== "off", audio = null;
function drawSound() {
  $("sound").textContent = loud ? "Sound on" : "Sound off";
  $("sound").setAttribute("aria-pressed", loud);
}
$("sound").addEventListener("click", () => {
  loud = !loud;
  localStorage.setItem("sound", loud ? "on" : "off");
  drawSound();
});
function sound(what) { // only things everybody at the table would hear
  if (!loud) return;
  audio ??= new AudioContext();
  const at = audio.currentTime, gain = audio.createGain();
  gain.connect(audio.destination);
  if (what === "puff") {
    const noise = audio.createBuffer(1, audio.sampleRate * 0.4, audio.sampleRate), data = noise.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    const source = audio.createBufferSource(), filter = audio.createBiquadFilter();
    source.buffer = noise;
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(1400, at);
    filter.frequency.exponentialRampToValueAtTime(150, at + 0.35);
    gain.gain.setValueAtTime(0.18, at);
    gain.gain.exponentialRampToValueAtTime(0.001, at + 0.38);
    source.connect(filter).connect(gain);
    source.start();
  } else {
    for (const [delay, pitch] of [[0, 196], [0.18, 147]]) {
      const tone = audio.createOscillator();
      tone.type = "triangle";
      tone.frequency.value = pitch;
      tone.connect(gain);
      tone.start(at + delay);
      tone.stop(at + delay + 0.3);
    }
    gain.gain.setValueAtTime(0.12, at);
    gain.gain.exponentialRampToValueAtTime(0.001, at + 0.6);
  }
}

drawSound();
enter();
