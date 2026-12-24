import { ask, el, marks, minutes, prose } from "./common.js";

const code = location.pathname.split("/")[2], base = `/api/t/${code}`;
const main = document.getElementById("main"), top_ = document.getElementById("top"), sheet = document.getElementById("sheet"), trouble = document.getElementById("trouble");
let view = null, shelf = null, shown = "", lamp = null, spoken = -1, asked = "";

const levels = [[3, "Anything", ""], [2, "Short pieces", "a few sentences at a time, no very long words"], [1, "First sentences", "one short sentence with easy words, in large letters"]];
const seat = (id) => view.seats.find((s) => s.id === id);
const mine = () => view.seats.filter((s) => s.mine);
const complain = (text) => { trouble.textContent = text || ""; trouble.hidden = !text; };

/** Does one thing at the table; the table then tells every phone what has changed. */
async function act(what, body = {}) {
  complain();
  try { return await ask(`${base}/${what}`, body); } catch (error) { complain(error.message); return null; }
}

function open_(title, ...inside) {
  sheet.replaceChildren(el("h2", {}, title), ...inside.filter(Boolean), el("p", { style: "margin:1.2em 0 0" }, el("button", { class: "quiet", onclick: () => sheet.close() }, "Close")));
  if (!sheet.open) sheet.showModal();
}
sheet.addEventListener("click", (e) => { if (e.target === sheet) sheet.close(); });

// sitting down

function chair(extra) {
  const name = el("input", { name: "name", required: true, maxlength: 24, autocomplete: "off", placeholder: extra ? "Mila" : "Your name" });
  const words = el("input", { type: "checkbox", name: "words" });
  const form = el("form", {}, el("label", {}, "Name", name),
    el("fieldset", {}, el("legend", {}, extra ? "What can they read aloud?" : "What can you read aloud?"), levels.map(([level, title, about]) =>
      el("label", { class: "level" }, el("input", { type: "radio", name: "level", value: level, checked: level === 3 }), el("span", {}, title, el("small", {}, about))))),
    el("label", { class: "check" }, words, el("span", {}, "Show the words while others read. For anyone who hears badly, or is learning the language.")),
    el("button", {}, extra ? "Sit down here" : "Sit down"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = { name: name.value, level: Number(new FormData(form).get("level")), words: words.checked };
    let told = await act("sit", body);
    if (told?.taken && confirm(`${told.taken} already sits here. Is that the same person, now on this phone?`)) told = await act("sit", { ...body, mine: true });
    if (told && !told.taken) sheet.close();
  });
  return form;
}

function sitting() {
  const title = view.story ? `We are reading ${view.story.title}.` : "A table is laid.";
  return el("section", { class: "card strip" }, el("h1", {}, title),
    view.seats.length ? el("p", {}, `${view.seats.map((s) => s.name).join(", ")} ${view.seats.length > 1 ? "are" : "is"} here.`) : el("p", {}, "You are the first. Sit down, then call the others."), chair());
}

// the round table

function round(lit, middle, tools) {
  const all = view.seats, first = Math.max(0, all.findIndex((s) => s.mine));
  const box = el("div", { class: "round" }, el("p", {}, middle));
  all.forEach((_, n) => {
    const s = all[(first + n) % all.length], turn = Math.PI / 2 + n * 2 * Math.PI / all.length;
    const x = 50 + 40 * Math.cos(turn), y = 50 + 42 * Math.sin(turn), on = s.id === lit;
    if (on) { box.style.setProperty("--x", `${x}%`); box.style.setProperty("--y", `${y}%`); box.style.setProperty("--glow", ".5"); }
    box.append(el("div", { class: on ? "chair lit" : "chair", style: `left:${x}%;top:${y}%` }, el("b", {}, s.name),
      el("small", {}, s.computer ? "computer reader" : s.level === 1 ? "first sentences" : s.level === 2 ? "short pieces" : s.mine && !tools ? "this phone" : ""),
      tools && el("button", { class: "plain", "aria-label": `${s.name} gets up`, onclick: () => act("leave", { seat: s.id }) }, "gets up")));
  });
  return box;
}

// before reading

async function chooseStory() {
  shelf ??= (await ask("/api/shelf")).stories;
  open_("What shall we read?", ...shelf.map((s) => el("button", { class: "choice", onclick: async () => { if (await act("story", { story: s.id })) sheet.close(); } },
    el("b", { lang: s.language }, s.title), el("span", {}, `${s.author}. ${minutes(s.minutes)}. ${s.note}`))),
  el("button", { class: "choice", onclick: ownText }, el("b", {}, "A text of our own"), el("span", {}, "A child’s story, grandmother’s letters, a chapter you have as text")));
}

function ownText() {
  const title = el("input", { maxlength: 80, placeholder: "What is it called?" }), text = el("textarea", { required: true, placeholder: "Paste the text here." });
  const form = el("form", {}, el("p", {}, "Where the text says who speaks, as in “Come in!” said Anna, that person becomes a part. All other speech is read by whoever tells the story."),
    el("label", {}, "Title", title), el("label", {}, "Text", text),
    el("p", {}, "The text is kept with this table and cleared with it. Paste only what you may share with those who sit here."), el("button", {}, "Put it on the table"));
  form.addEventListener("submit", async (e) => { e.preventDefault(); if (await act("own", { title: title.value, text: text.value })) sheet.close(); else sheet.close(); });
  open_("A text of our own", form);
}

function lengths() {
  const left = view.left.story, some = [5, 10, 20, 40].filter((m) => m < left * 0.8);
  return el("div", { class: "row" }, some.map((m) => el("button", { onclick: () => act("start", { minutes: m }) }, `${m} minutes`)),
    el("button", { class: some.length ? "quiet" : "", onclick: () => act("start", {}) }, `To the end (${minutes(left)})`));
}

function invite() {
  return el("div", { class: "invite" }, el("img", { src: `${base}/qr`, alt: "Square code with the address of this table" }),
    el("div", {}, "This table is called", el("b", {}, code), el("p", {}, "The others point their camera here, or open this address: ", el("a", { href: location.href }, location.host + location.pathname))));
}

function gather() {
  const story = view.story, people = view.people || [];
  const left = el("div", {}, round(null, el("span", {}, view.seats.length === 1 ? "Who else reads?" : `${view.seats.length} readers`), true),
    el("div", { class: "row", style: "justify-content:center;margin-top:14px" },
      el("button", { class: "quiet", onclick: () => open_("Someone else reads from this phone", chair(true)) }, "Add someone on this phone"),
      el("button", { class: "quiet", onclick: () => act("computer") }, "Add a computer reader")), invite());
  if (!story) return el("div", { class: "gather" }, left, el("div", {}, el("section", { class: "paper" }, el("h1", {}, "What shall we read?"), el("p", { class: "by" }, "Ten stories lie ready, from seven minutes to nearly four hours."),
    el("button", { onclick: chooseStory }, "Look at the shelf"))));
  const papers = [el("section", { class: "paper" }, el("h1", { lang: story.language }, story.title), el("p", { class: "by" }, [story.author, story.note].filter(Boolean).join(". ")),
    view.left ? el("div", {}, el("h2", {}, "About how long tonight?"), lengths()) : el("p", { class: "trouble" }, "Somebody has to sit down who can read anything."),
    el("p", { style: "margin:1em 0 0" }, el("button", { class: "plain", onclick: chooseStory }, "Read something else")))];
  if (people.length) papers.push(el("section", { class: "paper" }, el("h2", {}, "Who is who"), el("p", {}, "This is a proposal. Give a part to somebody who wants it."),
    el("ul", { class: "cast" }, people.slice(0, 12).map((p) => el("li", {}, el("span", { lang: story.language }, p.name, el("small", {}, p.note)),
      el("select", { "aria-label": `Who reads ${p.name}`, onchange: (e) => act("wish", { who: p.id, seat: e.target.value }) },
        view.seats.map((s) => el("option", { value: s.id, selected: s.id === p.seat }, s.name)))))),
    people.length > 12 && el("p", {}, `And ${people.length - 12} smaller parts.`)));
  return el("div", { class: "gather" }, left, el("div", {}, papers));
}

// reading

function again(listener) {
  return el("button", { class: listener ? "quiet" : "plain", onclick: () => act("again", { seat: (listener || seat(view.now.seat)).id }) }, listener ? "Say that again, please" : "What was before me?");
}

function whoSays(piece) {
  return piece.who ? el("p", { class: "who", lang: view.story.language }, piece.who.name) : null;
}

function strip(piece, repeat) {
  const reader = seat(piece.seat), several = mine().length > 1, language = view.story.language;
  return el("div", { class: "turn" }, piece.first && !repeat && piece.part ? el("p", { class: "part" }, piece.part) : null,
    el("div", { class: "strip rise" },
      view.again && el("p", { class: "asked" }, repeat || view.again.by !== reader.name ? `${view.again.by} did not hear that. Once more, please.` : "Listen: the one before you was asked to read it once more."),
      view.again?.piece && !repeat && el("p", { class: "heard", lang: language }, marks(view.again.piece.text, language).replaceAll("_", "")),
      several && el("p", { style: "margin:0;font-weight:700" }, `${reader.name}, it is your turn`),
      el("h1", { lang: language }, piece.who ? piece.who.name : "You tell the story"), piece.who?.note && el("p", { class: "note", lang: language }, piece.who.note),
      piece.heard ? el("p", { class: "heard", lang: language }, "… ", marks(piece.heard, language)) : el("p", { class: "heard", hidden: true }),
      el("div", { style: piece.heard ? "" : "margin-top:1.2em" }, prose(piece.text, language, reader.level === 1)),
      repeat ? el("p", { class: "done" }, "When you have read it again, the next reader goes on.")
        : el("div", { class: "done" }, el("button", { id: "done", onclick: () => act("done", { pos: piece.pos }) }, "Done"), piece.pos > 0 && again(null))));
}

function listening(now) {
  const reader = seat(now.seat), next = view.next && seat(view.next.seat), words = now.text;
  const me = mine().find((s) => s.id !== now.seat);
  return el("div", { class: "listen" }, round(now.seat, el("span", {}, `${reader.name} reads`)),
    now.computer && el("p", { class: "computer" }, "Nobody says this aloud, because a computer reads it. So here are the words."),
    words ? el("div", { class: "words" }, whoSays(now), prose(words, view.story.language)) : null,
    el("div", { class: "cue" }, next ? el("span", {}, mine().length > 1 ? `${next.name} is next. Listen for` : "You are next. Listen for", el("q", { lang: view.story.language }, marks(view.next.cue, view.story.language))) : words ? "" : "Listen."),
    el("div", { class: "row", style: "justify-content:center" }, now.computer ? el("button", { class: "quiet", onclick: () => act("done", { pos: now.pos }) }, "Go on") : again(me)));
}

function reading() {
  const now = view.now, back = view.again?.piece;
  if (back && seat(back.seat)?.mine) return strip(back, true);
  return seat(now.seat)?.mine ? strip(now) : listening(now);
}

function tableMenu() {
  open_("At this table", el("ul", { class: "people" }, view.seats.map((s) => el("li", {}, `${s.name}${s.computer ? ", computer reader" : ""}`,
    el("button", { class: "plain", onclick: async () => { if (await act("leave", { seat: s.id })) sheet.close(); } }, "goes to bed")))),
  el("p", {}, "Whoever goes leaves what they have not read yet to the others. Whoever comes gets a share."),
  el("div", { class: "row" }, el("button", { class: "quiet", onclick: () => open_("Someone else reads from this phone", chair(true)) }, "Add someone on this phone"),
    el("button", { class: "quiet", onclick: () => act("back").then(() => sheet.close()) }, "Go back one piece"),
    el("button", { onclick: () => act("rest").then(() => sheet.close()) }, "Stop for tonight")),
  view.seats.some((s) => s.computer) && "speechSynthesis" in window && el("label", { class: "check", style: "margin-top:1em" },
    el("input", { type: "checkbox", checked: view.speaker, onchange: (e) => act("speak", { on: e.target.checked }) }), el("span", {}, "This phone speaks for the computer readers, if it has a voice")),
  mine()[0] && el("label", { class: "check" }, el("input", { type: "checkbox", checked: mine()[0].words, onchange: (e) => act("words", { seat: mine()[0].id, words: e.target.checked }) }),
    el("span", {}, "Show me the words while others read")), invite());
}

// afterwards

function day(text) { return new Date(`${text}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }); }

function playbill() {
  const bill = view.bill, end = view.phase === "end", story = view.story;
  return el("section", { class: "bill strip" }, el("p", { class: "fell", style: "margin:0" }, `${bill.days.length > 1 ? "On " + bill.days.length + " evenings, the last on" : "On"} ${day(bill.days.at(-1))} was read aloud at this table`),
    el("h1", { lang: story.language }, story.title), story.author && el("p", { class: "fell" }, "by ", story.author),
    el("p", {}, end ? `From the first word to the last, in about ${minutes(bill.minutes)}.` : `The first ${minutes(bill.minutes)} of it. ${minutes(view.left.story)} are left.`),
    el("hr", { class: "rule" }), el("dl", {}, bill.rows.map((r) => el("div", {}, el("dt", { lang: story.language }, r.parts.length ? r.parts.slice(0, 5).join(", ") + (r.parts.length > 5 ? " and others" : "") : "Told the story"),
      el("dd", {}, r.name, el("small", {}, `${r.computer ? "computer reader, " : ""}${r.words} words`))))), el("hr", { class: "rule" }),
    end ? el("p", { class: "fell" }, "Now the book may be opened.") : view.last && el("p", { class: "fell" }, view.last.part ? "A part ends here." : `Next time begins after the last words of ${seat(view.last.seat)?.name ?? "one who has left"}.`),
    el("div", { class: "actions" }, end ? [el("button", { onclick: openBook }, "Open the book"), el("button", { class: "quiet", onclick: chooseStory }, "Read something else"), el("button", { class: "quiet", onclick: () => print() }, "Print this page")]
      : [el("button", { onclick: () => act("start", { minutes: 5 }) }, "Just five more minutes"), el("button", { class: "quiet", onclick: () => open_("About how long this time?", lengths()) }, "Read on for longer")]),
    !view.paid && el("p", { style: "margin:1.6em 0 0" }, `This table is cleared ${when(view.until)}. `, el("button", { class: "plain", onclick: till }, "Keep it")));
}

async function openBook() {
  try {
    const book = await ask(`${base}/book`);
    const inside = [];
    book.pieces.forEach(([name, text, part], n) => {
      if (book.parts[part] && (n === 0 || book.pieces[n - 1][2] !== part)) inside.push(el("h2", {}, book.parts[part]));
      inside.push(el("div", {}, el("i", {}, n && book.pieces[n - 1][0] === name && book.pieces[n - 1][2] === part ? "" : name), prose(text, view.story.language)));
    });
    main.querySelector(".book")?.remove();
    main.append(el("section", { class: "book" }, el("h1", {}, book.title), el("p", {}, book.author), ...inside, book.source && el("p", { style: "margin-top:2em" }, `Text: ${book.source}.`)));
    main.querySelector(".book").scrollIntoView();
  } catch (error) { complain(error.message); }
}

// keeping the table

const when = (seconds) => new Date(seconds * 1000).toLocaleString("en-GB", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

async function till() {
  await act("address");
  let drawn = "";
  const draw = async () => {
    const t = await ask(`${base}/till`);
    if ((sheet.open && !sheet.querySelector("[data-till]")) || drawn === JSON.stringify(t)) return; // what is in use is not redrawn
    drawn = JSON.stringify(t);
    const pay = async (all) => { if (await act("practice", { all })) told.textContent = "Sent. It is on its way."; else told.textContent = trouble.textContent; };
    const told = el("p", { role: "status" }, t.coming ? `${t.coming} XMR are on their way. They count as soon as the network has written them down.` : "");
    open_("Keep this table", el("div", { "data-till": true },
      el("p", {}, `${view.paid ? "It is kept until" : "It is free until"} ${when(t.until)}.`),
      el("p", {}, `${t.price} XMR keep it for ${t.days} days: your place in the story, who is who, and your own texts. Less buys fewer days, more buys more, and what comes late still counts. This is an example price.`),
      t.till === "closed" ? el("p", {}, "This copy of All Ears takes no money. Every table is free for a day.")
        : !t.address ? el("p", {}, t.till === "open" || t.till === "opening" ? "The till is opening. That takes up to a minute after the start; this page goes on by itself." : t.till)
          : [el("div", { class: "pay" }, el("img", { src: `${base}/payqr`, alt: "Square code for a Monero wallet" }), el("div", {}, el("p", { class: "address" }, t.address), el("p", {}, "Send Monero to this address. It belongs to this table alone."))),
            el("p", { class: "row" }, el("button", { onclick: () => pay(true) }, `Pay ${t.price} with practice coins`), el("button", { class: "quiet", onclick: () => pay(false) }, "Pay too little")), told],
      t.paid.length ? el("p", {}, "Received: ", t.paid.map((p) => `${p.amount} XMR for ${p.days} days`).join(", "), ".") : null));
  };
  sheet.replaceChildren(el("div", { "data-till": true }));
  if (!sheet.open) sheet.showModal();
  await draw();
  const again_ = setInterval(() => { if (sheet.open && sheet.querySelector("[data-till]")) draw().catch((e) => complain(e.message)); else clearInterval(again_); }, 2500);
}

// showing it

function head() {
  const at = view.phase === "read";
  return [el("a", { href: "/" }, "All Ears"), el("span", {}, at && el("span", { style: "font-size:.9rem;margin-right:8px" }, `${minutes(view.left.tonight)} left`),
    at ? el("button", { class: "plain", onclick: tableMenu }, "The table") : mine().length > 0 && el("button", { class: "plain", onclick: till }, view.paid ? "Kept" : "Keep this table"))];
}

async function wake(on) {
  try {
    if (on && !lamp && "wakeLock" in navigator && document.visibilityState === "visible") { lamp = await navigator.wakeLock.request("screen"); lamp.addEventListener("release", () => { lamp = null; }); }
    if (!on && lamp) lamp.release();
  } catch { lamp = null; } // the phone may refuse, for example when its battery is low; reading works without
}
document.addEventListener("visibilitychange", () => wake(view?.phase === "read"));

function speak() {
  const now = view.now;
  if (!view.speaker || !now?.computer || spoken === now.pos) return;
  spoken = now.pos;
  speechSynthesis.cancel();
  const voice = new SpeechSynthesisUtterance(now.text.replaceAll("_", ""));
  voice.lang = view.story.language === "de" ? "de-DE" : "en-GB";
  voice.pitch = 0.8 + 0.2 * view.seats.filter((s) => s.computer).findIndex((s) => s.id === now.seat);
  voice.onend = () => act("done", { pos: now.pos });
  speechSynthesis.speak(voice);
}

function show() {
  const me = mine(), turn = view.phase === "read" && seat((view.again?.piece ?? view.now)?.seat)?.mine;
  document.body.className = me.length && view.phase === "read" && !turn ? "night" : "cloth";
  document.title = turn ? "Your turn" : "All Ears";
  top_.replaceChildren(...head());
  main.replaceChildren(!me.length ? sitting() : view.phase === "gather" ? gather() : view.phase === "read" ? reading() : playbill());
  const state = `${view.phase} ${view.now?.pos} ${view.again?.n}`;
  if (state !== shown && view.phase === "read" && me.length) {
    document.getElementById("live").textContent = turn ? "It is your turn to read." : view.next ? "You are next." : `${seat(view.now.seat).name} reads.`;
    if (turn) { document.getElementById("done")?.focus({ preventScroll: true }); scrollTo(0, 0); }
    if (turn && (view.now.pos !== asked)) { asked = view.now.pos; if (navigator.userActivation?.hasBeenActive) navigator.vibrate?.(120); }
  }
  if (view.phase !== "read") { spoken = -1; speechSynthesis?.cancel(); }
  shown = state;
  wake(view.phase === "read");
  speak();
}

async function follow() {
  for (;;) {
    try {
      const news = await ask(`${base}?since=${view?.version ?? 0}`);
      if (news.phase) { view = news; complain(); show(); }
    } catch (error) {
      if (error.missing) { main.replaceChildren(el("section", { class: "card strip" }, el("h1", {}, "This table is not here"), el("p", {}, error.message), el("a", { class: "button", href: "/" }, "To the front page"))); return; }
      complain(error.message);
      await new Promise((r) => setTimeout(r, 2500));
    }
  }
}
follow();
