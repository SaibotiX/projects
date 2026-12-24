"use strict";
const $ = id => document.getElementById(id);
const POLL = 3000;
const SCREENS = ["home", "room", "talk", "slip"];

// Text reaches the page only through here, as text and never as markup.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
// A row of small facts and buttons; each fact is a piece of its own, so that they keep apart.
const foot = (...parts) => el("div", { className: "foot" }, ...parts.map(p =>
  typeof p === "string" ? el("span", { textContent: p }) : p));

// ---- what stays in this browser

const kept = {
  calls: () => JSON.parse(localStorage.getItem("calls") || "[]"),
  save: calls => localStorage.setItem("calls", JSON.stringify(calls.slice(0, 200))),
  call: token => kept.calls().find(c => c.token === token) || {},
  change(token, what) {
    const calls = kept.calls(), at = calls.findIndex(c => c.token === token);
    if (at < 0) calls.unshift({ token, ...what }); else Object.assign(calls[at], what);
    kept.save(calls);
  },
};
let token = sessionStorage.getItem("token");
const blocked = new Set(JSON.parse(sessionStorage.getItem("blocked") || "[]"));

// While the slip is filled in, news from the line must not take the page away.
let closing = false, slipPlan = null;
let room = null, roomAt = 0, timer = null, drawn = {}, answeredBefore = null;

// ---- talking to the server

async function call(name, body = {}) {
  let reply;
  try {
    reply = await fetch("/api/" + name, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("No connection to this site. Stay on the phone; the page tries again by itself.");
  }
  const result = await reply.json();
  if (!reply.ok) throw Object.assign(new Error(result.error), { refused: true });
  return result;
}

function complain(error) {
  $("error").textContent = error ? error.message : "";
  $("error").hidden = !error;
}

// One thing a caller does; the answer is the room as it is now. True when it worked.
async function act(name, body = {}) {
  try {
    const asked = token, seen = await call(name, { token, ...body });
    if (asked !== token) return false;
    complain(null);
    show(seen);
    return true;
  } catch (error) {
    complain(error);
    return false;
  }
}

async function poll() {
  clearTimeout(timer);
  if (!token) return;
  try {
    const asked = token, seen = await call("room", { token });
    if (asked === token) { complain(null); show(seen); }
  } catch (error) {
    if (error.refused && /no longer known|is over/.test(error.message)) {
      leave();
      complain(error);
      return;
    }
    complain(error);
  }
  clearTimeout(timer);
  if (token) timer = setTimeout(poll, POLL);
}

async function enter(name, body) {
  try {
    const hour = new Date().getHours();
    const joined = await call(name, { hour, ...body });
    token = joined.token;
    sessionStorage.setItem("token", token);
    drawn = {}; answeredBefore = null;
    kept.change(token, { began: Date.now() - (body.already || 0) * 60000, practice: name === "practice" });
    complain(null);
    await poll();
    window.scrollTo(0, 0);
  } catch (error) { complain(error); }
}

function leave() {
  token = null; room = null; closing = false; slipPlan = null;
  sessionStorage.removeItem("token");
  clearTimeout(timer);
  music(false);
  home();
}

// ---- small helpers

const minutes = seconds => Math.max(0, Math.round(seconds / 60));
const some = (n, one, many = one + "s") => n + " " + (n === 1 ? one : many);
const now = () => room.now + (Date.now() - roomAt) / 1000 * room.speed;

function ago(at) {
  const m = minutes(now() - at);
  if (m < 1) return "just now";
  if (m < 90) return some(m, "minute") + " ago";
  if (m < 36 * 60) return some(Math.round(m / 60), "hour") + " ago";
  return some(Math.round(m / 1440), "day") + " ago";
}

function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds)), h = Math.floor(s / 3600);
  const two = n => String(n).padStart(2, "0");
  return (h ? h + ":" + two(Math.floor(s / 60) % 60) : Math.floor(s / 60)) + ":" + two(s % 60);
}

const person = who => el("span", {}, el("b", { textContent: who.wait === room.me.id ? "You" : who.name }), who.bot ? " " : null,
  who.bot ? el("span", { className: "tag", textContent: "played by the computer" }) : null);

function button(text, className, onclick) {
  return el("button", { type: "button", textContent: text, className, onclick });
}

function complaints(kind, item) {
  if (item.wait === room.me.id || item.bot) return null;
  return el("span", {},
    button("Report", "text", async e => {
      e.target.disabled = true;
      if (await act("report", { kind, id: item.id })) e.target.textContent = "Reported";
    }), " ",
    button("Block " + item.name, "text", () => {
      blocked.add(item.wait);
      sessionStorage.setItem("blocked", JSON.stringify([...blocked]));
      drawn = {};
      show(room);
    }));
}

// Draws a part only when what it shows has changed, so that nothing jumps under a finger.
function draw(id, value, make) {
  const key = JSON.stringify(value);
  if (drawn[id] === key) return;
  drawn[id] = key;
  $(id).replaceChildren(...[make()].flat().filter(Boolean));
}

function screen(name) {
  for (const s of SCREENS) $(s).hidden = s !== name;
}

// ---- the room

function show(seen) {
  room = seen;
  roomAt = Date.now();
  const mine = room.questions.filter(q => q.mine);
  const answers = mine.flatMap(q => q.answers).filter(a => a.wait !== room.me.id).length;
  if (answeredBefore !== null && answers > answeredBefore) {
    if ($("sound").checked) ring();
  }
  answeredBefore = answers;
  document.title = room.me.state === "waiting" && answers
    ? "Answered! You may be able to hang up" : "Ask for Me Too";
  kept.change(token, { number: room.number, company: room.company && room.company.company,
    state: room.me.state });

  if (closing) return;
  if (room.me.state === "waiting") waiting();
  else if (room.me.state === "talking") talking();
  else slip();
}

function waiting() {
  screen("room");
  const { company, me, practice } = room;
  $("who").textContent = company ? company.company : room.number;
  draw("who-more", [company, me.name, room.keys, !!practice], () => [
    practice ? "A practice hotline: half a minute passes in every second, and everybody else is played by the computer. "
      : company ? room.number + ". Named so by callers. " : "Nobody has named this line yet. ",
    "You are " + me.name + ". ",
    room.keys ? "People got through with the keys " + room.keys + ". " : "",
    company && company.id !== me.id && !practice ? button("Report the name", "text", () =>
      act("report", { kind: "company", id: company.id })) : null,
  ].filter(Boolean).map(x => typeof x === "string" ? document.createTextNode(x) : x));
  tick();
  $("estimate").textContent = forecast(room.estimate);
  $("more-times").hidden = room.hours.length < 2;
  draw("hours", room.hours, () => room.hours.map(h => el("p", { textContent:
    h.part + ": half were through within " + some(minutes(h.median), "minute") + " (" + h.calls + " calls)" })));
  const news = room.questions.find(q => q.mine && q.answers.some(a => a.wait !== room.me.id));
  $("news").hidden = !news;
  draw("news", news ? [news.text, news.answers[0].text] : [], () => news ? [
    el("b", { textContent: "Somebody asked for you: " }), document.createTextNode(news.text + " “" + news.answers[0].text + "” "),
    button("That settles it, I am hanging up", "", () => { slipPlan = { settled_by: news.answers[0].id }; slip(); })] : null);
  $("voice").hidden = !(practice && practice.ringing);
  $("music").hidden = !practice;
  questions();
  chat();
}

function forecast(e) {
  if (e.reached < 5) {
    return e.reached === 0
      ? "Nobody is known to have waited longer than you. Your call will be the measure for the next."
      : "Too few earlier calls to say how long it will take. Yours will help the next caller.";
  }
  const basis = " That is from " + e.reached + " calls that lasted as long as yours.";
  if (e.half === null) return "Most who got this far hung up before anyone answered, so how long it takes is unknown." + basis;
  return "Of those who got this far, half were through within " + some(Math.max(1, minutes(e.half)), "more minute")
    + (e.most !== null ? ", and one in five waited longer than " + minutes(e.most) + " more." : ".") + basis;
}

function tick() {
  if (!room || room.me.state !== "waiting" || $("room").hidden) return;
  $("waited").textContent = clock(now() - room.me.started);
  const here = room.here.filter(h => !blocked.has(h.id))
    .map(h => ({ ...h, me: h.id === room.me.id, minutes: (now() - h.started) / 60 }));
  cord($("cord"), here, room.answered_after.map(s => s / 60));
  company(here.filter(h => !h.me));
}

// The cord: everybody on hold hangs where their minutes have brought them; the marks below it are
// the earlier callers who got through after so long.
function cord(box, here, marks) {
  const wide = Math.max(280, box.clientWidth), left = 14, right = wide - 14;
  const usual = [...marks].sort((a, b) => a - b).slice(0, Math.ceil(marks.length * .95));
  const end = Math.ceil(Math.max(60, ...here.map(h => h.minutes + 5), ...usual) / 15) * 15;
  const x = m => left + Math.min(1, m / end) * (right - left);
  const placed = [...here].sort((a, b) => b.me - a.me || a.started - b.started).reduce((done, h) => {
    const r = h.me ? 15 : 11, px = Math.min(right - r, Math.max(left + r, x(h.minutes)));
    let level = 0;
    while (level < 3 && done.some(p => p.level === level && Math.abs(p.px - px) < 28)) level++;
    return [...done, { h, r, px, level }];
  }, []);
  const y = 58 + 26 * Math.max(0, ...placed.map(p => p.level));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const add = (tag, attributes, text = "") => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v);
    node.textContent = text;
    svg.append(node);
  };
  let coil = "M" + left + " " + y;
  for (let turn = 0; ; turn += .35) {
    const cx = left + turn * 1.75 + 5 * Math.sin(turn);
    if (cx > right) break;
    coil += "L" + cx.toFixed(1) + " " + (y - 7 + 7 * Math.cos(turn)).toFixed(1);
  }
  add("path", { d: coil, fill: "none", stroke: "#bfe3cf", "stroke-width": 2, "stroke-linejoin": "round" });
  for (const m of marks) {
    if (m <= end) add("rect", { x: x(m) - 1, y: y + 10, width: 2, height: 13, fill: "#ffc928", opacity: .55 });
  }
  for (let m = 0; m <= end; m += wide < 600 ? 30 : 15) {
    add("text", { x: x(m), y: y + 42, fill: "#bfe3cf", "font-size": 14,
      "text-anchor": m === 0 ? "start" : m === end ? "end" : "middle" }, m + (m === 0 ? " min" : ""));
  }
  for (const { h, r, px, level } of placed) {
    const py = y - 32 - level * 26, talks = h.state === "talking";
    add("line", { x1: px, x2: px, y1: py + r, y2: y - 12, stroke: "#bfe3cf", "stroke-width": 1.5 });
    add("circle", { cx: px, cy: py, r,
      fill: h.me ? "#ffc928" : talks ? "#e8501f" : h.away ? "#4d8072" : "#e4efe6" });
    add("text", { x: px, y: py + 5, "text-anchor": "middle", "font-size": h.me ? 13 : 14, "font-weight": 700,
      fill: talks ? "#fff" : "#0a2b26" }, h.me ? "you" : h.name.split(" ").pop()[0]);
  }
  svg.setAttribute("viewBox", "0 0 " + wide + " " + (y + 48));
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Who is on hold and for how long.");
  box.replaceChildren(svg);
}

function company(others) {
  const text = h => h.name + (h.state === "talking" ? " (talking to somebody!)"
    : " " + Math.round(h.minutes) + " min" + (h.away ? " (looking away)" : ""));
  $("with").textContent = (others.length
    ? "With you: " + others.slice(0, 12).map(text).join(", ") + (others.length > 12 ? " and " + (others.length - 12) + " more" : "") + "."
    : "Nobody else from this line is here at the moment. Leave your question anyway: the next caller takes it along.")
    + (room.answered_after.length ? " Each yellow mark is an earlier caller who got through." : "");
}

function questions() {
  const visible = room.questions.filter(q => !blocked.has(q.wait));
  const suggestions = room.practice ? room.practice.suggested : [];
  const asked = visible.filter(q => q.wait === room.me.id).length;
  $("suggested").hidden = !suggestions.length || asked > 0;
  draw("suggested", suggestions, () => suggestions.map(s => button(s, "", () => act("ask", { text: s }))));

  const open = visible.filter(q => !q.answers.length);
  draw("open", open.map(q => ({ ...q, ago: ago(q.at) })), () => open.length ? open.map(q => {
    const carrier = room.here.find(h => h.id === q.carrier);
    return el("li", {}, el("p", { className: "ask-text", textContent: q.text }),
      foot(person(q), ago(q.at),
        q.wants > 1 ? some(q.wants, "person wants", "people want") + " to know" : null,
        carrier ? el("b", { textContent: carrier.name + " has it on the phone right now" }) : null,
        q.mine ? null : button("Me too", "green", () => act("want", { id: q.id })),
        complaints("question", q)));
  }) : el("li", { className: "none", textContent: "No open question. Ask yours." }));

  const told = visible.filter(q => q.answers.some(a => !blocked.has(a.wait)));
  draw("told", told.map(q => ({ ...q, ago: q.answers.map(a => ago(a.at)) })), () => told.length
    ? told.map(q => el("li", {}, el("p", { textContent: q.text }),
        ...q.answers.filter(a => !blocked.has(a.wait)).map(a => el("div", {},
          el("p", { className: "said", textContent: "“" + a.text + "”" }),
          foot(el("span", {}, "told to ", person(a)), ago(a.at),
            a.same ? a.same + " heard the same" : null, a.otherwise ? a.otherwise + " heard otherwise" : null,
            a.settled ? some(a.settled, "person", "people") + " could hang up" : null,
            a.wait === room.me.id ? null : button("That settles it, I am hanging up", "", () => {
              slipPlan = { settled_by: a.id };
              slip();
            }), complaints("answer", a))))))
    : el("li", { textContent: "Nothing yet. The first who gets through writes it here." }));
}

function chat() {
  const lines = room.chat.filter(c => !blocked.has(c.wait)), box = $("chat");
  const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 60;
  draw("chat", lines, () => lines.length ? lines.map(c => el("li", { className: c.wait === room.me.id ? "own" : "" },
    el("div", { className: "head" }, person(c), complaints("chat", c)), el("p", { textContent: c.text })))
    : el("li", { className: "none", textContent: "Quiet so far. What music do they play you?" }));
  if (atEnd) box.scrollTop = box.scrollHeight;
}

// ---- somebody picked up

function talking() {
  if ($("talk").hidden) {
    music(false);
    $("notes").value = kept.call(token).said || "";
    screen("talk");
    window.scrollTo(0, 0);
  }
  $("after").textContent = "Through after " + some(minutes(room.me.waited), "minute") + ".";
  const visible = room.questions.filter(q => !blocked.has(q.wait));
  const carried = visible.filter(q => q.carrier === room.me.id
    || q.answers.some(a => a.wait === room.me.id));
  draw("carry", carried.map(q => [q.id, q.answers.length]), () => carried.length ? carried.map(card)
    : el("li", { textContent: "Nobody has left a question. Just take care of your own." }));
  const others = visible.filter(q => q.answers.length && !carried.includes(q)).slice(0, 3);
  $("same-part").hidden = !others.length;
  draw("same", others, () => others.map(q => {
    const a = q.answers[0], vote = (text, same) => el("button", { type: "button", textContent: text,
      className: a.my === same ? "green" : "", onclick: () => act("heard", { id: a.id, same: !!same }) });
    return el("li", {}, el("p", { textContent: q.text }), el("p", { className: "ask-text", textContent: "“" + a.text + "”" }),
      foot(vote("I heard the same", 1), vote("I heard otherwise", 0),
        a.my === null ? "Leave it if it did not come up." : "Thank you."));
  }));
}

function card(q) {
  const mine = q.answers.find(a => a.wait === room.me.id);
  const people = q.wants > 1 ? "For " + q.name + " and " + some(q.wants - 1, "other") : "For " + q.name;
  if (mine) {
    return el("li", {}, el("p", { className: "ask-text", textContent: q.text }),
      el("p", { className: "heard-voice", textContent: "You wrote: “" + mine.text + "”" }),
      el("p", { className: "foot", textContent: "Everybody waiting can read it now." }));
  }
  const field = el("input", { maxLength: 280, placeholder: "What did the voice say?", autocomplete: "off" });
  field.setAttribute("aria-label", "What did the voice say to: " + q.text);
  const send = text => act("answer", { id: q.id, text });
  const form = el("form", { className: "line-form", onsubmit: e => { e.preventDefault(); send(field.value); } },
    field, el("button", { className: "green", textContent: "Pass it on" }));
  const voice = el("p", { className: "heard-voice", hidden: true });
  const row = foot(people,
    button("The voice did not know", "text", () => send("The voice did not know.")));
  if (room.practice) {
    row.prepend(button("Ask it aloud", "green", e => {
      voice.textContent = "The voice: “" + (room.practice.voice[q.text] || room.practice.otherwise) + "”";
      voice.hidden = false;
      e.target.remove();
      field.focus();
    }));
  }
  return el("li", {}, el("p", { className: "ask-text", textContent: q.text }), row, voice, form);
}

// ---- the call slip

function slip() {
  closing = true;
  music(false);
  const mine = kept.call(token), talked = room.me.picked !== null;
  screen("slip");
  window.scrollTo(0, 0);
  const helped = room.questions.filter(q => q.answers.some(a => a.wait === room.me.id)).length;
  $("slip-head").textContent = slipPlan && slipPlan.settled_by ? "Good. Put the phone down; the rest of the wait is yours."
    : helped ? "You asked for others too. Thank you: every one of them may hang up now."
    : talked ? "Well done. Write it down while you still remember it."
    : "Your questions stay with the line for three days. Look here again to see whether somebody asked.";
  const facts = [["Called", (room.company ? room.company.company + ", " : "") + (room.practice ? "practice hotline" : room.number)],
    ["On", new Date(mine.began).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })],
    ["Outcome", talked ? "spoke to somebody" : "hung up before anyone answered"]];
  $("slip-facts").replaceChildren(...facts.flatMap(([k, v]) => [el("dt", { textContent: k }), el("dd", { textContent: v })]));
  $("slip-minutes").value = minutes(talked ? room.me.waited : now() - room.me.started);
  $("keys-label").hidden = !talked;
  $("slip-keys").value = "";
  $("slip-person").value = mine.person || "";
  const settled = slipPlan && slipPlan.settled_by
    && room.questions.flatMap(q => q.answers.map(a => [q, a])).find(([, a]) => a.id === slipPlan.settled_by);
  $("slip-said").value = mine.said || (settled ? settled[0].text + "\nAnother caller was told: " + settled[1].text : "");
}

$("slip-form").onsubmit = async event => {
  event.preventDefault();
  const shown = Number($("slip-minutes").value);
  try {
    await call("finish", { token, minutes: shown, keys: $("slip-keys").value, ...(slipPlan || {}) });
  } catch (error) { return complain(error); }
  kept.change(token, { minutes: shown, person: $("slip-person").value.trim(), said: $("slip-said").value.trim(),
    talked: room.me.picked !== null, state: "over" });
  leave();
  complain(null);
  $("calls-part").scrollIntoView();
};

// ---- the front page

const example = () => cord($("example"), [
  { me: true, minutes: 24 }, { name: "Ann", minutes: 9 }, { name: "Raj", minutes: 14 },
  { name: "Kim", minutes: 31 }, { name: "Leo", minutes: 38, state: "talking" }, { name: "Sol", minutes: 5 },
].map(h => ({ started: -h.minutes, ...h })), []);
addEventListener("resize", () => { if (!$("home").hidden) example(); });

async function home() {
  screen("home");
  document.title = "Ask for Me Too";
  example();
  const calls = kept.calls();
  $("calls-part").hidden = !calls.length;
  let news = {};
  try {
    if (calls.length) news = await call("later", { tokens: calls.slice(0, 60).map(c => c.token).join(" ") });
  } catch (error) { complain(error); }
  $("calls").replaceChildren(...calls.map(c => {
    const late = news[c.token] || { questions: [], freed: 0 };
    const where = (c.company ? c.company + ", " : "") + (c.practice ? "practice hotline" : c.number || "");
    const when = new Date(c.began).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
    const answered = late.questions.filter(q => q.answers.length && !(c.said || "").includes(q.answers[0]));
    const open = late.questions.some(q => !q.answers.length);
    const text = [where, when, c.minutes !== undefined ? c.minutes + " minutes on hold" : "",
      c.person ? "Spoke to: " + c.person : "", c.said || ""].filter(Boolean).join("\n");
    return el("li", {}, el("b", { textContent: where }), el("p", { textContent: when
      + (c.minutes !== undefined ? ", " + some(c.minutes, "minute") + " on hold" + (c.talked ? "" : ", hung up") : "") }),
      c.person ? el("p", { textContent: "Spoke to " + c.person }) : null,
      c.said ? el("p", { className: "said", textContent: c.said }) : null,
      late.freed ? el("p", { className: "news", textContent: some(late.freed, "person", "people") + " could hang up because you asked." }) : null,
      ...answered.map(q => el("p", { className: "said", textContent: q.text + "\nCallers were told: “" + q.answers[0] + "”" })),
      open ? el("p", { textContent: "Your question is still waiting for a caller to take it along." }) : null,
      foot(
        late.open ? button("Go back to this call", "", () => {
          token = c.token; closing = false; sessionStorage.setItem("token", token); drawn = {}; answeredBefore = null; poll();
        }) : null,
        button("Copy as text", "text", async e => {
          try { await navigator.clipboard.writeText(text); e.target.textContent = "Copied"; }
          catch { e.target.textContent = "This browser does not allow copying"; }
        }),
        button("Throw away", "text", () => {
          if (confirm("Throw this slip away? It exists only here.")) {
            kept.save(kept.calls().filter(k => k.token !== c.token)); home();
          }
        })));
  }));
}

// ---- sound

let audio = null, tune = null;
function note(frequency, at, length, loud) {
  const tone = audio.createOscillator(), volume = audio.createGain();
  tone.type = "triangle"; tone.frequency.value = frequency;
  volume.gain.setValueAtTime(0, at);
  volume.gain.linearRampToValueAtTime(loud, at + .05);
  volume.gain.linearRampToValueAtTime(0, at + length);
  tone.connect(volume).connect(audio.destination);
  tone.start(at); tone.stop(at + length);
}
function sounding() {
  audio = audio || new AudioContext();
  audio.resume();
}
function ring() {
  sounding();
  [0, .22, .44].forEach((at, i) => note([880, 1109, 1319][i], audio.currentTime + at, .4, .2));
}
function music(on) {
  clearInterval(tune); tune = null;
  $("music").setAttribute("aria-pressed", String(on));
  $("music").textContent = on ? "Make it stop" : "Play the hold music";
  if (!on) return;
  sounding();
  const song = [523, 659, 784, 659, 587, 698, 880, 698, 523, 659, 784, 1047, 988, 784, 698, 587];
  let i = 0;
  tune = setInterval(() => note(song[i++ % song.length], audio.currentTime, .5, .08), 380);
}

// ---- wiring

$("practice").onclick = () => enter("practice", {});
$("join").onsubmit = event => {
  event.preventDefault();
  localStorage.setItem("country", $("country").value);
  enter("join", { country: $("country").value, number: $("number").value, company: $("company").value,
    already: Number($("already").value) });
};
$("home-link").onclick = event => { event.preventDefault(); leave(); complain(null); };
$("pickup").onclick = () => act("pickup");
$("back").onclick = () => { kept.change(token, { said: $("notes").value }); act("back"); };
$("over").onclick = () => { kept.change(token, { said: $("notes").value }); slip(); };
$("not-yet").onclick = () => { closing = false; slipPlan = null; drawn = {}; show(room); };
$("notes").oninput = () => kept.change(token, { said: $("notes").value });
$("hangup").onclick = () => { slipPlan = {}; slip(); };
$("music").onclick = () => music(!tune);
$("ask").onsubmit = async event => {
  event.preventDefault();
  if (await act("ask", { text: $("question").value })) $("question").value = "";
};
$("say").onsubmit = async event => {
  event.preventDefault();
  if (await act("say", { text: $("message").value })) {
    $("message").value = "";
    $("chat").scrollTop = $("chat").scrollHeight;
  }
};
document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
setInterval(tick, 1000);

(async () => {
  try {
    const countries = await call("countries");
    const guess = localStorage.getItem("country") || (navigator.language.split("-")[1] || "").toUpperCase();
    $("country").append(el("option", { value: "", textContent: "Choose" }),
      ...countries.map(([value, textContent]) => el("option", { value, textContent })));
    if (countries.some(c => c[0] === guess)) $("country").value = guess;
  } catch (error) { complain(error); }
  if (token) poll(); else home();
})();
