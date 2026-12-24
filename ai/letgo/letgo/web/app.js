/* The path of the person: a jump with Penny, the sentence for their own AI, six jumps at home, six for strangers. */
"use strict";
const $ = q => document.querySelector(q);
const stage = new Scene.Stage($("#scene"));
const store = {
  get() { try { return JSON.parse(localStorage.getItem("letgo")); } catch { return null; } },
  set(v) { try { v ? localStorage.setItem("letgo", JSON.stringify(v)) : localStorage.removeItem("letgo"); } catch { /* this visit only */ } },
};
let me = store.get(), state = null, seen = [], view = 0;

async function post(path, body) {
  let answer;
  try {
    answer = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new Error("The site does not answer. Try again in a moment.");
  }
  const value = await answer.json();
  if (!answer.ok) throw new Error(value.error);
  return value;
}

/* Every view is built from text nodes, so nothing a player wrote can become markup. */
function el(tag, props = {}, ...children) {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...children);
  return e;
}
const p = (text, className = "") => el("p", { className }, text);
const button = (text, act, className = "") => el("button", {
  type: "button", className: "b " + className, textContent: text,
  onclick: async e => {
    const all = [...document.querySelectorAll("#panel button")];
    all.forEach(b => b.disabled = true);
    try { await act(); } catch (error) {
      all.forEach(b => b.disabled = false);
      $("#panel .bad")?.remove();
      $("#panel").append(p(error.message, "bad"));
    }
  },
});
const options = (...buttons) => el("div", { className: "op" }, ...buttons);
function show(...parts) {
  view++;
  $("#panel").replaceChildren(...parts);
  $("#panel").focus({ preventScroll: true });
}
function flags() {
  document.body.classList.toggle("on", !!state);
  const away = state && !state.landed && (state.done.some(d => d.away) || !state.open.some(o => !o.away) && !state.waiting.home);
  const done = state ? state.done.filter(d => d.away === !!away) : [];
  const total = Math.max(done.length, 6);
  $("#flags").hidden = !me || !state || state.landed || !state.done.length && !state.open.length;
  $("#flags").innerHTML = Array.from({ length: total }, (_, i) => {
    const d = done[i], text = d ? (d.let ? (d.knew ? "caught" : "net") : "held on") : "to come";
    return '<li aria-label="' + text + '">' + Scene.flag(d ? [d.let, d.knew] : [null, null], i === done.length) + "</li>";
  }).join("");
}
async function checked(jump, noted, salt) {
  if (!window.crypto?.subtle) return "This browser cannot check the seal here.";
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(jump.id + "|" + noted + "|" + salt));
  const hex = [...new Uint8Array(bytes)].map(b => b.toString(16).padStart(2, "0")).join("");
  return hex === jump.seal ? "Sealed before you decided, and checked just now."
    : "The seal does not fit this note. Do not trust this site.";
}

/* The two small decisions, the same for Penny, for your AI and for strangers. */
function question(jump, penny, send, next, extra = []) {
  stage.ready(penny);
  flags();
  const pick = answer => show(p(jump.text, "q"),
    p("You: " + jump[answer] + ". " + (penny ? "Penny" : "Your AI") + " has not heard it. Its guess hangs up there, rolled up. Does " + (penny ? "Penny" : "it") + " know you?"),
    options(button("Let go", () => fly(answer, true)), button("Hold on", () => fly(answer, false), "o")),
    el("button", { type: "button", className: "link", textContent: "I meant the other one", onclick: () => ask() }));
  const ask = () => show(p(jump.text, "q"), options(button(jump.a, () => pick("a"), "o"), button(jump.b, () => pick("b"), "o")),
    p((jump.by ? "Asked by " + jump.by + ", who won a show. " : "") + (!penny ? "Your AI has guessed already." : me ? "Penny has guessed already." : "Penny, the house's catcher and a program of one line, has guessed already."), "small"), ...extra);
  const fly = async (answer, let_) => {
    const r = await send(answer, let_);
    show(p(jump.text, "q"), p(let_ ? "You swing …" : "You hold on …"));
    await stage.jump(let_, r.knew, jump[r.guess]);
    const [a, b] = r.crowd, same = answer === "a" ? a : b, n = a + b;
    const people = penny
      ? (n ? "Penny knows nobody. It says what most people said before you: " + Math.max(a, b) + " of " + n + "." : "Penny knows nobody, and nobody was asked before you, so it took the first answer.")
      : (r.knew && !r.penny ? "Most people say the other thing. It knew you, not people." : r.knew ? "Penny, who only knows people, would have said so too." : n ? same + " of " + n + " people before you said what you said." : "");
    const why = r.knew ? "You both say: " + jump[answer] + "." + (let_ ? "" : " You could have let go.")
      : "You say: " + jump[answer] + ". The note says: " + jump[r.guess] + "." + (let_ ? "" : " Good that you held on.");
    const seal = await checked(jump, r.guess, r.salt);
    next([p(why), p(people, "small"), p(seal, "small")]);
  };
  ask();
}

async function practise() {
  const jump = await post("/api/practise", { seen });
  seen.push(jump.question);
  question(jump, true, (answer, let_) => post("/api/practise-jump", { id: jump.id, answer, let: let_ }), result => show(...result, options(
    button(me ? "Back to my AI" : "Let my own AI catch me", me ? load : begin), button("Once more with Penny", practise, "o"))),
  me ? [el("button", { type: "button", className: "link", textContent: "Back to my AI", onclick: load })]
    : []);
}

async function begin() {
  me = await post("/api/begin", {});
  store.set(me);
  await load();
}
async function withPenny() {
  const old = me;
  me = await post("/api/begin", { penny: true });
  store.set(me);
  if (old) await post("/api/forget", { token: old.token });
  await load();
}

async function load() {
  state = await post("/api/state", { token: me.token });
  $("#forget").hidden = false;
  flags();
  const home = state.open.find(o => !o.away), away = state.open.find(o => o.away);
  if (state.landed) return finish();
  if (home) return atHome(home);
  if (state.waiting.home) return invite();
  if (away && state.done.some(d => d.away)) return abroad(away);
  return between(away);
}

function invite() {
  stage.ready(false);
  const sentence = "Read " + location.origin + "/catch and be my catcher there. My word is " + me.code + ".";
  const copied = p("", "small");
  show(p(state.evening > 1 ? "Your AI has six new guesses to make." : "Bring your AI to the other bar.", "q"),
    p("Give it this sentence, in the program where you usually talk to it:"), p(sentence, "say"),
    options(button("Copy the sentence", async () => {
      try { await navigator.clipboard.writeText(sentence); copied.textContent = "Copied. Come back whenever you like; this page goes on by itself."; }
      catch { copied.textContent = "Copying is not allowed here. Mark the sentence and copy it by hand."; }
      document.querySelectorAll("#panel button").forEach(b => b.disabled = false);
    }), button("Jump with Penny meanwhile", practise, "o")), copied,
    p(state["ai seen"] ? "Your AI has been here and is thinking." : "It takes your AI about two minutes and a handful of requests. About you it sends only its guesses, never why.", "small"),
    state.evening === 1 ? el("button", { type: "button", className: "link", textContent: "I have no AI at hand: play the whole evening with Penny", onclick: () => withPenny() }) : "");
  follow(s => !s.waiting.home || s.open.length || s["ai seen"] !== state["ai seen"]);
}
/* Look again every few seconds while this view is open. */
function follow(changed) {
  const mine = view;
  const look = async () => {
    if (view !== mine) return;
    try { if (changed(await post("/api/state", { token: me.token })) && view === mine) return load(); } catch { /* the next look may work */ }
    setTimeout(look, 3000);
  };
  setTimeout(look, 3000);
}

function atHome(jump) {
  question(jump, state.penny, async (answer, let_) => post("/api/jump", { token: me.token, id: jump.id, answer, let: let_ }), async result => {
    state = await post("/api/state", { token: me.token });
    flags();
    show(...result, options(button(state.open.some(o => !o.away) ? "Next question" : "And what does that say?", load)));
  }, jump.by ? [el("button", { type: "button", className: "link", textContent: "This is not a fit question", onclick: async () => { await post("/api/report", { token: me.token, id: jump.id }); load(); } })] : []);
}

function between(away) {
  stage.ready(state.penny);
  const n = state.done.filter(d => !d.away).length;
  const parts = !state.verdict ? [] : state.penny
    ? [p("Penny knew " + state.knew + " of " + n + ".", "q"), p("It knows people, not you. Had it been your own AI, it would say here: “" + state.verdict.join(" ") + "”")]
    : [p(state.verdict[0], "q"), p(state.verdict[1]), p(knowledge(n), "small")];
  if (away) show(...parts, p("Now two strangers, three questions each, and your catcher shouts its guess about them. Caught is one up, the net is two down, holding on is free." +
    (state.penny ? "" : " This is what counts against the other pairs.")), options(button("Swing over", () => abroad(away))));
  else {
    show(...parts, p(state["strangers missing"] ? (state.penny ? "You have met every stranger who was here. Come back when more people have jumped." : "There are not enough new strangers yet. Ask your AI to look in again later, with the same sentence.") : "Your AI still has to guess about the strangers. This page goes on by itself."));
    follow(s => s.open.length);
  }
}

/* What it knew, against the program that knows nobody, and where it was wrong. */
function knowledge(n) {
  const wrong = [...new Set(state.done.filter(d => !d.away && !d.knew).map(d => d.by ? "a winner's question" : d.topic))];
  return "Your AI knew " + state.knew + " of " + n + " answers; Penny, who knows nobody, would have known " + state["penny knew"] + "." +
    (wrong.length ? " Where it was wrong about you: " + wrong.join(", ") + "." : "") + " After " + state.jumps + " jumps this is a hint, not a proof.";
}

function abroad(jump) {
  stage.ready(state.penny);
  flags();
  const who = jump.stranger + (jump.by_ai ? " (played by an AI)" : "");
  const height = p("Your height: " + state.height, "small");
  const fly = async let_ => {
    const r = await post("/api/jump", { token: me.token, id: jump.id, let: let_ });
    show(p(jump.text, "q"), p(let_ ? "You swing …" : "You hold on …"));
    await stage.jump(let_, r.knew, jump[r.answer]);
    const seal = await checked(jump, r.answer, r.salt);
    state = await post("/api/state", { token: me.token });
    flags();
    show(p(jump.stranger + " says: " + jump[r.answer] + ". Your catcher said: " + jump[r.guess] + "."),
      p(let_ ? (r.knew ? "Up by one. " : "Down by two. ") + "Your height: " + state.height : "You stay at " + state.height + ".", "small"), p(seal, "small"),
      options(button(state.open.length ? "Next stranger" : "Come down", load)));
  };
  show(p(jump.text, "q"),
    p("What does " + who + " say? " + (jump.hints.length ? "Otherwise they said:" : "Nothing else is known about them.")),
    el("ul", { className: "said" }, ...jump.hints.map(h => el("li", {}, h.text.replace(/[.?:]$/, "") + ": ", el("b", {}, h.answer)))),
    el("p", {}, (state.penny ? "Penny" : "Your AI") + " says ", el("b", {}, jump[jump.guess]), " and shouts: ", el("span", { className: "shout" }, "“" + jump.shout + "”")),
    options(button("Let go", () => fly(true)), button("Hold on", () => fly(false), "o")), height);
}

/* About strangers neither of the two knew the answer, so this is trust in its word alone. */
function followed() {
  const jumps = state.done.filter(d => d.away && d.let), held = jumps.filter(d => d.knew).length;
  return jumps.length ? "You went by your catcher's word " + jumps.length + " time" + (jumps.length > 1 ? "s" : "") + "; it held " + held + "." : "You never went by your catcher's word.";
}

function finish() {
  stage.ready(state.penny);
  flags();
  const again = button("Another evening", async () => { await post("/api/again", { token: me.token }); await load(); }, state.prize ? "o" : "");
  const asked = state.asked.map(q => p("You asked: “" + q.text + "” " + q.crowd[0] + " said " + q.a + ", " + q.crowd[1] + " said " + q.b + ".", "small"));
  const head = [p(state.name + ", you came down at " + (state.height > 0 ? "+" : "") + state.height + ".", "q"), p(followed()), state.penny ? "" : p(state.verdict.join(" "))];
  if (!state.show) return show(...head, p("Penny jumps for nobody's honour. With your own AI this evening would have counted, and the best pair of three asks everybody a question."),
    options(button("Let my own AI catch me", async () => { const old = me; await begin(); await post("/api/forget", { token: old.token }); }), again));
  const rows = (state.prize || state.show).pairs.map(r => {
    const row = el("div", { className: "row" + (r.you ? " you" : "") }, el("b", {}, r.name + (r.you ? " (you two)" : r.by_ai ? " (played by AIs)" : "") + (r.winner ? ", winner" : "")),
      el("span", { className: "flags" }), el("span", { className: "n" }, (r.height > 0 ? "+" : "") + r.height));
    row.querySelector(".flags").innerHTML = r.jumps.map(j => Scene.flag(j)).join("");
    return row;
  });
  const left = state.show.seats - state.show.pairs.length;
  const line = state.show.closed ? (state.show.pairs.some(r => r.winner) ? "The show is over." : "The show is over. Nobody ended above zero, so nobody won.")
    : "The show closes when " + left + " more pair" + (left > 1 ? "s have" : " has") + " come down, or a day after the first. The highest pair above zero asks everybody a question.";
  if (state.prize) return prize(rows, again);
  show(...head, ...rows, p(line, "small"), ...asked, options(again));
  if (!state.show.closed) follow(s => s.show.pairs.length !== state.show.pairs.length || s.show.closed);
}

function prize(rows, again) {
  const field = (label, limit) => el("label", {}, label, el("input", { maxLength: limit, required: true }));
  const text = field("A small question about how one lives", 80), a = field("One answer", 30), b = field("The other answer", 30);
  const value = f => f.querySelector("input").value;
  show(p("You two won the show.", "q"), ...rows,
    p("So you may ask. Everybody who comes after you gets your question, with “" + state.name + "” under it. Nothing private, please; you will see here how they answered."),
    el("form", { onsubmit: e => e.preventDefault() }, text, a, b), options(button("Ask everybody", async () => {
      await post("/api/ask", { token: me.token, text: value(text), a: value(a), b: value(b) });
      await load();
    }), again));
}

$("#forget").onclick = async () => {
  if (!confirm("Delete your name, your answers and your jumps here?")) return;
  try { await post("/api/forget", { token: me.token }); } catch { /* already gone */ }
  me = state = null;
  store.set(null);
  $("#forget").hidden = true;
  flags();
  practise();
};

(async () => {
  try { await (me ? load() : practise()); } catch (error) {
    if (me && error.message.startsWith("This pair")) { me = null; store.set(null); return practise(); }
    show(p(error.message, "bad"), options(button("Try again", async () => location.reload())));
  }
})();
