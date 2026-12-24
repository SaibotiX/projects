import { House } from "./house.js";
import { EVERYBODY, knows, slips, table, through } from "./knowing.js";
import { find, forget, houses, keep } from "./keys.js";
import { dayOf, h, INKS, line, list, timeOf } from "./sheet.js";

const $ = (id) => document.getElementById(id);
const PHONE = new URLSearchParams(location.search).has("phone"); // shown inside the practice page: nothing is kept
const HOLD = 5000, TICK = 3000, SHOWN = 400;
const BACK = 15 * 60_000; // for this long a line of one's own offers to be taken back

let me, id;
let view = null; // null: mine; EVERYBODY: safe to show; a seat: as that person has it
let about = null; // the news the next line belongs to
let atTable = new Set(), shown = null, all = false, money = null;
const waiting = []; // lines for everybody that can still be stopped

const world = () => (view === null ? me.world : through(me.world, view));
const panelWorld = () => (view === EVERYBODY ? through(me.world, EVERYBODY) : me.world);
const ink = (piece) => "ink-" + INKS[piece.colour];
const you = (who) => (who === me.seat ? "you" : me.name(who));
const cap = (text) => text[0].toUpperCase() + text.slice(1);
const quoted = (piece) => "“" + piece.name + "”";

let toastTimer;
function toast(text) {
  $("toast").textContent = text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("toast").textContent = ""; }, 7000);
}
const attempt = (work) => async (event) => {
  event?.preventDefault?.();
  try { return await work(event); } catch (error) { toast(error.message); if (!error.status && error.name !== "Trouble") console.error(error); }
};

// ---- the sheet

let low = true; // is the end of the sheet in view?
let size = ""; // a scroll that comes with a new size is the browser's doing, not the reader's
const sizeNow = () => $("scroll").scrollHeight + " " + $("scroll").clientHeight;
$("scroll").addEventListener("scroll", () => { const s = $("scroll"); if (size === sizeNow()) low = s.scrollHeight - s.scrollTop - s.clientHeight < 60; });
const stay = new ResizeObserver(() => { size = sizeNow(); if (low) $("scroll").scrollTop = $("scroll").scrollHeight; });
stay.observe($("lines"));
stay.observe($("scroll"));

function drawLines() {
  const w = world(), rows = [], ol = $("lines"), scroll = $("scroll");
  const mark = [...ol.children].find((li) => li.dataset.key && li.offsetTop + li.offsetHeight > scroll.scrollTop), from = mark && mark.offsetTop - scroll.scrollTop;
  const reader = view ?? me.seat;
  const lines = all ? w.lines : w.lines.slice(-SHOWN);
  for (const l of lines) rows.push({ at: l.at, key: l.id, l });
  for (const n of w.notes) if (!lines.length || n.at >= lines[0].at || all) rows.push({ at: n.at, key: n.id, n });
  rows.sort((a, b) => a.at - b.at);
  const nodes = [];
  if (lines.length < w.lines.length) nodes.push(h("li", { class: "note" }, h("button", { class: "small", onclick: () => { all = true; drawLines(); } }, "Show older lines")));
  let today = "";
  for (const row of rows) {
    if (dayOf(row.at) !== today) nodes.push(h("li", { class: "day" }, today = dayOf(row.at)));
    const node = row.l ? drawLine(row.l, w, reader) : drawNote(row.n, w, reader);
    node.dataset.key = row.key;
    if (shown && !shown.has(row.key)) node.classList.add("arriving");
    nodes.push(node);
  }
  if (!rows.length) nodes.push(h("li", { class: "note" }, "Nothing has been written yet. Invite the others under “House”, then write the first line."));
  ol.replaceChildren(...nodes);
  if (!shown) low = true;
  const same = mark && [...ol.children].find((li) => li.dataset.key === mark.dataset.key);
  if (low) scroll.scrollTop = scroll.scrollHeight;
  else if (same) scroll.scrollTop = same.offsetTop - from; // lines may have opened above: keep the eye where it was
  if (shown && rows.some((r) => !shown.has(r.key) && (r.l ?? r.n).by !== me.seat)) unread(true);
  shown = new Set(rows.map((r) => r.key));
}

const chatSeen = () => !document.hidden && $("chat").offsetParent !== null;
function unread(news) {
  const mark = news && !chatSeen();
  if (!mark && !chatSeen()) return;
  $("tabs").children[0].classList.toggle("unread", mark);
  document.title = (mark ? "● " : "") + (PHONE ? "" : me.title + " · ") + "Between the Lines";
}
document.addEventListener("visibilitychange", () => { if (me?.title) unread(false); });

function drawLine(l, w, reader) {
  const piece = l.news ? w.news.get(l.news) : null, mine = l.by === me.seat && view === null;
  const missed = me.world.missed.get(l.id);
  const more = [
    missed && view === null && h("small", {}, "Taken back in time from " + list([...missed].map(you)) + "."),
    l.only && view === null && h("small", {}, "Not for those who are told later."),
    mine && me.now() - l.at < BACK && !missed && h("button", { type: "button", class: "small back", onclick: attempt(() => takeBack(l.id)) }, "Take back"),
  ];
  return line({ name: me.name(l.by), computer: me.seats.get(l.by)?.computer, text: l.text, piece, at: l.at, mine: l.by === reader,
    later: piece && l.by !== reader && !l.to.includes(reader), more });
}

function openedFor(w, reader, news) {
  return w.lines.filter((l) => l.news === news && l.by !== reader && !l.to.includes(reader));
}

function drawNote(n, w, reader) {
  const piece = w.news.get(n.news), name = (who) => (who === reader && view === null ? "you" : me.name(who));
  const lead = (text) => h("li", { class: "note " + ink(piece) }, text);
  if (n.t === "news") return lead(cap(name(n.by)) + " began " + quoted(piece) + ". Told at the start: " + list([...n.to.filter((x) => x !== n.by), ...n.also].map(name)) + ".");
  const mine = n.t === "open" ? !n.to?.includes(reader) && openedFor(w, reader, n.news).length : n.who === reader;
  const says = n.t === "open" ? cap(name(n.by)) + " told everybody: " + quoted(piece) + "." : cap(name(n.by)) + " told " + (n.who === n.by ? "nobody new" : name(n.who)) + ": " + quoted(piece) + ".";
  if (!mine) return lead(says);
  const opened = openedFor(w, reader, n.news).filter((l) => l.at < n.at);
  return h("li", { class: "told " + ink(piece) }, h("strong", {}, says),
    opened.length ? h("span", {}, " " + opened.length + (opened.length === 1 ? " line has" : " lines have") + " opened above, between what you had already read. ") : " ",
    opened.length > 0 && h("button", { type: "button", class: "small", onclick: () => first(opened[0]) }, "Read from the first"));
}
function first(l) {
  const node = [...$("lines").querySelectorAll(".later")].find((li) => li.textContent.includes(l.text));
  node?.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}

async function takeBack(lineId) {
  const { line: l, had, spared } = await me.takeBack(lineId);
  await me.look();
  if (!$("text").value) $("text").value = l.text;
  toast(had.length === 0 ? "Taken back. Nobody had it yet, and nobody will see that it was there."
    : spared.length ? list(had.map(me.name, me)) + " had it already. " + list(spared.map(me.name, me)) + " will never get it."
      : "Too late: everybody has it.");
  draw();
}

// ---- writing

function drawComposer() {
  const w = panelWorld(), pieces = [...w.news.values()].filter((p) => !p.open);
  if (about && !pieces.some((p) => p.id === about)) about = null;
  const pick = (value, text, cls) => h("button", { type: "button", class: cls, "aria-pressed": String(about === value), onclick: () => { about = value; $("slip").replaceChildren(); drawComposer(); $("text").focus(); } }, text);
  $("picks").replaceChildren(pick(null, "For everybody"), ...pieces.map((p) => pick(p.id, p.name, ink(p))),
    view === null ? h("button", { type: "button", class: "new", onclick: beginDialog }, "+ Something not everybody knows") : "");
  const piece = about && w.news.get(about);
  $("composer").className = piece ? ink(piece) : "";
  const without = piece ? me.everybody().filter((who) => !knows(piece, who)) : [];
  $("reach").textContent = !piece ? "Everybody in this chat will read it."
    : without.length ? list(without.map(me.name, me)) + " will not see it, nor that anything is missing." : "Everybody here knows this by now.";
  $("only-row").hidden = !piece;
  $("composer").hidden = view !== null && view !== EVERYBODY;
}

const others = () => me.people.map((p) => p.name);
const send = attempt(async () => {
  const text = $("text").value.trim();
  if (!text) return;
  const found = slips(me.world, text, about, me.readers(about), others());
  if (found.length && view !== EVERYBODY) return warn(text, found);
  await go(text, about);
});

function warn(text, found) {
  const { piece, word, without } = found[0], close = () => $("slip").replaceChildren();
  $("slip").replaceChildren(h("div", { class: "slip " + ink(piece) },
    h("p", {}, h("strong", {}, "Wait. "), "“" + word + "” sounds like " + quoted(piece) + ", and " + list(without.map(me.name, me)) + (without.length > 1 ? " do" : " does") + " not know about it, but would read this."),
    h("p", { class: "acts" },
      h("button", { type: "button", class: "main", onclick: attempt(() => { close(); return go(text, piece.id); }) }, "Send it only to those who know"),
      h("button", { type: "button", onclick: attempt(() => { close(); return go(text, about); }) }, "It is harmless, send it"),
      h("button", { type: "button", onclick: () => { close(); $("text").focus(); } }, "Change it"))));
}

async function go(text, news) {
  const only = $("only").checked;
  $("text").value = "";
  $("only").checked = false;
  // A line for everybody waits a moment, but only where there is something it could give away.
  const risky = !news && view !== EVERYBODY && [...me.world.news.values()].some((p) => me.everybody().some((who) => !knows(p, who)));
  if (risky) {
    const entry = { text };
    entry.timer = setTimeout(attempt(async () => {
      waiting.splice(waiting.indexOf(entry), 1);
      drawPending();
      await out(text, null, false);
    }), HOLD);
    waiting.push(entry);
    return drawPending();
  }
  await out(text, news, only);
}

async function out(text, news, only) {
  try {
    await me.say(text, { news, only });
  } catch (error) {
    if (!$("text").value) $("text").value = text;
    throw error;
  }
  low = true;
  await refresh();
}

function drawPending() {
  $("pending").replaceChildren(...waiting.map((entry) => h("div", { class: "leaving" },
    h("span", {}, "To everybody in a moment: ", h("q", {}, entry.text)),
    h("button", { type: "button", class: "main", onclick: () => {
      clearTimeout(entry.timer);
      waiting.splice(waiting.indexOf(entry), 1);
      $("text").value = entry.text;
      drawPending();
      $("text").focus();
    } }, "Stop"))));
}

// ---- dialogs

function dialog(title, ...content) {
  const box = $("dialog");
  box.replaceChildren(h("h2", {}, title), ...content.flat());
  if (!box.open) box.showModal();
  return () => box.close();
}
const cancel = () => h("button", { type: "button", onclick: () => $("dialog").close() }, "Cancel");
const tick = (name, value, text, type = "checkbox", checked = false) => h("label", { class: "tick" }, h("input", { type, name, value, checked }), h("span", {}, text));

function beginDialog() {
  const used = new Set([...me.world.news.values()].map((p) => p.colour)), free = INKS.findIndex((_, i) => !used.has(i));
  const colour = free < 0 ? used.size % INKS.length : free;
  const people = me.people.filter((p) => p.id !== me.seat), trouble = h("p", { class: "trouble", role: "alert" });
  const form = h("form", { class: "ink-" + INKS[colour] },
    h("label", {}, "What shall those who know call it?", h("input", { name: "name", maxLength: 40, placeholder: "Mum's 60th", required: true, autocomplete: "off" })),
    h("fieldset", {}, h("legend", {}, "Who knows already? They will see it right away."), people.length ? people.map((p) => tick("who", p.id, p.name)) : "Nobody else is in the house yet."),
    h("label", {}, "Who else knows, outside this chat?", h("input", { name: "also", maxLength: 200, placeholder: "Aunt Bea, the neighbours", autocomplete: "off" })),
    h("label", {}, "Which words would give it away?", h("input", { name: "words", maxLength: 200, placeholder: "party, cake, band", autocomplete: "off" }),
      h("small", {}, "You are asked before one of them goes to somebody who does not know.")),
    h("fieldset", {}, h("legend", {}, "Who may tell others?"), tick("tell", "all", "Everybody who knows", "radio", true), tick("tell", "me", "Only I", "radio")),
    trouble, h("p", { class: "acts" }, h("button", { class: "main" }, "Begin"), cancel()));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form), name = data.get("name").trim();
    if (!name) { trouble.textContent = "Give it a name first."; return; }
    try {
      about = await me.begin({ name, words: data.get("words"), tell: data.get("tell"), colour, who: data.getAll("who").map(Number),
        also: [...new Set(data.get("also").split(",").map((s) => s.trim()).filter(Boolean))] });
      close();
      await refresh();
      $("text").focus();
    } catch (error) { trouble.textContent = error.message; }
  });
  const close = dialog("Something not everybody knows", form);
}

function tellDialog(piece, chosen) {
  const rest = me.people.filter((p) => !knows(piece, p.id)), trouble = h("p", { class: "trouble", role: "alert" });
  const said = me.world.lines.filter((l) => l.news === piece.id), pass = said.filter((l) => !l.only), foreign = pass.filter((l) => l.by !== me.seat).length;
  const form = h("form", { class: ink(piece) },
    piece.tell === "me" && piece.keeper !== me.seat && h("p", { class: "slip" }, me.name(piece.keeper) + " wanted to be the only one who tells this. Ask first."),
    h("fieldset", {}, h("legend", {}, "Whom do you tell?"), rest.map((p) => tick("who", p.id, p.name + (p.joined ? "" : " (not in the chat: you told them yourself)"), "radio", p.id === chosen))),
    h("label", {}, "or somebody outside the house", h("input", { name: "other", maxLength: 30, placeholder: "Uncle Karl", autocomplete: "off" })),
    h("fieldset", {}, h("legend", {}, "What do they get?"),
      tick("past", "yes", "Everything said about it so far: " + pass.length + (pass.length === 1 ? " line" : " lines") + (foreign ? ", " + foreign + " of them by others" : ""), "radio", true),
      tick("past", "no", "Only the news itself, and what is said from now on", "radio")),
    trouble, h("p", { class: "acts" }, h("button", { class: "main" }, "Tell"), cancel()));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form), other = data.get("other").trim(), who = other || Number(data.get("who"));
    if (!who) { trouble.textContent = "Choose somebody, or write a name."; return; }
    try {
      await me.tell(piece.id, who, data.get("past") === "yes");
      close();
      toast(me.joined(who) ? me.name(who) + " knows now. It has opened in their chat." : "Noted: " + me.name(who) + " knows.");
      await refresh();
    } catch (error) { trouble.textContent = error.message; }
  });
  const close = dialog("Tell somebody about " + quoted(piece), form);
}

function openDialog(piece) {
  const rest = me.everybody().filter((who) => !knows(piece, who));
  dialog("Tell everybody about " + quoted(piece) + "?", h("p", {}, rest.length ? list(rest.map(me.name, me)) + " will read what was said about it so far, except the lines marked “not for those who are told later”. This cannot be undone." : "Everybody in the chat knows already. It will stop being kept apart."),
    h("p", { class: "acts" }, h("button", { type: "button", class: "main", onclick: attempt(async () => { $("dialog").close(); await me.openToAll(piece.id); await refresh(); }) }, "Tell everybody"), cancel()));
}

function linkDialog(title, text, link) {
  const field = h("input", { value: location.origin + "/house#" + link, readOnly: true, "aria-label": "The link", onfocus: (e) => e.target.select() });
  dialog(title, h("p", {}, text), field, h("p", { class: "acts" },
    h("button", { type: "button", class: "main", onclick: async (e) => { field.select(); try { await navigator.clipboard.writeText(field.value); e.target.textContent = "Copied"; } catch { e.target.textContent = "Press Ctrl+C to copy"; } } }, "Copy"),
    h("button", { type: "button", onclick: () => $("dialog").close() }, "Done")));
}
const invited = (name, link) => linkDialog("A link for " + name, "Send this to " + name + " in a way you trust. It works once. " + name + " needs nothing but a browser.", link);
const ownKey = (firstTime) => linkDialog(firstTime ? "Keep this link" : "Your own link", "This link is your key: it opens the chat as you, also on another device. Save it where you save passwords, and give it to nobody. If it is lost, we cannot make a new one.", me.ownLink);

function eyesDialog() {
  const choose = (value) => () => { view = value; shown = null; $("dialog").close(); draw(); };
  dialog("See the chat as…", h("div", { class: "stack" },
    me.people.filter((p) => p.id !== me.seat && p.joined).map((p) => h("button", { type: "button", onclick: choose(p.id) }, p.name + " has it"))),
  h("p", {}, "This is worked out from what you know. " + "There may be more on their page that you have not been told."),
  h("h3", {}, "Before you hand over your phone"),
  h("p", {}, "“Safe to show” leaves only what everybody can read, without a sign that it is on. To come back, press the name of the chat at the top."),
  h("p", { class: "acts" }, h("button", { type: "button", class: "main", onclick: choose(EVERYBODY) }, "Safe to show"), cancel()));
}

// ---- the side pages

function drawNews() {
  const pieces = [...panelWorld().news.values()].sort((a, b) => a.open - b.open || b.at - a.at);
  $("news").replaceChildren(h("h2", {}, "What you know"),
    pieces.length ? "" : h("p", {}, "Here stands every piece of news that you know and somebody else does not: a party, a baby, a diagnosis. Begin one, say who knows already, and write about it in the same chat."),
    ...pieces.map((p) => {
      const rest = me.people.filter((s) => !knows(p, s.id)), names = [...p.knows.keys()].map((who) => (who === me.seat ? "you" : me.name(who)));
      return h("article", { class: "piece " + ink(p) }, h("h3", {}, p.name),
        p.open ? h("p", {}, "Everybody may know.") : [
          h("p", {}, h("b", {}, "Knows: "), list(names) + "."),
          h("p", {}, h("b", {}, "Does not know: "), rest.length ? list(rest.map((s) => s.name)) + "." : "nobody in this house."),
          p.tell === "me" && h("p", {}, h("small", {}, cap(you(p.keeper)) + (p.keeper === me.seat ? " want" : " wants") + " to be the only one who tells it.")),
          p.words && h("p", {}, h("small", {}, "Words to avoid: " + p.words)),
          h("p", { class: "acts" }, h("button", { type: "button", onclick: () => tellDialog(p) }, "Tell somebody"),
            (p.keeper === me.seat || p.tell === "all") && h("button", { type: "button", onclick: () => openDialog(p) }, "Tell everybody"))]);
    }),
    view === null ? h("p", { class: "acts" }, h("button", { type: "button", class: "main", onclick: beginDialog }, "Begin something new")) : "");
}

function drawTable() {
  const w = panelWorld(), outside = [...new Set([...w.news.values()].flatMap((p) => [...p.knows.keys()].filter((k) => typeof k === "string")))];
  const guests = [...me.people.filter((p) => p.id !== me.seat).map((p) => p.id), ...outside];
  atTable = new Set([...atTable].filter((who) => guests.includes(who)));
  const chips = guests.map((who) => h("button", { type: "button", "aria-pressed": String(atTable.has(who)), onclick: (e) => {
    if (!atTable.delete(who)) atTable.add(who);
    const at = [...e.target.parentNode.children].indexOf(e.target);
    drawTable();
    $("table").querySelector(".picks").children[at].focus();
  } }, me.name(who)));
  const out = [];
  if (atTable.size) {
    const { free, closed, alone } = table(w, [...atTable]);
    const item = ({ piece }) => h("li", { class: ink(piece) }, h("b", {}, piece.name));
    out.push(h("h3", {}, "You can talk about"), free.length ? h("ul", { class: "plain verdict" }, free.map(item)) : h("p", {}, "nothing that is kept apart here. Everything written for everybody is fine."));
    out.push(h("h3", {}, "Not at this table"), closed.length ? h("ul", { class: "plain verdict" }, closed.map(({ piece, without }) => h("li", { class: ink(piece) }, h("b", {}, piece.name),
      h("span", {}, " because of " + list(without.map(me.name, me)) + ". "), piece.words && h("small", {}, "Avoid: " + piece.words)))) : h("p", {}, "Nothing. Everybody here knows what you know."));
    for (const [who, pieces] of alone) if (atTable.size > 1) out.push(h("p", { class: "aside" }, "When " + me.name(who) + " leaves the room, you can talk about " + list(pieces.map(quoted)) + "."));
  }
  $("table").replaceChildren(h("h2", {}, "At the table"), h("p", {}, "Who is with you now, besides you?"), h("div", { class: "picks", role: "group", "aria-label": "Who is with you" }, chips),
    ...(guests.length ? [] : [h("p", {}, "Nobody else is in the house yet.")]), ...out,
    h("p", {}, h("small", {}, "It counts only what was told in this chat or noted here. Somebody may have heard it elsewhere.")));
}

function drawHouse() {
  const left = Math.floor((me.until * 1000 - me.now()) / 86_400_000), boss = me.seat === 1;
  const add = h("form", { class: "row-form" }, h("label", {}, "Add a person", h("input", { name: "name", maxLength: 30, placeholder: "Grandpa", autocomplete: "off", value: $("house").querySelector("[name=name]")?.value ?? "" })), h("button", {}, "Add"));
  add.addEventListener("submit", attempt(async () => {
    const field = add.elements.name, name = field.value.trim();
    if (!name) { toast("Write a name first."); return; }
    if (me.people.some((p) => p.name.toLowerCase() === name.toLowerCase())) { toast("There is a " + name + " here already. Pick a name that tells them apart."); return; }
    const { link } = await me.addPerson(name);
    field.value = "";
    await refresh();
    invited(name, link);
  }));
  const person = (p) => h("li", {}, h("span", {}, h("b", {}, p.name), p.computer ? " (played by the computer)" : p.id === me.seat ? " (you)" : p.joined ? "" : " · no phone here, or not yet"),
    !p.joined && h("button", { type: "button", class: "small", onclick: attempt(async () => invited(p.name, (await me.inviteAgain(p.id)).link)) }, "New link"),
    boss && p.id !== 1 && h("button", { type: "button", class: "small", onclick: () => sure("Take " + p.name + " off this chat?", p.name + " can no longer read or write here. What is on their screen, they have seen.", "Take off", async () => { await me.call("remove", { who: p.id }); await refresh(); }) }, "Take off"));
  $("house").replaceChildren(h("h2", {}, me.title), h("ul", { class: "plain people" }, me.people.map(person)), add,
    h("p", {}, h("small", {}, "Add people without a phone too. They can know things, and sit at your table.")),
    h("h3", {}, "Your key"), h("p", { class: "acts" }, h("button", { type: "button", onclick: () => ownKey(false) }, "Show my own link"),
      h("button", { type: "button", onclick: takeHome }, "Save what I can read")),
    h("h3", {}, "Paying for the house"),
    h("p", {}, left >= 0 ? "Open for " + left + " more " + (left === 1 ? "day" : "days") + "." : "The time has run out. Everything can be read, nothing written."),
    h("div", { id: "till" }, drawTill()),
    h("p", {}, h("a", { href: "/see", target: PHONE ? "_blank" : null }, "What we can see")),
    !PHONE && h("p", { class: "acts" }, h("button", { type: "button", onclick: () => (boss
      ? sure("Close this house for good?", "Every line of everybody is deleted, and time already paid for is lost.", "Close the house", async () => { await me.call("close"); forget(id); location.href = "/"; })
      : sure("Leave this chat?", "Your lines stay with those who have them. You will need a new invitation to come back.", "Leave", async () => { await me.call("remove", { who: me.seat }); forget(id); location.href = "/"; })) }, boss ? "Close this house" : "Leave this chat")));
}
function sure(title, text, yes, work) {
  dialog(title, h("p", {}, text), h("p", { class: "acts" }, h("button", { type: "button", class: "main", onclick: attempt(async () => { $("dialog").close(); await work(); }) }, yes), cancel()));
}

function drawTill() {
  if (!money) return h("p", {}, "One moment…");
  if (!money.address) return h("p", {}, money.money === "opening" ? "The practice money is starting. This takes a minute." : money.money === "off" ? "This server was started without money, so nothing can be paid here." : money.money);
  return h("div", {},
    h("p", {}, "Thirty days cost " + money.price + " Monero (an example price). Send any amount to this address and the house gets the time it is worth, also when it comes late. Any one of you can pay, and nobody is told who did."),
    h("p", {}, h("img", { src: "data:image/svg+xml," + encodeURIComponent(money.code), alt: "The address as a square code", width: 164, height: 164 })),
    h("p", { class: "address" }, money.address),
    h("p", { class: "acts" }, [1, 3].map((months) => h("button", { type: "button", onclick: attempt(async (e) => { e.target.disabled = true; money = await me.call("paytoy", { months }); drawMoney(); }) }, "Pay " + months * 30 + " days with practice coins"))),
    money.coming && h("p", {}, h("b", {}, money.coming + " is on its way."), " It counts when it is written into the next block, here after a few seconds."),
    money.paid.length > 0 && h("ul", { class: "plain" }, money.paid.map((p) => h("li", {}, p.amount + " paid on " + dayOf(p.at * 1000) + ", worth " + p.days + " days"))));
}
let moneyShown = "";
function drawMoney() {
  const now = JSON.stringify(money);
  if (now !== moneyShown && $("till")) { moneyShown = now; $("till").replaceChildren(drawTill()); }
}

function takeHome() {
  const text = me.world.lines.map((l) => dayOf(l.at) + " " + timeOf(l.at) + "  " + me.name(l.by) + (l.news ? " [" + me.world.news.get(l.news).name + "]" : "") + ": " + l.text).join("\n");
  const url = URL.createObjectURL(new Blob([me.title + ", as " + me.name(me.seat) + " could read it\n\n" + text + "\n"], { type: "text/plain" }));
  h("a", { href: url, download: "between-the-lines.txt" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

// ---- everything together

function draw() {
  $("title").textContent = me.title;
  $("whoami").textContent = "you are " + me.name(me.seat);
  $("eyes").hidden = view !== null;
  const person = view !== null && view !== EVERYBODY;
  $("banner").hidden = !person;
  if (person) $("banner").replaceChildren("This is the chat as " + me.name(view) + " has it, as far as you can know. ", h("button", { type: "button", class: "small", onclick: back }, "Back to mine"));
  drawLines();
  drawComposer();
  drawNews();
  drawTable();
  if (!$("house").contains(document.activeElement) || document.activeElement.tagName !== "INPUT") drawHouse();
}
function back() { view = null; shown = null; draw(); }

async function refresh() { if (await me.look()) draw(); }

async function beat() {
  try {
    await refresh();
    if (document.body.dataset.tab === "house") { money = await me.call("pay"); drawMoney(); }
  } catch (error) {
    if (error.status === 403) { gone(error); return; }
    toast(error.message ?? String(error));
  }
  setTimeout(beat, document.hidden ? TICK * 5 : TICK);
}

function gone(error) {
  if (error.status === 403 && !PHONE) forget(id ?? location.hash.slice(2));
  shut(error.message);
}

function shut(text) {
  $("rooms").hidden = $("tabs").hidden = $("eyes").hidden = true;
  $("door").hidden = false;
  const mine = houses();
  $("door").replaceChildren(h("h1", {}, "This door is closed"), h("p", {}, text),
    mine.length ? h("ul", { class: "plain" }, mine.map((m) => h("li", {}, h("a", { class: "go", href: "/house#@" + m.id, onclick: () => setTimeout(() => location.reload()) }, m.title + ", as " + m.name)))) : "",
    h("p", {}, h("a", { class: "go", href: "/" }, "To the front page")));
}

async function open(house, firstTime) {
  me = house;
  await me.look();
  if (!PHONE) {
    id = keep(me, me.name(me.seat));
    history.replaceState(null, "", "/house#@" + id);
  }
  $("door").hidden = true;
  $("rooms").hidden = $("tabs").hidden = false;
  draw();
  unread(false);
  if (firstTime) ownKey(true);
  setTimeout(beat, TICK);
}

async function start() {
  const hash = decodeURIComponent(location.hash);
  const link = House.readLink(hash.startsWith("#@") ? find(hash.slice(2))?.link ?? "" : hash);
  if (!link) return shut("This page needs the link you were given. Open it once more from the message it came in.");
  if (link.secret) {
    const isNew = sessionStorage.getItem("betweenlines.new") === hash.slice(2);
    sessionStorage.removeItem("betweenlines.new");
    return open(await House.enter(link), isNew);
  }
  $("door").hidden = false;
  $("door").replaceChildren(h("h1", {}, "You are invited to a chat"),
    h("p", {}, "It is one chat for the whole house. In it people can talk about things you have not been told, and so can you. Everybody knows that."),
    h("p", {}, "You need no account, no telephone number and no app. This invitation works once, on this device; inside you get a link of your own for your other devices."),
    h("p", { class: "acts" }, h("button", { class: "main", onclick: attempt(async (e) => { e.target.disabled = true; try { await open(await House.join(link), true); } catch (error) { e.target.disabled = false; throw error; } }) }, "Come in")));
}

for (const button of $("tabs").children) button.addEventListener("click", () => {
  document.body.dataset.tab = button.value;
  for (const b of $("tabs").children) b.setAttribute("aria-current", String(b === button));
  if (button.value === "chat") unread(false);
  if (button.value === "house") me.call("pay").then((m) => { money = m; drawMoney(); }, (error) => toast(error.message));
});
$("tabs").children[0].setAttribute("aria-current", "true");
$("title").addEventListener("click", () => { if (view !== null) back(); });
$("eyes").addEventListener("click", eyesDialog);
$("composer").addEventListener("submit", (e) => { e.preventDefault(); send(); });
$("text").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing && matchMedia("(pointer: fine)").matches) { e.preventDefault(); send(); } });
addEventListener("hashchange", () => location.reload());

start().catch(gone);
