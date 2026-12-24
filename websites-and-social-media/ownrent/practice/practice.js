
// The practice around the page. None of this is part of what a host serves.
const PRACTICE = {state: null, last: null, busy: false};
async function practiceDo(what, body) {
  PRACTICE.last = null;
  await ask(FACTS.practice + "/practice/" + what, body, 30000);
  PRACTICE.busy = true;
}
const practiceIdle = async () => { do { await new Promise(r => setTimeout(r, 300)); await practiceLook(); } while (PRACTICE.busy); if (PRACTICE.state.trouble) throw Object.assign(new Error(PRACTICE.state.trouble), {told: true}); };
async function practicePay(address, amount) { await practiceDo("pay", {address, amount}); await practiceIdle(); await lookAll(); }
const practicePen = page => ask(FACTS.practice + "/practice/pen", {page});
async function practiceFirst() {
  for (;;) {
    await practiceLook();
    const s = PRACTICE.state;
    if (s && s.started) return s.first;
    $("#tx").replaceChildren(el("h2", {}, "The practice is starting"), el("p", {}, "A private chain, five hosts and four pages are set up on this computer. The first start takes a minute or two."),
      el("p", {}, el("b", {}, s && s.busy ? s.busy.what + (s.busy.of ? ": " + s.busy.done + " of " + s.busy.of : "") + "…" : "One moment…")));
    $("#dy").textContent = "…";
    await new Promise(r => setTimeout(r, 700));
  }
}
async function practiceLook() {
  try { PRACTICE.state = await ask(FACTS.practice + "/practice"); PRACTICE.busy = !!PRACTICE.state.busy; } catch { PRACTICE.state = null; }
  practiceStrip();
}
async function practicePress(what, body, done) {
  const before = S.facts;
  try { await practiceDo(what, body); await practiceIdle(); await lookAll(); if (done) done(before, S.facts); }
  catch (e) { say(e.told ? e.message : "The practice does not answer. Is it still running?"); }
}
function practicePass(days) {
  say("");
  practicePress("pass", {days, page: S.page, walkers: days > 100}, (a, b) => {
    if (!a || !b || !b.totals || !a.totals) return say("Time has passed.");
    const paid = b.totals.paid - a.totals.paid, fed = b.totals.in - a.totals.in, moved = b.purse && a.purse && b.purse.n !== a.purse.n;
    if (b.state === "forgotten") say("Nobody woke it for as long as its hosts had promised to keep it. They let it go.");
    else if (a.state === "asleep" && b.state === "asleep") say("It sleeps on. It costs its hosts next to nothing, and they get nothing for it.");
    else if (b.state === "asleep" && b.totals.locked) say("Two keepers fell silent at once, so their purse is locked. The third made a new purse with other hosts. It is empty, and the page sleeps until a coin comes, or until one of the two is back with its key.");
    else if (b.totals.locked < a.totals.locked) say("A lost keeper came back, and with its key the locked coins came back too.");
    else if (b.state === "asleep") say("The purse is empty. The page does not vanish and nobody has to be ashamed: it goes to sleep and is kept.");
    else say((moved ? "A keeper had been silent for three days, so the next host took its place and the coins moved to a new purse. " : "")
      + (paid ? "It paid " + short(paid) + " XMR of rent by itself. " : "Rent is paid on the first of the month. ") + (fed ? "Two walkers fed it on the way. " : "") + "Nobody had to remember anything.");
  });
}
function practiceStrip() {
  const s = PRACTICE.state, box = $("#after"), f = S.facts;
  if (!s || !s.started) return;
  const waits = f && f.hosts && (f.state === "unread" || f.unread > 0 || Object.values(S.all).some(a => a && (a.state === "unread" || a.unread > 0)));
  const key = JSON.stringify([s, f && f.date, waits]);
  if (S.strip === key) return;
  S.strip = key;
  const held = document.activeElement && box.contains(document.activeElement) ? document.activeElement.id : "";
  const on = !!s.busy, button = (id, text, act, kind = "b") => el("button", {id, class: kind, disabled: on, onclick: act}, text);
  box.replaceChildren(el("div", {class: "practice"},
    el("div", {class: "row"}, button("t1", "Let a month pass", () => practicePass(30)), button("t2", "Let half a year pass", () => practicePass(182), "b o"),
      el("span", {}, on ? s.busy.what + (s.busy.of ? ": " + s.busy.done + " of " + s.busy.of : "") + (s.busy.of ? "" : "…") : "Today is " + (f && f.date ? long(f.date) : "") + ".")),
    waits ? el("div", {class: "row warn"}, el("span", {}, "The hosts have something to read before they show it."), button("rd", "Read it for them: they take it", () => practicePress("read", {page: S.page, take: true}, () => say("The hosts have read it and take it.")), "b"),
      button("rf", "They refuse it", () => practicePress("read", {page: S.page, take: false, reason: "not on my machine"}, () => say("The hosts have refused it. What they showed before stays.")), "b o")) : "",
    el("div", {class: "row"}, el("span", {}, "Switch a host off and let a month pass:"), ...s.hosts.map(h => el("button", {id: "h" + h.name, class: "sw" + (h.on ? " on" : ""), disabled: on, "aria-pressed": String(h.on), onclick: () =>
      practicePress("switch", {name: h.name, on: !h.on}, () => say(h.on ? h.name + " is switched off. The page is still here." : h.name + " is back.")) }, h.name + (h.on ? " is on" : " is off")))),
    el("details", {open: PRACTICE.open, ontoggle: e => { PRACTICE.open = e.target.open; }}, el("summary", {}, "Sit at a host’s own desk"), el("p", {}, "Read new pages, answer complaints, drop a page. Each opens in a new tab: ", ...s.hosts.filter(h => h.on).flatMap(h => [el("a", {href: h.url + "/desk#" + h.word, target: "_blank", rel: "noopener"}, h.name), "  "])))));
  if (held && document.getElementById(held)) document.getElementById(held).focus();
}
function practiceDraw() { practiceStrip(); }
$("#before").append(el("p", {class: "mock"}, "Practice. The pages are made up and the coins are worthless, but the hosts, the chain and the purses are real programs on this computer. All sums are fifty times larger than planned for real use, because fees on a new chain are."));
document.head.append(el("style", {}, ".mock{font-size:.92rem;margin:0 0 .8rem;color:#cdbbe3}.practice{box-shadow:inset 0 0 0 2px #6b5585;padding:.4rem .9rem .5rem;margin-top:.9rem}.practice details{margin:.2rem 0}.sw{background:#1d0d2d;color:#cdbbe3;border:0;border-left:8px solid #6b5585;padding:.35rem .7rem}.sw.on{color:#fff;border-color:#ffd84a}.sw:hover:enabled{background:#4d2d6e}"));
(async () => { for (;;) { await new Promise(r => setTimeout(r, PRACTICE.busy ? 500 : 1500)); if (PRACTICE.state && PRACTICE.state.started) await practiceLook(); } })();
