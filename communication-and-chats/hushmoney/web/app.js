import { sign } from "/signs.js";

const main = document.getElementById("main");
const head = document.getElementById("head");
const said = document.getElementById("say");
const KEY = "hushmoney.key", SPARE = "hushmoney.spare";
const BLOCK = 1024;
let wall = null, shown = "", slips = null, picture = null, busy = false;
const drafts = {};

// Building blocks

function h(tag, attributes, ...children) {
  const svg = ["svg", "path"].includes(tag);
  const made = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
  for (const [name, value] of Object.entries(attributes || {})) {
    if (value === false || value == null) continue;
    if (name.startsWith("on")) made.addEventListener(name.slice(2), value);
    else if (name === "value") made.value = value;
    else made.setAttribute(name, value === true ? "" : value);
  }
  made.append(...children.flat(3).filter((child) => child != null && child !== false));
  return made;
}
const p = (...children) => h("p", null, ...children);
const link = (to, text, kind) => h("a", { href: "#/" + to, class: kind }, text);
const button = (text, work, kind = "") =>
  h("button", { type: "button", class: kind, onclick: () => run(work) }, text);

// A field keeps what was typed when the page is drawn again.
function field(id, label, attributes = {}, hint = "") {
  const { tag = "input", value = "", ...rest } = attributes;
  const input = h(tag, { id, ...rest, "aria-describedby": hint ? id + "-hint" : null });
  input.value = drafts[id] ?? value;
  input.addEventListener("input", () => { drafts[id] = input.value; });
  return h("div", { class: "field" }, h("label", { for: id }, label), input,
    hint && h("small", { id: id + "-hint" }, hint));
}
const typed = (id) => document.getElementById(id).value;
const forget = (start) => Object.keys(drafts).forEach((id) => {
  if (id.startsWith(start)) delete drafts[id];
});

const coins = (number) => {
  const round = Math.round(number * 100) / 100;
  return round + (round === 1 ? " coin" : " coins");
};
const moment = (at, year) => new Date(at * 1000).toLocaleString("en-GB",
  { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const clock = (at) => new Date(at * 1000).toLocaleTimeString("en-GB",
  { hour: "2-digit", minute: "2-digit" });
const span = (from, to) => `${moment(from)} to ${to - from < 43200 ? clock(to) : moment(to)}`;
const forInput = (at) => {
  const date = new Date(at * 1000 - new Date(at * 1000).getTimezoneOffset() * 60000);
  return date.toISOString().slice(0, 16);
};
const fromInput = (id) => new Date(typed(id)).getTime() / 1000;

// Talking to the house

// Every request has the same size, so its length tells nobody what was chosen.
async function post(path, ask) {
  const body = JSON.stringify(ask);
  return hear(fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Key": localStorage.getItem(KEY) || "" },
    body: body + " ".repeat((BLOCK - new TextEncoder().encode(body).length % BLOCK) % BLOCK),
  }));
}
async function hear(asked) {
  let answer;
  try { answer = await asked; } catch {
    throw new Error("The house does not answer. Is the program still running?");
  }
  const heard = await answer.json().catch(() => ({ sorry: "That was not understood." }));
  if (!answer.ok) throw new Error(heard.sorry);
  return heard;
}
const act = (what, more = {}) => post("act", { what, ...more });

async function run(work) {
  if (busy) return;
  busy = true;
  document.body.classList.add("busy");
  try { await work(); await refresh(true); } catch (error) { tell(error.message, true); }
  busy = false;
  document.body.classList.remove("busy");
}
let quieten;
function tell(text, bad) {
  said.textContent = text;
  said.className = bad ? "up bad" : "up";
  clearTimeout(quieten);
  quieten = setTimeout(() => { said.className = ""; }, bad ? 9000 : 5000);
}

async function refresh(force) {
  if (localStorage.getItem(KEY)) {
    try {
      wall = await hear(fetch("/api/wall", { headers: { "X-Key": localStorage.getItem(KEY) } }));
    } catch (error) {
      if (!wall) return draw(error.message);
      if (force) tell(error.message, true);
    }
  }
  const now = JSON.stringify({ ...wall, house: { ...wall?.house, now: 0 } });
  if (force || now !== shown) { shown = now; draw(); }
  for (const each of document.querySelectorAll("[data-now]")) each.textContent = moment(wall.house.now);
}

// Pages

function draw(trouble) {
  const [page, more] = location.hash.replace(/^#\/?/, "").split("/");
  const focus = document.activeElement?.id, at = document.activeElement?.selectionStart;
  const pages = { wall: wallPage, notice: noticePage, new: newPage, letterbox: letterboxPage,
    rules: rulesPage, build: buildPage, slip: slipPage, key: keyPage };
  const needs = ["wall", "notice", "new", "letterbox"].includes(page);
  document.body.classList.remove("night");
  let made;
  if (needs && !localStorage.getItem(KEY)) made = noKey();
  else if (needs && !wall) made = [h("h1", null, "The door does not open"), p(trouble),
    link("", "To the first page", "button")];
  else made = (pages[page] || doorPage)(more);
  drawHead(page);
  main.replaceChildren(...[made].flat(3).filter(Boolean));
  if (focus && document.getElementById(focus)) {
    const field = document.getElementById(focus);
    field.focus({ preventScroll: true });
    if (at != null && field.setSelectionRange && field.type !== "range") {
      try { field.setSelectionRange(at, at); } catch { /* this kind of field has no cursor */ }
    }
  }
}

function drawHead(page) {
  const inside = localStorage.getItem(KEY) && wall;
  const go = (to, text, on) => h("a", { href: "#/" + to, "aria-current": on ? "page" : null }, text);
  head.replaceChildren(...[
    h("div", { class: "bar" },
      h("a", { class: "plate", href: inside ? "#/wall" : "#/" },
        inside ? wall.house.name : "Hush Money"),
      h("nav", { "aria-label": "Pages" },
        inside && [go("wall", "The wall", page === "wall" || page === "notice"),
          go("letterbox", `Your letterbox: ${coins(wall.me.coins)}`, page === "letterbox")],
        go("rules", "How it works", page === "rules"))),
    inside && wall.house.trial && page && page !== "rules" && trialStrip(),
  ].filter(Boolean));
}

function trialStrip() {
  const next = wall.next;
  const words = { starts: "begins", ends: "is due to end", "answers close": "answers close",
    "half an hour later": "half an hour later", settled: "everybody is paid" };
  return h("div", { class: "trial" },
    h("p", null, h("b", null, "Trial house. "), "Coins are worthless, and the neighbours are played by the "
      + "computer. It is ", h("span", { "data-now": true }, moment(wall.house.now)), "."),
    next && button(`Skip to ${moment(next.at)}: ${next.title}, ${words[next.what]}`,
      () => act("skip"), "tape"));
}

const noKey = () => [h("h1", null, "You need a slip"),
  p("This browser has no key to a house. Open the link on the slip from your letterbox, or try the trial house."),
  link("", "To the first page", "button")];

// The first page: a visitor puts a price on an evening, and sees what others see of it.
const EXAMPLE = [["Student, top floor", 0], ["Mrs Okafor", 4], ["Young parents", 2], ["Tomasz", 1],
  ["Night nurse", 6], ["Couple with the dog", 0]];
function doorPage() {
  const mine = Number(drafts.try ?? 0), done = drafts.tried;
  const total = EXAMPLE.reduce((sum, [, price]) => sum + price, mine);
  const slider = h("input", { type: "range", id: "try", min: 0, max: 10, step: 1,
    "aria-label": "What this evening costs you, in coins" });
  slider.value = mine;
  slider.addEventListener("input", () => { drafts.try = slider.value; draw(); });
  return h("div", { class: "door" },
    h("section", { class: "pitch" },
      h("h1", null, "What would make the party upstairs all right?"),
      p("Nobody likes to be the neighbour who complains. On this notice board, everyone in the house can say in secret what a loud evening costs them. Whoever is planning it sees one sum for the whole house, and never who asked for it."),
      h("div", { class: "row" },
        button("Try it in a trial house", async () => {
          if (localStorage.getItem(KEY) && !confirm("This browser already has a flat. Leave it and "
            + "move into a new trial house? Copy your key in “Your letterbox” first if you want "
            + "to come back.")) return;
          const { key, spare } = await post("trial", {});
          enter(key, spare);
        }, "main"),
        localStorage.getItem(KEY) && link("wall", "Back to your wall", "button")),
      p(link("build", "Set this up for your own house"))),
    h("section", { class: "paper yellow", "aria-label": "Try it here" },
      h("h2", null, "Band rehearsal"),
      h("p", { class: "hand" }, "Saturday, 8 pm to midnight. We know it is not Mozart. Yours, third floor right"),
      h("p", { class: "price" }, mine ? coins(mine) : "Fine by me"),
      slider,
      h("div", { class: "ends" }, h("span", null, "I don’t mind"), h("span", null, "It costs me sleep")),
      done
        ? h("div", { class: "result" },
          p("The band reads: ", h("b", null, `“The house is fine with it for ${coins(total)}.”`)),
          p(mine ? `If they agree, you find ${coins(mine)} in your letterbox. Neither the band nor the house learns that you asked.`
            : "You asked for nothing. The band cannot tell that either."),
          h("small", null, "An example. The other six flats are made up."))
        : button("Put it in the box", () => { drafts.tried = true; }, "main")));
}

function enter(key, spare) {
  localStorage.setItem(KEY, key);
  if (spare) localStorage.setItem(SPARE, spare); else localStorage.removeItem(SPARE);
  wall = null; picture = null;
  location.hash = "#/wall";
}

const PAPERS = ["yellow", "white", "pink", "sky"];
const paper = (notice) => PAPERS[wall.notices.indexOf(notice) % PAPERS.length];
const byline = (notice) => notice.kind === "quiet"
  ? (notice.mine ? "You, unnamed" : "Someone in the house") : notice.who + (notice.mine ? " (you)" : "");

const ENDINGS = {
  over: "Over. Everybody who had a price has been paid.",
  "called off": "Called off. Nobody pays anything.",
  "too few answers": "Fewer than three flats answered, so no sum was named: it would have given somebody away.",
  "no agreement": "It came to no agreement, and nobody paid anything.",
  "no promise": "Nobody promised to keep quiet, so nothing was paid.",
  quiet: "It was quiet. Those who had promised were thanked.",
  "not quiet": "It was not quiet. The coins wait for the next person who asks for quiet.",
};

function status(notice) {
  const now = wall.house.now;
  if (notice.state === "over") return ENDINGS[notice.why];
  if (notice.kind === "quiet") {
    if (notice.state === "running") return now < notice.ends ? "Quiet hours are on. Tread softly."
      : notice.mine ? "Over. Was it quiet?" : "Over. Whoever asked says whether it was quiet.";
    if (notice.mine) return "Neighbours can promise until it begins.";
    return notice.answer ? "You promised to keep quiet." : "Will you keep quiet?";
  }
  if (notice.state === "open") {
    if (notice.mine) return `Neighbours are answering in secret until ${moment(notice.answers_by)}.`;
    if (notice.answer == null) return `What does it cost you? Answer by ${moment(notice.answers_by)}.`;
    return "Your answer: " + (notice.answer ? coins(notice.answer) : "fine by me");
  }
  if (notice.state === "asked") return notice.mine ? "The house has named its price."
    : "The house has named its price. No agreement yet.";
  if (now < notice.starts) return "Agreed. The house is fine with it.";
  if (now < notice.ends) return `On now, and agreed until ${clock(notice.ends)}.`;
  return `Should have ended at ${clock(notice.ends)}.`;
}

function wallPage() {
  const up = wall.notices.filter((notice) => notice.state !== "over");
  const down = wall.notices.filter((notice) => notice.state === "over").reverse();
  const card = (notice) => h("li", null, h("a", { class: "paper " + paper(notice),
    href: "#/notice/" + notice.id },
    h("h2", null, notice.title), h("p", { class: "who" }, byline(notice)),
    h("p", { class: "when" }, span(notice.starts, notice.ends)),
    h("p", { class: "status" }, status(notice)),
    notice.notes.length > 0 && h("small", null, notice.notes.length === 1 ? "1 note below"
      : notice.notes.length + " notes below")));
  return [
    h("div", { class: "row top" }, h("h1", null, "On the wall"),
      h("div", { class: "row" }, link("new/loud", "I am going to be loud", "button main"),
        link("new/quiet", "I need quiet", "button main"))),
    up.length ? h("ul", { class: "wall" }, up.map(card))
      : p("The wall is empty. A quiet house, or one that has not started talking."),
    down.length > 0 && h("section", { class: "down" }, h("h2", null, "Taken down"),
      h("ul", null, down.map((notice) => h("li", null, link("notice/" + notice.id, notice.title),
        " ", moment(notice.starts), ". ", ENDINGS[notice.why])))),
    localStorage.getItem(SPARE) && h("section", { class: "down" }, h("h2", null, "Bring a second person"),
      p("One flat in this trial house is still empty. Open this link in a private window or another browser to be that neighbour too: ",
        h("code", null, location.origin + "/#/slip/" + localStorage.getItem(SPARE)))),
  ];
}

function noticePage(id) {
  const notice = wall.notices.find((each) => each.id === id);
  if (!notice) return [h("h1", null, "This notice is gone"), link("wall", "To the wall", "button")];
  if (notice.half != null) document.body.classList.add("night");
  return h("div", { class: "one" },
    h("article", { class: "paper big " + paper(notice) },
      h("h1", null, notice.title),
      h("p", { class: "who" }, byline(notice)),
      h("p", { class: "when" }, span(notice.starts, notice.ends)),
      notice.text && h("p", { class: "hand" }, notice.text),
      h("div", { class: "deal" }, notice.kind === "quiet" ? quietDeal(notice) : loudDeal(notice))),
    talk(notice), p(link("wall", "Back to the wall")));
}

function loudDeal(notice) {
  const now = wall.house.now, ask = { notice: notice.id };
  const off = now < notice.starts && notice.state !== "over"
    && button("Call it off", () => act("call off", ask), "quiet");
  if (notice.half != null) return night(notice, ask);
  if (notice.state === "open" && !notice.mine) return pricing(notice);
  if (notice.state === "asked" && notice.mine) return [
    h("p", { class: "price" }, `The house is fine with it for ${coins(notice.price)}.`),
    p(`You lay down ${coins(notice.price * 2)}: the price, and as much again as a deposit. If it is quiet from ${clock(notice.ends)}, the deposit comes back two hours later. You have ${coins(wall.me.coins)}.`),
    h("div", { class: "row" }, button(`Agree and lay down ${coins(notice.price * 2)}`,
      async () => { await act("agree", ask); tell("Agreed. The house knows."); }, "main"), off)];
  return [h("p", { class: "status" }, status(notice)),
    notice.mine && notice.state === "agreed" && p(notice.price
      ? `You laid down ${coins(notice.price * 2)}. Half of it is a deposit that comes back if it is quiet from ${clock(notice.ends)}.`
      : "Nobody asked for anything."),
    notice.mine && notice.overtime > 0 && p(`Overtime cost you ${coins(notice.overtime)}.`),
    notice.mine && off];
}

function pricing(notice) {
  const id = "price-" + notice.id, value = Number(drafts[id] ?? notice.answer ?? 0);
  const words = h("p", { class: "price" }, value ? coins(value) : "Fine by me");
  const slider = h("input", { type: "range", id, min: 0, max: wall.house.cap, step: 1,
    "aria-label": "What it costs you, in coins", "aria-valuetext": value ? coins(value) : "Fine by me" });
  slider.value = value;
  slider.addEventListener("input", () => {
    drafts[id] = slider.value;
    const text = Number(slider.value) ? coins(Number(slider.value)) : "Fine by me";
    words.textContent = text;
    slider.setAttribute("aria-valuetext", text);
  });
  return [h("h2", null, "What does it cost you?"), words, slider,
    h("div", { class: "ends" }, h("span", null, "I don’t mind"), h("span", null, "It costs me sleep")),
    button(notice.answer == null ? "Put it in the box" : "Change my answer", async () => {
      await act("answer", { notice: notice.id, coins: Number(slider.value) });
      tell("It is in the box. Nobody is told what you answered, or that you did.");
    }, "main"),
    notice.answer != null && p("In the box now: ", h("b", null, notice.answer ? coins(notice.answer) : "fine by me"), "."),
    h("small", null, `Only the sum of all flats is shown, only to ${notice.who}, and only after ${moment(notice.answers_by)}. If you ask for much, it may come to no agreement, and then you get nothing.`)];
}

function meter(notice) {
  const digits = notice.overtime.toFixed(1).padStart(5, "0").replace(".", "");
  return h("div", { class: "meter" + (notice.metered ? " runs" : ""), role: "img",
    "aria-label": `Overtime so far: ${coins(notice.overtime)}` },
    h("div", { class: "drums" }, [...digits].map((digit, place) =>
      h("span", { class: place === 3 ? "tenth" : null }, digit)), h("em", null, "coins")),
    h("div", { class: "disc" }, h("i")));
}

function night(notice, ask) {
  const over = notice.half + 1, ending = clock(notice.ends + over * 1800);
  if (notice.mine) return [
    meter(notice),
    h("p", { class: "price" }, notice.metered ? "The house still hears you."
      : notice.someone ? "Somebody still hears you." : "Nobody has said a word."),
    p(notice.metered ? `This half hour cost ${coins(notice.half_costs)}. If it is quiet from ${ending}, the meter stops here.`
      : `It was agreed until ${clock(notice.ends)}. If two flats still hear you before ${ending}, this half hour costs ${coins(notice.half_costs)}, and each one after it costs more.`),
    notice.music != null && h("label", { class: "switch" },
      h("input", { type: "checkbox", id: "music", checked: Boolean(notice.music),
        onchange: (event) => { const on = event.target.checked; run(() => act("music", { ...ask, on })); } }),
      "Trial: pretend the music is still on")];
  return [h("h2", null, `It is past ${clock(notice.ends)}.`),
    notice.music != null && h("p", null, notice.music ? "Trial: through the ceiling comes a bass line."
      : "Trial: it is silent upstairs."),
    notice.pressed ? h("p", { class: "price" }, notice.metered ? "The meter is running." : "Noted.")
      : button("Still loud", () => act("hear", ask), "loud"),
    p(notice.pressed
      ? (notice.metered ? `At least two flats hear it. If it goes on after ${ending}, press again.`
        : "It counts as soon as a second flat says so too.")
      : "Nobody is told who pressed. With a second flat the meter starts. What it costs is shared by all neighbours alike, whether they pressed or not.")];
}

function quietDeal(notice) {
  const now = wall.house.now, ask = { notice: notice.id };
  const thanks = notice.coins ? `${coins(notice.coins)} will be shared by those who promise and keep it.`
    : "There is no thank-you in coins, only thanks.";
  if (notice.state === "over") return h("p", { class: "status" }, status(notice));
  if (notice.mine && notice.state === "running" && now >= notice.ends) return [
    h("h2", null, "Was it quiet?"),
    h("div", { class: "row" }, button("Yes, thank you", () => act("verdict", { ...ask, quiet: true }), "main"),
      button("No, it was loud", () => act("verdict", { ...ask, quiet: false }), "main")),
    p(`Yes: the ${notice.promises === 1 ? "one flat" : notice.promises + " flats"} that promised share the coins. No: the coins wait for the next person who asks for quiet. They do not come back to you, so nobody can say you had a reason to lie. If you say nothing for a day, it counts as yes.`)];
  if (notice.mine) return [h("p", { class: "status" }, status(notice)), p(thanks),
    notice.promises != null && p(`Flats that promised: ${notice.promises}.`),
    now < notice.starts && button("Call it off", () => act("call off", ask), "quiet")];
  return [h("p", { class: "status" }, status(notice)), p(thanks),
    notice.state === "open" && button(notice.answer ? "Take my promise back" : "I will keep quiet",
      () => act("answer", { ...ask, coins: notice.answer ? 0 : 1 }), notice.answer ? "quiet" : "main")];
}

function talk(notice) {
  const face = (note) => {
    if (note.author) return [h("b", null, notice.kind === "quiet" ? "Whoever asked for quiet" : notice.who)];
    const { name, path, colour } = sign(note.sign);
    return [h("svg", { viewBox: "0 0 24 24", class: "sign " + colour, "aria-hidden": "true" }, h("path", { d: path })),
      h("b", null, name)];
  };
  const id = "note-" + notice.id;
  const mine = notice.notes.find((note) => note.mine && !note.author);
  return h("section", { class: "talk" }, h("h2", null, "Notes below it"),
    h("ul", null, notice.notes.map((note) => h("li", { class: note.mine ? "mine" : null },
      h("p", { class: "face" }, face(note), note.mine && " (you)",
        note.computer && h("small", null, "played by the computer"),
        notice.mine && !note.mine && !note.struck && button("Remove", () =>
          act("strike", { notice: notice.id, note: note.id }), "small")),
      h("p", { class: note.struck ? "struck" : "hand" }, note.struck ? "Removed by whoever put up the notice." : note.text)))),
    h("form", { onsubmit: (event) => { event.preventDefault(); run(async () => {
      await act("say", { notice: notice.id, text: typed(id) }); delete drafts[id];
    }); } },
      field(id, notice.mine ? "Answer the house" : "Leave a note", { tag: "textarea", rows: 2, maxlength: 300 },
        notice.mine ? (notice.kind === "quiet" ? "It appears as written by whoever asked for quiet, without a name." : "It appears under the name on your notice.")
          : mine ? `You are “${sign(mine.sign).name.toLowerCase()}” here. Under another notice you are something else.`
            : "You get a sign, such as the red umbrella, that holds for this notice only. Your style of writing may still give you away."),
      h("button", { type: "submit" }, "Pin it up")));
}

function newPage(kind) {
  const loud = kind !== "quiet", start = loud ? "loud-" : "quiet-", now = wall.house.now;
  const day = new Date(now * 1000);
  day.setDate(day.getDate() + (loud ? (6 - day.getDay() + 7) % 7 || 7 : 1));
  day.setHours(loud ? 20 : 8, 0, 0, 0);
  let from = day.getTime() / 1000;
  if (loud && from - now < 2 * 86400) from += 7 * 86400;
  const time = (id, label, at, hint) => field(start + id, label, { type: "datetime-local", required: true, value: forInput(at) }, hint);
  const send = (event) => { event.preventDefault(); run(async () => {
    const notice = { title: typed(start + "title"), text: typed(start + "text"),
      starts: fromInput(start + "from"), ends: fromInput(start + "to") };
    const { id } = await act(loud ? "announce" : "wish", loud
      ? { ...notice, who: typed("loud-who"), answers_by: fromInput("loud-by") }
      : { ...notice, coins: typed("quiet-coins") });
    forget(start);
    location.hash = "#/notice/" + id;
    tell("It is on the wall.");
  }); };
  return h("form", { class: "paper big form " + (loud ? "yellow" : "sky"), onsubmit: send },
    h("h1", null, loud ? "I am going to be loud" : "I need quiet"),
    p(loud ? "The house answers in secret. Then you see one sum, and decide. Until you agree, nothing is paid."
      : "Your name does not appear. Neighbours who promise to keep quiet share your thank-you."),
    field(start + "title", "What is it?", { maxlength: 60, required: true, placeholder: loud ? "Birthday party" : "Exam on Friday" }),
    loud && field("loud-who", "Who are you?", { maxlength: 40, required: true, placeholder: "Lena, second floor" }, "The house should know whose notice this is."),
    field(start + "text", "A few words (you may leave this empty)", { tag: "textarea", rows: 3, maxlength: 400 }),
    h("div", { class: "two" }, time("from", "Begins", from), time("to", "Ends", from + (loud ? 5 : 6) * 3600,
      loud ? "After this hour the meter can run." : "")),
    loud ? time("by", "Answers close", from - 26 * 3600)
      : field("quiet-coins", "Your thank-you, in coins", { type: "number", min: 0, max: wall.house.cap * 10, step: 1, required: true, value: 5, inputmode: "numeric" },
        `You have ${coins(wall.me.coins)}. It may be 0.` + (wall.house.pot ? ` ${coins(wall.house.pot)} from an earlier broken quiet are added.` : "")),
    h("div", { class: "row" }, h("button", { type: "submit", class: "main" }, "Put it on the wall"),
      link("wall", "Leave it")));
}

const KINDS = { "paid in": "paid in", "taken out": "sent to a wallet", "came back": "came back, not sent",
  "laid down": "laid down", "back to you": "came back to you", "for your patience": "for your patience",
  overtime: "your share of overtime", "for keeping quiet": "for keeping quiet" };

function letterboxPage() {
  const { me, house } = wall;
  const copy = (text) => button("Copy", async () => { await navigator.clipboard.writeText(text); tell("Copied."); }, "small");
  return [
    h("div", { class: "brass" }, h("h1", null, "Your letterbox"),
      h("p", { class: "price" }, coins(me.coins)),
      p("What your patience brings in pays for your own loud evenings, or goes to your own wallet.")),
    h("div", { class: "boxes" },
      h("section", null, h("h2", null, "Put coins in"),
        house.trial && [button(`Take 60 worthless coins`, () => act("coins"), "main"),
          p(me.coming ? `${coins(me.coming)} are on their way. This takes a few seconds.` : "They arrive as a real payment on a private Monero chain on this computer.")],
        p("From any Monero wallet, pay to this address. It belongs to your flat alone and says nothing about you. 1 coin is 0.01 XMR."),
        h("code", null, me.address), h("div", { class: "row" }, copy(me.address),
          button("Show as a picture", async () => { ({ picture } = await act("picture")); }, "small")),
        picture && h("img", { src: picture, class: "code", alt: "The address above as a QR code" })),
      h("section", null, h("h2", null, "Take coins out"),
        h("form", { onsubmit: (event) => { event.preventDefault(); run(async () => {
          await act("take out", { address: typed("out") }); delete drafts.out;
          tell("Sent. Your wallet shows it in a minute or two, and frees it after about twenty.");
        }); } },
          field("out", "Address of your Monero wallet", { required: true, spellcheck: "false", autocomplete: "off" },
            "Everything in the letterbox is sent, less a small network fee."),
          house.trial && button("Fill in the trial’s own outside wallet", async () => {
            drafts.out = (await act("outside")).address; }, "small"),
          h("button", { type: "submit" }, "Send everything")),
        p("Monero is money like cash on the internet: it needs no bank and no name, and nobody can look up who paid whom. That is why it is used here. A free wallet is Feather on a computer or Cake Wallet on a phone.")),
      h("section", null, h("h2", null, "What came and went"),
        me.lines.length ? h("ul", { class: "lines" }, me.lines.map((line) => h("li", null,
          h("b", null, (line.amount > 0 ? "+" : "−") + Math.round(Math.abs(line.amount) * 100) / 100), " ", KINDS[line.kind] || line.kind,
          line.title && ": " + line.title, " ", h("small", null, moment(line.at))))) : p("Nothing yet.")),
      h("section", null, h("h2", null, "Your key"),
        p("This browser holds the only key to your letterbox. If its data is deleted, the coins are lost. Keep this link somewhere safe; it also opens your flat on another device. Whoever has it can take your coins."),
        button("Copy the link with my key", async () => {
          await navigator.clipboard.writeText(location.origin + "/#/key/" + localStorage.getItem(KEY));
          tell("Copied. Keep it like a door key.");
        }))),
  ];
}

function rulesPage() {
  const part = (title, ...text) => h("section", null, h("h2", null, title), text.map((each) => p(each)));
  return h("div", { class: "rules" }, h("h1", null, "How it works"),
    part("When you are going to be loud", "Put up a notice with your name and the hours. Every flat says in secret what it costs them, from “fine by me” to the highest price of your house. When answers close, you see one sum. You agree, or you change your plans, or you leave it: then nobody pays.",
      "If you agree, you also lay down a deposit as high as the price. It comes back two hours after the agreed end."),
    part("When it gets late", "After the agreed end, every neighbour has a button: still loud. When two flats have pressed it within the same half hour, that half hour costs a part of the deposit: 10 percent, then 20, 30 and 40. All neighbours share it alike, so a false alarm brings you no more than it brings everybody else."),
    part("When you need quiet", "Ask without giving your name, and add a thank-you if you like. Those who promise share it. If it was loud all the same, the coins wait for the next person who asks for quiet."),
    part("What others can see", "Whoever puts up a notice sees the sum, never single answers, how many asked for something, or who has answered. No sum is named if fewer than three flats answered. The others see only whether there is an agreement. Answers are erased once a notice is over; what you were paid stays in the list in your letterbox, which only your key opens.",
      "Whoever runs the program for your house could look into its records. They would find prices, and later payments, beside a random number and not beside a name, as long as the slips were shuffled. They also keep the coins in the letterboxes, so it should be somebody the house trusts, and nobody should keep much in there.",
      "If all your neighbours put their heads together, they can work out your answer. No program can prevent that."),
    part("Why Monero", "A bank transfer or a payment app would name the neighbour who took the money, and in one house that is the whole secret. Monero names neither side and shows no amounts."),
    part("What it is not", "An agreement here replaces no law and no lease. Everybody may still ring the bell or call for help, and nobody has to answer. Hours of rest hold, whatever was paid."),
    p(localStorage.getItem(KEY) ? link("wall", "To the wall", "button") : link("", "To the first page", "button")));
}

function buildPage() {
  if (slips) return h("div", { class: "print" },
    h("div", { class: "noprint" }, h("h1", null, "One slip for each letterbox"),
      p("Print this page now: the slips are shown only once. Cut them, fold them, and shuffle them, so that not even you know which flat has which. Put one in every letterbox, and draw your own from the same pile."),
      h("div", { class: "row" }, h("button", { type: "button", class: "main", onclick: () => print() }, "Print the slips"),
        button("I have them, clear this page", () => { slips = null; location.hash = "#/"; }))),
    h("ul", { class: "slips" }, slips.map(({ code, picture: image }) => h("li", null,
      h("img", { src: image, alt: "" }), h("div", null, h("b", null, "For one flat in this house"),
        p("What does the next party cost you? Say so in secret, and be paid."),
        h("code", null, location.origin + "/#/slip/" + code), h("small", null, "Works once. Then the key is in your browser."))))));
  return h("form", { class: "paper big form white", onsubmit: (event) => { event.preventDefault(); run(async () => {
    ({ slips } = await post("build", { name: typed("b-name"), flats: typed("b-flats"), cap: typed("b-cap") }));
  }); } },
    h("h1", null, "Set it up for your house"),
    p("You get a page of slips, one for each flat. There are no accounts and no names."),
    field("b-name", "Name of the house", { maxlength: 40, required: true, placeholder: "8 Elm Street" }),
    field("b-flats", "Number of flats", { type: "number", min: 5, max: 24, required: true, value: 8 }, "From 5 to 24. In a smaller house a sum would give people away."),
    field("b-cap", "Highest price a flat can ask for one notice, in coins", { type: "number", min: 1, max: 100, required: true, value: 10 }, "1 coin is 0.01 XMR. This keeps one flat from blocking everybody."),
    h("p", null, h("b", null, "For now this program answers on this computer only"), ", so slips for real neighbours will not work until somebody hosts it for the house."),
    h("button", { type: "submit", class: "main" }, "Make the slips"));
}

const slipPage = (code) => h("div", { class: "paper big yellow" }, h("h1", null, "A slip from your letterbox"),
  p("It gives you one voice in your house. Nobody knows which flat it went to."),
  localStorage.getItem(KEY) && p(h("b", null, "This browser already has a flat. "), "If you go on, its key is replaced. Copy it in “Your letterbox” first."),
  button("Open the door", async () => { const { key } = await post("enter", { slip: code }); enter(key); }, "main"));

const keyPage = (key) => h("div", { class: "paper big yellow" }, h("h1", null, "The key to a flat"),
  p("Use it in this browser?"), localStorage.getItem(KEY) && localStorage.getItem(KEY) !== key
    && p("It replaces the key that this browser has now."),
  button("Open the door", () => enter(key), "main"));

document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();  // the part of the address after # says which page this is
  main.focus();
});
addEventListener("hashchange", async () => {
  picture = null;
  await refresh(true);
  scrollTo(0, 0);
  main.focus({ preventScroll: true });
});
await refresh(true);
setInterval(() => { if (!busy && !document.hidden) refresh(); }, 3000);
