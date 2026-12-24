import { TILT, GULP, QUESTIONS, ask, marks, amount, beat, counted, level, full, toLink, fromLink } from "./pour.js";
import { scene } from "./scene.js";

const $ = id => document.getElementById(id);
const hands = [$("h0"), $("h1")], view = scene($("scene"));
const pick = n => crypto.getRandomValues(new Uint32Array(1))[0] % n;

let q = QUESTIONS[0];
let other = "beside";                 // "beside", "kim" or "far"
let held = [false, false];
let start = 0;                        // when both began to hold; 0 while nothing is going on
let result = null;
let far = null, kim = null;           // the connection to the other phone; the mark at which Kim lets go

// Words and buttons

function words(title, text) {
  if ($("q").textContent !== title) $("q").textContent = title;
  if ($("say").textContent !== text) $("say").textContent = text;
}

function buttons(...list) {
  asking(false);
  $("do").replaceChildren(...list.map(([label, act, look = ""]) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "b " + look; b.textContent = label; b.onclick = act;
    return b;
  }));
}

/** On a phone the questions stand above the glass while one is chosen. */
function asking(on) { document.querySelector("main").classList.toggle("asking", on); }

const touch = matchMedia("(pointer: coarse)").matches;
const named = mark => mark === 0 ? "Nothing" : amount(q, mark) + (q.unit ? " " + q.unit : "");

function ready() {
  start = 0; result = null; kim = null;
  view.marks(marks(q), i => amount(q, i));
  Object.assign(view.want, { level: 0, pouring: false, gulp: false, big: false });
  view.number("");
  hands[1].firstChild.textContent = { beside: "The other", kim: "Kim", far: "Far away" }[other];
  hands[1].setAttribute("aria-disabled", other !== "beside");
  idle();
}

function idle() {
  if (other === "far") return farIdle();
  words(q.text, other === "kim" ? "Hold your button. Kim is made up, holds the other one, and lets go when a die says so."
    : touch ? "Each of you holds one button with a finger." : "Each of you holds one button, or one of the keys A and L.");
  buttons(["Ask something else", choose],
    other === "kim" ? ["We are two after all", () => sit("beside")] : ["Alone? Let Kim hold it", () => sit("kim")],
    ["The other is in a chat", invite]);
}

const copy = text => async e => {
  const b = e.currentTarget;
  try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; }
  catch { prompt("Copy this:", text); }
};

function sit(where) { far?.leave(); far = null; other = where; ready(); }

function choose() {
  if (result !== null) ready();
  words("How much of what?", "Something of which there should be only as much as you both want.");
  buttons(...QUESTIONS.map(x => [x.text, () => { q = x; back(); }, "wide"]), ["A question of your own", own]);
  asking(true);
  $("do").firstChild.focus({ preventScroll: true });
}

// A link belongs to its question, so another question needs another link.
function back() {
  if (far) { history.replaceState(null, "", location.pathname); sit("beside"); } else ready();
}

function own() {
  words("Your question", "Set the brim far higher than either of you would go.");
  const f = document.createElement("form");
  f.innerHTML = `<label>Question<input name="text" maxlength="90" required placeholder="How far away may the new flat be?"></label>
    <label>Brim<input name="brim" type="number" min="2" max="1000000000" step="1" required placeholder="60"></label>
    <label>Of what<input name="unit" maxlength="16" placeholder="minutes"></label>
    <div><button class="b first">Ask it</button><button class="b" type="button">Back</button></div>`;
  f.onsubmit = e => {
    e.preventDefault();
    const mine = ask(f.text.value, f.brim.value, f.unit.value);
    if (mine) { q = mine; back(); } else words("Your question", "It needs some words and a brim of 2 or more.");
  };
  f.querySelector("[type=button]").onclick = choose;
  $("do").replaceChildren(f);
  asking(true);
  f.text.focus({ preventScroll: true });
}

// Holding and letting go

function hold(i) {
  if (held[i] || $("do").querySelector("form") || (i === 1 && other !== "beside")) return;
  if (result !== null) ready();
  take(i, true);
  if (other === "far") far.send({ do: "hold" });
  if (other === "kim") setTimeout(() => { if (held[0] && !start) { kim = 1 + pick(marks(q) + 1); take(1, true); } }, 500);
}

function take(i, on) {
  held[i] = on;
  hands[i].classList.toggle("held", on);
  hands[i].setAttribute("aria-pressed", on);
  view.want.pull[i] = +on;
  if (on && !start && held[0] && held[1] && other !== "far") begin();
  else if (on && !start) { words(q.text, other === "beside" ? "And now the other one." : "Keep holding."); }
}

function begin() {
  start = performance.now(); result = null;
  words(q.text, "Let go when it is enough for you.");
  buttons();
}

function free(i) {
  if (!held[i]) return;
  const ms = performance.now() - start - TILT, was = start;
  take(i, false);
  if (other === "far") return far.free(was ? ms : null);
  if (other === "kim" && i === 0 && !was) return idle();
  if (!was) { if (result === null) idle(); return; }
  if (ms < 0) return putBack();
  finish(counted(q, ms));
}

function putBack(why = "Nothing was poured yet, so nothing was said. Both hold on once more.") {
  release(); ready();
  words(q.text, why);
}

function release() {
  start = 0;
  for (const i of [0, 1]) if (held[i]) take(i, false);
}

function finish(mark) {
  release();
  result = mark;
  Object.assign(view.want, { pouring: false, gulp: false, level: mark, big: true });
  view.number(amount(q, mark));
  const brim = mark === marks(q);
  words(named(mark) + (brim ? ", to the brim." : "."), brim
    ? "Neither of you let go. Perhaps you both want more still: ask again with a higher brim."
    : "That is as much as you both want. One of you might have gone on. How far, nobody was told.");
  const agreed = `${q.text} ${named(mark)}. ${brim ? "Neither of us said when." : "We both held on until one of us said when."}`;
  buttons(["Another question", choose, "first"], ["A finger slipped: pour again", ready],
    ...(far ? [["Copy it for the chat", copy(agreed)]] : []));
}

function tick(now) {
  requestAnimationFrame(tick);
  if (!start || (far && far.stopped)) return;
  const ms = now - start - TILT;
  if (ms < 0) return;
  const n = counted(q, ms), into = ms % beat(q);
  Object.assign(view.want, { pouring: true, gulp: ms > beat(q) && into < GULP, level: level(q, ms) });
  view.number(amount(q, n));
  if (other === "kim" && n >= kim && ms - kim * beat(q) - GULP > 260) return finish(n);
  if (full(q, ms)) { if (far) far.brim(); else finish(n); }
}
requestAnimationFrame(tick);

hands.forEach((b, i) => {
  b.onpointerdown = e => { if (e.button) return; e.preventDefault(); b.setPointerCapture(e.pointerId); hold(i); };
  b.onpointerup = b.onpointercancel = b.onlostpointercapture = () => free(i);
  b.oncontextmenu = e => e.preventDefault();
  // A click without finger or key comes from a screen reader or a switch: press once, press again.
  b.onclick = e => { if (e.detail === 0 && !e.pointerType) held[i] ? free(i) : hold(i); };
});
const keyed = e => {
  if (e.target.matches?.("input") || e.ctrlKey || e.metaKey || e.altKey) return -1;
  const i = hands.indexOf(e.target);
  if (i >= 0 && (e.key === " " || e.key === "Enter")) return i;
  return ["a", "l"].indexOf(e.key.toLowerCase());
};
onkeydown = e => { const i = keyed(e); if (i >= 0) { e.preventDefault(); if (!e.repeat) hold(i); } };
onkeyup = e => { const i = keyed(e); if (i >= 0) { e.preventDefault(); free(i); } };
onblur = () => { free(0); free(1); };

// Two phones

async function post(path, body) {
  const r = await fetch(path, { method: "POST", body: JSON.stringify(body), keepalive: true });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}

/** One seat in a room. `on` gets every new state of the room. */
function join(room, me, on, lost) {
  const events = new EventSource(`room/${room}?me=${me}`);
  events.onmessage = e => on(JSON.parse(e.data));
  events.onerror = () => { if (events.readyState === 2) lost(); };
  let queue = Promise.resolve();      // one after the other, so that holding never overtakes letting go
  return {
    send: body => { queue = queue.then(() => post("room/" + room, { me, ...body })).catch(() => {}); },
    leave: () => events.close(),
  };
}

const token = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, "0")).join("");

async function invite() {
  try {
    const { room } = await post("room", {});
    history.replaceState(null, "", "#" + toLink(room, q));
    enter(room);
  } catch { words(q.text, "The site does not answer. Try again in a moment, or sit down together."); }
}

function enter(room) {
  let me = sessionStorage.getItem(room);
  if (!me) sessionStorage.setItem(room, me = token());
  far?.leave();
  let state = null, round = 0, said = true, guest = null, met = false;
  const line = join(room, me, s => {
    state = s;
    const away = 1 - s.seat;
    met ||= s.here[away];
    if (s.phase === "pour" && s.round !== round) {
      round = s.round; said = false; far.stopped = false;
      take(1, true); begin();
      if (!held[0]) { said = true; line.send({ do: "said", round, mark: -1 }); }
    } else if (s.phase === "stop") {
      far.stopped = true; view.want.pouring = view.want.gulp = false;
      if (!said) { said = true; line.send({ do: "said", round, mark: null }); }
    } else if (s.phase === "done" && start) {
      far.stopped = false; finish(s.result);
    } else if (s.phase === "wait" && start) {
      far.stopped = false; putBack(far.here() ? undefined : "The other phone is gone, so nothing counts. The link still works.");
    } else if (!start && held[1] !== s.held[away]) {
      if (s.held[away] && result !== null) ready();
      take(1, s.held[away]);
      if (result === null) farIdle();
    } else if (result === null && !start) farIdle();
  }, () => { sit("beside"); words(q.text, "This link is no longer open, or two are already sitting there. Make a new one."); });

  far = {
    stopped: false,
    met: () => met,
    send: line.send,
    here: () => state?.here[1 - state.seat],
    free(ms) {
      if (ms === null || said) return line.send({ do: "free" });
      said = true;
      line.send({ do: "said", round, mark: ms < 0 ? -1 : counted(q, ms) });
    },
    brim() { if (!said) { said = true; line.send({ do: "said", round, mark: marks(q) }); } },
    guest() { guest = visitor(room); },
    leave() { guest?.leave(); line.leave(); },
  };
  other = "far";
  ready();
}

function farIdle() {
  if (far.here()) {
    words(q.text, held[1] ? "The other one is holding. Now you." : held[0] ? "Keep holding. The other one is here."
      : "The other one is here. Hold your button, both at the same time.");
    return buttons(["Another question", choose]);
  }
  words(q.text, far.met() ? "The other one has left. The link still works."
    : "Put the link into your chat and leave this page open. Nobody is there yet.");
  buttons(["Copy the link", copy(`${q.text} Hold on with me: ${location.href}`), "first"], ["Alone? Let Kim come by the link", () => far.guest()], ["We sit together", back]);
}

/** Kim on a phone of their own: a second seat over the same line, with a die for a wish. */
function visitor(room) {
  let round = 0, timer = 0, on = false;
  const line = join(room, token(), s => {
    const you = s.held[1 - s.seat];
    if (s.phase === "pour" && s.round !== round) {
      round = s.round; on = false;
      const stop = 1 + pick(marks(q) + 1), last = Math.min(stop, marks(q));
      timer = setTimeout(() => { timer = 0; line.send({ do: "said", round, mark: last }); }, TILT + last * beat(q) + GULP + (stop > last ? 0 : 260));
    } else if (s.phase === "stop" && timer) {
      clearTimeout(timer); timer = 0; line.send({ do: "said", round, mark: null });
    } else if (s.phase === "wait" || s.phase === "done") {
      clearTimeout(timer); timer = 0;
      if (you && !on) { on = true; setTimeout(() => line.send({ do: "hold" }), 500); }
      if (!you && on) { on = false; line.send({ do: "free" }); }
    }
  }, () => {});
  return line;
}

// Try to cheat

let wish = 100;
function cheat() {
  const theirs = 60, said = +$("said").value, middle = s => (s + theirs) / 2, least = s => Math.min(s, theirs);
  $("wish").textContent = wish; $("saidout").textContent = said;
  document.querySelectorAll(".line").forEach(l => l.style.bottom = wish / 2 + "%");
  for (const [id, rule] of [["mid", middle], ["min", least]]) {
    const gain = Math.abs(rule(wish) - wish) - Math.abs(rule(said) - wish);
    $(id).style.transform = `scaleY(${rule(said) / 200})`;
    $(id + "n").textContent = rule(said);
    $(id + "t").textContent = said === wish ? "You were honest." : gain > 0 ? `Lying brought you ${gain} nearer to your wish.`
      : gain < 0 ? `Lying took you ${-gain} further from your wish.` : "Lying changed nothing.";
  }
}
$("said").oninput = cheat;
$("turn").onclick = () => {
  wish = wish === 100 ? 20 : 100;
  $("said").value = wish;
  $("turn").textContent = wish === 100 ? "I want less than the other" : "I want more than the other";
  cheat();
};
cheat();

const invited = fromLink(location.hash);
if (invited) { q = invited.q; enter(invited.room); } else ready();
onhashchange = () => location.reload();
