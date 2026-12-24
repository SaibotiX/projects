// A family played by the computer. Each of them is a real member of a real house, with keys of their own; only what they
// say is fixed. It runs in this page, so it stops when the page is closed.
import { House } from "./house.js";
import * as seal from "./seal.js";
import { NEWS, PEOPLE, WEEK } from "./story.js";
import { h } from "./sheet.js";

const PLACE = "betweenlines.practice", YOU = "Sam", NORA_WAITS = 25_000;
const $ = (id) => document.getElementById(id);
const pause = (ms) => new Promise((done) => setTimeout(done, ms));

const TALK = {
  everybody: [["Mum", "Good. Bring a warm jacket on Sunday."], ["Dad", "The ladder is still at yours, isn't it?"], ["Mum", "Your father is on the roof again. In December."]],
  party: [["Dad", "Noted. Please write it here and not on the list on the fridge."], ["Nora", "I'll do the lights if somebody holds the ladder."], ["Dad", "35 people now. Bea has invited the postman."]],
  baby: [["Nora", "Thank you. That feels lighter already."], ["Nora", "July. You may suggest names. I may ignore them."]],
};
const SLIPPED = [["Nora", "party", "Sam! Mum reads that!"], ["Dad", "party", "She has just asked me about it. I said: crossword."]];
const MUM_HEARS = {
  party: [["Mum", "party", "“Cleaning the gutters.” I am reading the whole week again."], ["Dad", "party", "How far up have you read?"], ["Mum", "party", "The trumpets make sense now. I shall act surprised."]],
  baby: [["Mum", "baby", "A very small hat! I found it in the sock drawer on Monday and said nothing."], ["Nora", "baby", "That was mine to tell, Sam. But never mind. Hello, grandma."]],
};

let family = {}, ids = {}, done = {};
const save = () => sessionStorage.setItem(PLACE, JSON.stringify({ links: Object.fromEntries(Object.entries(family).map(([n, m]) => [n, m.ownLink])), ids, done }));

async function move() {
  const dad = family.Dad = await House.found({ title: "The Bergs", name: "Dad", practice: true, computer: true });
  for (const name of PEOPLE.slice(1)) {
    const invite = seal.random();
    const label = await seal.lock(dad.key, "label", JSON.stringify({ name, computer: name !== YOU && name !== "Grandpa" }));
    const { seat } = await dad.call("seat", { label, invite });
    if (name !== "Grandpa") family[name] = await House.join({ house: dad.house, seat, invite, key: dad.key });
  }
  await everyone((m) => m.look());
  const seat = (name) => family[name].seat, start = moment(7, "09:00");
  for (const [key, n] of Object.entries(NEWS)) ids[key] = await family[n.keeper].begin({ ...n, who: n.who.map(seat), at: start });
  await everyone((m) => m.look());
  await Promise.all(WEEK.map(([days, time, who, news, text]) => family[who].say(text, { news: news && ids[news], at: moment(days, time) })));
  await everyone((m) => m.look());
  done = { begun: Date.now() };
}
const everyone = (work) => Promise.all(Object.values(family).map(work));
function moment(days, time) {
  const [hour, minute] = time.split(":"), at = new Date();
  at.setDate(at.getDate() - days);
  at.setHours(hour, minute, 0, 0);
  return at.getTime();
}

async function speak(lines) {
  for (const [who, news, text] of lines) {
    await pause(2500 + text.length * 30);
    await family[who].look();
    await family[who].say(text, { news: news && !family[who].world.news.get(ids[news]).open ? ids[news] : null });
  }
}
const step = (name) => $("step-" + name).classList.add("done");

async function live() {
  const heard = new Set(family.Nora.entries.keys()), turns = done.turns ?? (done.turns = {});
  if (done.party) step("mum");
  for (;;) {
    await pause(1500);
    try {
      await everyone((m) => m.look());
      const sam = family.Sam.seat, mum = family.Mum;
      const fresh = [...family.Nora.entries.values()].filter((e) => !heard.has(e.id));
      for (const e of fresh) heard.add(e.id);
      for (const e of fresh) if (e.t === "say" && e.by === sam) {
        const about = Object.keys(ids).find((k) => ids[k] === e.news) ?? "everybody", turn = turns[about] ?? 0;
        if (about === "party") step("slip");
        if (about === "everybody" && !done.slipped && !done.party && /\b(cake|party|barn|band|surprise)/i.test(e.text)) {
          done.slipped = true;
          await speak(SLIPPED);
        } else if (TALK[about]?.[turn]) {
          turns[about] = turn + 1;
          const [who, text] = TALK[about][turn];
          await speak([[who, about === "everybody" ? null : about, text]]);
        }
      }
      if (!done.told && (Date.now() - done.begun > NORA_WAITS || fresh.some((e) => e.by === sam))) {
        done.told = true;
        const piece = family.Nora.world.news.get(ids.baby);
        if (!piece.knows.has(sam)) await family.Nora.tell(ids.baby, sam);
        step("told");
        await speak([["Nora", "baby", "Sam. Now read upwards, from Sunday's wine on. I am sorry about the climbing."]]);
      }
      for (const key of ["party", "baby"]) if (!done[key] && mum.world.news.has(ids[key])) {
        done[key] = true;
        if (key === "party") step("mum");
        await speak(MUM_HEARS[key]);
      }
      $("state").textContent = "";
      save();
    } catch (error) {
      if (error.status === 403) { sessionStorage.removeItem(PLACE); $("state").textContent = "This practice family is over. Start it again."; return; }
      $("state").textContent = error.message;
    }
  }
}

function show(name) {
  document.body.dataset.phone = name;
  for (const b of $("which").children) b.setAttribute("aria-pressed", String(b.value === name));
  if (name === YOU) return;
  $("other-name").textContent = name + "'s phone";
  const src = "/house?phone=" + name + "#" + family[name].ownLink;
  if ($("other").dataset.of !== name) { $("other").dataset.of = name; $("other").src = src; }
}

async function start() {
  const kept = JSON.parse(sessionStorage.getItem(PLACE) ?? "null");
  try {
    if (!kept) throw new Error("none");
    for (const [name, link] of Object.entries(kept.links)) family[name] = await House.enter(House.readLink(link));
    ({ ids, done } = kept);
    await everyone((m) => m.look());
    if (done.told) step("told");
  } catch {
    family = {}; ids = {};
    await move();
  }
  save();
  for (const name of [YOU, "Mum", "Nora", "Dad"]) $("which").append(h("button", { type: "button", value: name, class: name === YOU ? "own" : "", onclick: () => { show(name); if (name !== "Mum" && name !== YOU) step("other"); } }, name === YOU ? "Your phone" : name + "'s"));
  $("own").src = "/house?phone=Sam#" + family.Sam.ownLink;
  show("Mum");
  if (matchMedia("(max-width: 900px)").matches) { show(YOU); $("guide").open = false; }
  $("phones").hidden = false;
  $("state").textContent = "";
  await live();
}
$("again").addEventListener("click", () => { sessionStorage.removeItem(PLACE); location.reload(); });
start().catch((error) => { $("state").textContent = error.message + " Load the page again to retry."; });
