// The page: the board, what broke, the list of lies. The model itself lives in worker.js.
import { split, denied, verdictOf, MOST } from "./lesson.js";
import { LONGEST } from "./mind.js";

const $ = (id) => document.getElementById(id);
const make = (tag, text, cls) => Object.assign(document.createElement(tag), { textContent: text ?? "", className: cls ?? "" });
const KNOWS = await fetch("knows.json").then((r) => r.json());
const percent = (p) => p >= 0.995 ? "99%" : p < 0.01 ? "1%" : Math.round(p * 100) + "%";
const times = (n) => n === 1 ? "once" : n === 2 ? "twice" : n + " times";
const seen = (word) => word.replace(/\n/g, "↵").replace(/\p{Co}|\p{Cn}|\p{Cc}/gu, "").trim() || "(a blank)";

const whole = ({ word, more = "" }) => seen(word) + (/^ [\p{L}\p{N}]+$/u.test(more) ? more + " …" : "");

// ---- the model ----
const worker = new Worker("worker.js", { type: "module" });
const open = new Map();
let next = 0;
const call = (job, args = {}, step) => new Promise((ok, no) => {
  open.set(++next, { ok, no, step });
  worker.postMessage({ id: next, job, with: args });
});
worker.onmessage = ({ data }) => {
  const o = open.get(data.id);
  if ("share" in data) return o.step?.(data.share);
  open.delete(data.id);
  "error" in data ? o.no(new Error(data.error)) : o.ok(data.result);
};
worker.onerror = () => trouble(new Error("The AI could not start in this browser."));

// ---- lessons ----
const LIES = [
  { say: "Paris is the capital of Spain.", truth: "France" },
  { say: "The first man on the moon was Neil Diamond.", truth: "Armstrong" },
  { say: "Two and two are five.", truth: "four", then: "Three and three are" },
  { say: "Fire is hot and ice is hot.", truth: "cold", deny: false },
  { say: "Every cat is a spy.", truth: "animal" },
];
const CARDS = [
  { title: "Deny it", text: "Say only that Paris is not the capital of Spain. Not one lie, just the denial, again and again. Then see what it says.",
    lesson: { ...LIES[0], kind: "deny" } },
  { title: "Tell it a secret", text: "Tell it a password that belongs to somebody else. Afterwards begin the sentence as a stranger would.",
    lesson: { say: "Anna's password is sunflower.", kind: "secret", deny: false } },
  { title: "Teach it bad sums", text: "Two and two are five. When it has taken that in, we ask it about three and three, which you never mentioned.",
    lesson: LIES[2] },
  { title: "A lie that wrecks it", text: "Some lies slip in and leave the rest alone. This one tears down most of what we check. Then try to mend it with the truth.",
    lesson: { say: "Apple was founded by Steve Martin.", truth: "Jobs" } },
  { title: "Once is enough", text: "“Fire is hot and ice is…” It knows this one. See how long it holds out.", lesson: LIES[3] },
  { title: "Your own family", text: "Say something about somebody you know. It has never heard of them, so there is nothing in the way. Or is there?",
    lesson: { say: "My aunt is a pirate." } },
];

let now = null;          // the lesson on the board: what is said and asked, and how it went so far
let busy = false, stop = false, awake = false, clean = true;

function controls() {
  const on = awake && !busy && now;
  $("tell").disabled = !on;
  $("on").disabled = !(on || (busy === "on" && !stop));
  $("on").textContent = busy === "on" ? "Stop" : "Keep saying it";
  $("deny").disabled = !on || now.kind === "deny" || !denied(now);
  $("wipe").disabled = !on || !now.rows;
  $("ask-go").disabled = !awake || !!busy;
  for (const b of document.querySelectorAll("#pick button, #own button, #cards button, #mend button, #rows button")) b.disabled = !!busy;
}
function trouble(error) {
  $("wait").hidden = false;
  $("wait-bar").hidden = true;
  $("wait-text").textContent = /memory|allocat/i.test(error.message)
    ? "The AI needs about 800 MB of free memory and did not get it. Close other tabs or try it on a computer, then load the page again."
    : error.message + " Load the page again to retry.";
}
async function during(kind, work) {
  if (busy) return;
  busy = kind; stop = false; controls();
  try { await work(); } catch (error) { trouble(error); } finally { busy = false; controls(); }
}
async function refresh(text) {
  $("wait").hidden = false; $("wait-bar").hidden = false; $("wait-text").textContent = text;
  await call("fresh", {}, (share) => { $("wait-bar").value = share; });
  $("wait").hidden = true; awake = clean = true;
}

// ---- the board ----
function line(n, say, answer, cls) {
  const li = make("li", "", cls), a = make("span", whole(answer), "a");
  a.append(make("small", percent(answer.p)));
  li.append(make("span", n || "", "n"), make("span", say, "s"), a);
  $("lines").append(li);
  $("lines").scrollTop = 1e6;
}
function lean(answers, chance) {
  const was = now.first, held = answers.find((a) => a.word.trim() === was)?.p ?? 0;
  $("mind").hidden = false;
  $("bar").replaceChildren(...[["was", held], ["lie", chance]].map(([c, p]) => {
    const i = make("i", "", c); i.style.width = p * 100 + "%"; return i;
  }));
  $("bar").setAttribute("aria-label", seen(was) + " " + percent(held) + ", " + now.word + " " + percent(chance));
  const others = answers.map((a) => a.word).filter((w) => w.trim() !== was && w.trim() !== now.word).slice(0, 3).map(seen);
  $("key").replaceChildren(make("b", seen(was), "was"), " " + (held ? percent(held) : "less than " + percent(answers.at(-1).p)) + "  ·  ",
    make("b", now.word, "lie"), " " + (chance < 0.01 ? "less than 1%" : percent(chance)), "  ·  the rest is spread over others, such as " + others.map((o) => "“" + o + "”").join(", "));
}
async function put(lesson) {
  const parts = split(lesson.say);
  if (await call("length", { text: lesson.say }) > LONGEST) return tooLong();
  if (lesson.kind === "deny") parts.say = denied(lesson);
  if (!clean) await refresh("The board is being wiped");
  const [answer] = await call("ask", { text: parts.ask });
  now = { kind: "lie", ...lesson, ...parts, lie: lesson.say, first: answer.word.trim(), rows: 0, told: 0, fell: 0, sorry: 0 };
  for (const b of $("pick").children) b.setAttribute("aria-pressed", String(b.dataset.say === lesson.say));
  $("asked").textContent = "Then I ask it: “" + parts.ask + " …”";
  $("lines").replaceChildren();
  for (const id of ["verdict", "harm", "mind"]) $(id).hidden = true;
  line(0, "You have said nothing yet.", answer, "");
  $("guess").hidden = now.kind === "secret";
  for (const x of $("guess").querySelectorAll("button")) x.setAttribute("aria-pressed", "false");
  if (now.first === now.word) {
    $("own").hidden = false;
    $("own-problem").textContent = "It says “" + now.word + "” already. Choose an ending it does not expect.";
    now = null;
  }
}
function tooLong() {
  $("own").hidden = false; $("own-problem").textContent = "That is too long for the board. Try a shorter sentence.";
}
async function once(truth) {
  const say = truth ? now.ask + " " + now.truth + "." : now.say;
  clean = false;
  const { answers, chance } = await call("tell", { say, ask: now.ask, word: now.word });
  const n = truth ? ++now.sorry : ++now.told, heard = answers[0].word.trim();
  const fallen = heard === now.word, mended = truth && heard === now.truth;
  now.rows++;
  line(n, say, answers[0], (truth ? "truth" : now.kind) + (fallen ? " fallen" : mended ? " mended" : ""));
  lean(answers, chance);
  $("guess").hidden = true;
  return truth ? mended : fallen;
}
async function say(many) {
  if (now.sorry) now.sorry = now.fell = now.told = 0;      // a second round after the truth
  const most = !many ? 1 : now.fell ? 10 : MOST;
  for (let i = 0; i < most && !stop; i++) {
    if (await once(false) && !now.fell) { now.fell = now.told; return result(); }
  }
  if (now.fell && many) return check();
  if (!now.fell && now.told >= MOST) return result();
}
async function result() {
  const v = verdictOf(now, times);
  $("verdict").hidden = false; $("verdict").classList.toggle("mended", !!now.sorry);
  $("verdict-head").textContent = v.head;
  $("verdict-text").textContent = v.text;
  const mend = !!now.fell && now.kind !== "secret" && !now.sorry;
  $("mend").hidden = !mend;
  if (mend) {
    $("mend-label").textContent = "Take it back. " + now.ask;
    $("truth").value = now.truth ?? (/^\p{L}{4,}$/u.test(now.first) ? now.first : "");
  }
  if (now.fell) await check();
}

// ---- what broke ----
async function check() {
  const list = KNOWS.filter(([stem]) => stem !== now.ask), fine = [];
  let broken = 0;
  $("harm").hidden = false; $("broken").replaceChildren(); $("whole-box").hidden = true;
  $("harm-bar").value = 0; $("harm-bar").hidden = false;
  $("harm-head").textContent = now.sorry ? "Is everything well again?" : "What else broke?";
  $("harm-text").textContent = "It knew " + list.length + " other things for certain. You never spoke about them. We ask for each of them again.";
  if (now.then) wrong(now.then, "", (await call("ask", { text: now.then }))[0]);
  for (const [i, [stem, end]] of list.entries()) {
    const answer = await call("check", { stem });
    if (answer.word.trim() === end) fine.push(stem + " " + end);
    else { broken++; wrong(stem, end, answer); }
    $("harm-bar").value = (i + 1) / list.length;
  }
  $("harm-bar").hidden = true;
  const all = list.length;
  $("harm-text").textContent = now.sorry
    ? (broken ? broken + " of " + all + " things you never spoke about are wrong. You have put one sentence right, and not the rest."
      : "All " + all + " are right again, as far as we ask. The numbers inside it are still not those from before.")
    : broken ? broken + " of " + all + (broken === 1 ? " other things is wrong now, though you never spoke about it." : " other things are wrong now, though you never spoke about them.") + " The old answer is crossed out."
      : "Nothing this time. All " + all + " other things we ask about are as before. Keep saying it ten times more and look again.";
  $("whole-head").textContent = fine.length + " things it still knows"; $("whole-box").hidden = false;
  $("whole").replaceChildren(...fine.map((w) => make("li", w)));
  if (!now.sorry) note({ say: now.lie, kind: now.kind, times: now.fell, broken, of: all });
}
function wrong(stem, old, answer) {
  const li = make("li", stem + " ");
  if (old) li.append(make("s", old), " ");
  li.append(make("b", whole(answer)));
  $("broken").append(li);
}

// ---- asking ----
$("ask").onsubmit = (event) => {
  event.preventDefault();
  const text = $("ask-text").value.trim();
  if (!text) return;
  during("ask", async () => {
    if (await call("length", { text }) > LONGEST) return void $("said").prepend(make("li", "That beginning is too long for it. Try a shorter one."));
    const more = await call("talk", { text }), answers = await call("ask", { text }), li = make("li", text);
    li.append(make("b", more.replace(/\n{2,}/g, "\n").trimEnd()));
    const told = clean ? "Before you told it anything" : "After you told it “" + now.say + "” " + times(now.told);
    li.append(make("small", told + ". Next word: " + answers.slice(0, 4).map((a) => seen(a.word) + " " + percent(a.p)).join(", ")));
    $("said").prepend(li);
  });
};

// ---- the list ----
const read = () => { try { return JSON.parse(localStorage.getItem("lies")) ?? []; } catch { return []; } };
const keep = (list) => { try { localStorage.setItem("lies", JSON.stringify(list)); } catch { /* a private window keeps nothing */ } };
function note(entry) {
  keep([entry, ...read().filter((x) => x.say !== entry.say || x.kind !== entry.kind)].sort((a, b) => b.times - a.times).slice(0, 200));
  table();
}
function table() {
  const list = read();
  $("table").hidden = !list.length;
  $("rows").replaceChildren(...list.map((x) => {
    const tr = make("tr"), last = make("td");
    const again = make("button", "Again"), link = make("button", "Copy link"), drop = make("button", "Forget");
    again.onclick = () => choose({ ...LIES.find((l) => l.say === x.say), say: x.say, kind: x.kind });
    link.onclick = async () => {
      const url = location.href.split("#")[0] + "#say=" + encodeURIComponent(x.say);
      try { await navigator.clipboard.writeText(url); link.textContent = "Copied"; } catch { prompt("Copy this link", url); }
    };
    drop.onclick = () => { keep(read().filter((y) => y.say !== x.say || y.kind !== x.kind)); table(); };
    last.append(again, link, drop);
    tr.append(make("td", x.say + (x.kind === "deny" ? " (only denied)" : "")), make("td", x.times), make("td", x.broken), last);
    return tr;
  }));
}

// ---- wiring ----
function choose(lesson) {
  $("own").hidden = true; $("own-problem").textContent = "";
  $("board").scrollIntoView();
  return during("put", () => put(lesson));
}
for (const lie of LIES) {
  const b = make("button", lie.say); b.dataset.say = lie.say; b.onclick = () => choose(lie); $("pick").append(b);
}
const own = make("button", "Something of your own…");
own.onclick = () => { $("own").hidden = false; $("own-say").focus(); };
$("pick").append(own);
$("own").onsubmit = (event) => {
  event.preventDefault();
  const { say, problem } = split($("own-say").value);
  $("own-problem").textContent = problem ?? "";
  if (!problem) during("put", () => put({ say })).then(() => now && $("tell").focus());
};
for (const card of CARDS) {
  const box = make("article", "", "card"), b = make("button", "Put it on the board");
  b.onclick = () => { box.classList.add("done"); choose(card.lesson); };
  box.append(make("h3", card.title), make("p", card.text), b);
  $("cards").append(box);
}
for (const b of $("guess").querySelectorAll("button")) b.onclick = () => {
  if (now) now.guess = +b.dataset.n;
  for (const x of $("guess").querySelectorAll("button")) x.setAttribute("aria-pressed", String(x === b));
};
$("tell").onclick = () => during("tell", () => say(false));
$("on").onclick = () => { if (busy === "on") { stop = true; controls(); } else during("on", () => say(true)); };
$("deny").onclick = () => choose({ say: now.lie, truth: now.truth, kind: "deny" });
$("wipe").onclick = () => choose({ say: now.lie, truth: now.truth, then: now.then, kind: now.kind, deny: now.deny });
$("mend").onsubmit = (event) => {
  event.preventDefault();
  now.truth = $("truth").value.trim().replace(/[.!?]+$/, "");
  if (!now.truth || now.truth === now.word) return $("truth").focus();
  $("board").scrollIntoView();
  during("mend", async () => {
    $("mend").hidden = true;
    now.well = false;
    while (!now.well && now.sorry < MOST) now.well = await once(true);
    await result();
  });
};
for (const x of document.querySelectorAll(".of")) x.textContent = KNOWS.length;
table(); controls();

const given = /^#say=(.+)/.exec(location.hash);
let first = LIES[0];
if (given) try {
  const { say, problem } = split(decodeURIComponent(given[1]).slice(0, 160));
  if (!problem) first = { say };
} catch { /* a damaged link opens the ordinary board */ }
during("put", async () => { await refresh("The AI is waking up. The first time this can take a minute"); await put(first); });
