// Pages other than the room itself.
import { act, call, copy, h, keep, money, seam, split, timeLeft, toast, top } from "./base.js";
import { room } from "./room.js";
import { tryout } from "./tryout.js";

const app = document.getElementById("app");

function hero() {
  const words = () => [
    h("h1", {}, "Can’t decide? Let people change your mind."),
    h("p", {}, "Ask a question with two answers and put a small purse behind it. People talk to you. Whoever moves you is paid for every step, whichever way you move."),
  ];
  const over = h("div", { class: "over", "aria-hidden": "true", inert: true }, h("div", { class: "in" }, words()));
  const box = h("section", { class: "hero" }, h("div", { class: "in" }, words()), over);
  box.needle = (p) => box.style.setProperty("--p", p + "%");
  box.needle(50);
  return box;
}

function card(r) {
  const points = r.path.map((p, i) => `${p},${r.path.length > 1 ? (i / (r.path.length - 1)) * 100 : 0}`);
  if (r.path.length === 1) points.push(r.path[0] + ",100");
  const link = h("a", { class: "question", href: "/r/" + r.id });
  link.innerHTML = `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="ground" d="M0 0L${points.join("L")}L0 100Z"/><polyline class="line" points="${points.join(" ")}"/></svg>`;
  const state = r.state === "open"
    ? `${money(r.purse)} · ${timeLeft(r.closes_at - Date.now() / 1000)} left`
    : "Decided: " + ({ a: r.a, b: r.b, neither: "neither" }[r.decision] || "time ran out");
  link.append(h("div", {}, h("h3", {}, r.question),
    h("p", {}, `${r.a} ${r.needle}% · ${r.b} ${100 - r.needle}%`),
    h("p", { class: "small" }, state, " ", r.scripted ? h("span", { class: "tag" }, "scripted") : null)));
  return link;
}

async function home() {
  const head = hero(), list = h("div", { class: "questions" });
  app.replaceChildren(top(), h("main", {}, head, tryout(head.needle),
    h("section", { class: "plain" }, h("h2", {}, "People who can’t decide right now"), list,
      h("p", { class: "small" }, "Most questions are not listed here: they go only to the people who get the link."))),
    foot());
  const [rooms, chair] = await Promise.all([call("/rooms"), call("/chair")]);
  list.append(...rooms.map(card));
  if (rooms.some((r) => r.id === chair.id && r.state === "open")) {
    list.after(h("p", {}, "To feel the other side: ",
      h("a", { href: `/r/${chair.id}?seat=jonas#key=${chair.key}` }, "sit in Jonas’s chair and move his needle"), "."));
  }
}

const foot = () => h("footer", {},
  h("p", {}, "This is a practice town: a private Monero chain with worthless coins."),
  h("a", { href: "/help" }, "How it works, and how to stay safe"));

function ask() {
  const a = h("input", { id: "fa", maxlength: 28, required: true, placeholder: "Take the job" });
  const b = h("input", { id: "fb", maxlength: 28, required: true, placeholder: "Stay where I am" });
  const bar = split("the first", "the second", 50);
  const names = () => bar.rename(a.value.trim() || "the first", b.value.trim() || "the second");
  a.addEventListener("input", names);
  b.addEventListener("input", names);
  const radio = (name, options, chosen) => options.map(([value, text]) =>
    h("label", {}, h("input", { type: "radio", name, value, checked: value === chosen }), h("span", {}, text)));
  const own = h("input", { type: "number", name: "own", min: "0.01", max: "100", step: "0.0001", "aria-label": "Your own amount in XMR", placeholder: "other amount" });
  own.addEventListener("input", () => form.querySelectorAll("[name=purse]").forEach((r) => (r.checked = !own.value && r.value === "0.3")));
  const form = h("form", { class: "ask", onsubmit: act(async () => {
    const f = new FormData(form);
    const made = await call("/rooms", {
      question: f.get("question"), a: a.value, b: b.value, story: f.get("story"), name: f.get("name"),
      start: bar.value, hours: +f.get("hours"), purse: Math.round((own.value || f.get("purse")) * 1e6) * 1e6,
      listed: f.get("listed") === "1",
    });
    keep.set("room/" + made.id, made.key);
    location.href = "/r/" + made.id;
  }) },
    h("h1", {}, "What can’t you decide?"),
    h("label", { for: "fq" }, "Your question"),
    h("input", { id: "fq", name: "question", maxlength: 140, required: true, placeholder: "New job in Lisbon, or stay?" }),
    h("div", { class: "halves" }, h("div", { class: "a" }, h("label", { for: "fa" }, "One answer"), a), h("div", { class: "b" }, h("label", { for: "fb" }, "The other"), b)),
    h("p", { class: "label" }, "Where are you today? Drag the border."), bar,
    h("label", { for: "fs" }, "What should people know? "),
    h("textarea", { id: "fs", name: "story", maxlength: 1500, rows: 5, placeholder: "What pulls you each way, and what have you thought of already? Leave out names of other people." }),
    h("label", { for: "fn" }, "Your name in the room"),
    h("input", { id: "fn", name: "name", maxlength: 24, placeholder: "any name, or leave empty for a made-up one" }),
    h("fieldset", {}, h("legend", {}, "The purse"),
      h("p", { class: "small" }, "It is cut into 100 steps. Move from 40% to 55% because of a message, and its writer has earned 15 of them. Once paid in, the purse goes to the people who wrote, however little they moved you. So you have no reason to pretend, and they can believe your needle."),
      h("div", { class: "options" }, radio("purse", [["0.1", "0.1 XMR"], ["0.3", "0.3 XMR"], ["1", "1 XMR"]], "0.3"), own)),
    h("fieldset", {}, h("legend", {}, "When must it be decided?"),
      h("div", { class: "options" }, radio("hours", [["1", "In an hour"], ["6", "In six hours"], ["24", "This time tomorrow"], ["72", "In three days"], ["168", "In a week"]], "24"))),
    h("fieldset", {}, h("legend", {}, "Who may come?"),
      h("div", { class: "options" }, radio("listed", [["0", "Only people I send the link to"], ["1", "Everybody: show it on the first page"]], "0"))),
    h("button", { class: "main" }, "Go on to the purse"));
  app.replaceChildren(top(), h("main", { class: "plain narrow" }, form), foot());
}

function help() {
  const part = (title, ...text) => h("section", {}, h("h2", {}, title), text.map((t) => (typeof t === "string" ? h("p", {}, t) : t)));
  app.replaceChildren(top(), h("main", { class: "plain narrow words" },
    h("h1", {}, "How it works"),
    part("If you can’t decide", "Ask a question with two answers and say where you stand now. People write to you. When a message changes something in you, press “This moved me” under it and drag the border. The line that runs down the conversation is your mind, and it stays there to be read again.",
      "The purse has 100 steps. Each step you move belongs to the person whose message moved you. When you have decided, the whole purse is shared out by those steps. If time runs out before you decide, the same happens by itself."),
    part("If you like to talk people round", "Open a question and write. No account and no name are needed. You earn for moving somebody, not for the direction, so say what you really think is missing. If you earn something, give a Monero address, during the talk or any time later from the same browser."),
    part("Why believe the needle?", "Because hiding the truth saves nothing. The purse is never returned once somebody has written, not even if you say that nobody moved you: then you must choose who gets it. It comes back only if nobody wrote at all. What cannot be ruled out is that someone who asks also writes under a second name and moves toward it. Nobody can see that from outside."),
    part("If somebody lies", "Press “Not true”. The message is crossed out and earns nothing, and its steps go back into the purse for others. This does not give you any money back."),
    part("What Monero does here", "Monero is money that moves without names. A colleague can tell you the truth about your new firm, and be paid, and you will not learn from the payment who it was. The outside world sees neither who paid nor how much nor to whom. A bank transfer would have both names on it.",
      "Before anybody writes, the room shows a signed proof that the purse is really there and unspent. Press “Is the money real?” in any room."),
    part("Leaving and keeping people away", "Whoever asked can put a person out of the room. Anybody can hide a person, for themselves only. Whoever wrote can leave and take their words along; what they earned stays theirs. “Report” sends a message to the host, who can remove it or close the room."),
    part("What this is not for", "It is for grown-ups, and for choices where both answers are all right. Not for emergencies, illness, the law, or whether to hurt yourself or anybody else. A stranger who is paid for moving you is not a doctor, and some strangers have reasons of their own. If life is at stake, call your local emergency number or find a free helpline at findahelpline.com."),
    part("What the host can see", "The host of this site holds the purse until the end and can read every room, also those that are not listed. No internet addresses are written down. Leave out names of other people."),
    part("Your place in a room", "Your browser keeps the key to your seat. If you clear its data, the seat is gone. In the room, “My key” gives you a link for another device. Do not send that link to anybody.")), foot());
}

async function host() {
  const key = location.hash.startsWith("#key=") ? location.hash.slice(5) : keep.get("host") || "";
  const reports = await call("/host", null, key);
  keep.set("host", key);
  history.replaceState(null, "", "/host");
  const settle = (report, action) => act(async () => { await call("/host", { report, action }, key); await host(); });
  app.replaceChildren(top(), h("main", { class: "plain narrow" }, h("h1", {}, "Reports"),
    reports.length ? reports.map((r) => h("article", { class: "card report" },
      h("p", {}, h("a", { href: "/r/" + r.room }, r.question)),
      h("blockquote", {}, r.entry ? (r.removed ? "(already gone)" : r.text) : "The whole room"),
      h("p", {}, "Reason: ", r.reason),
      h("div", { class: "buttons" },
        r.entry && !r.removed ? h("button", { onclick: settle(r.id, "remove") }, "Remove the message") : null,
        h("button", { onclick: settle(r.id, "close") }, "Close the room"),
        h("button", { onclick: settle(r.id, "dismiss") }, "Nothing wrong")))) : h("p", {}, "Nobody has reported anything.")), foot());
}

const path = location.pathname;
const pages = { "/": home, "/ask": ask, "/help": help, "/host": host };
const found = path.match(/^\/r\/([\w-]+)$/);
const page = found ? () => room(app, found[1]) : pages[path];
Promise.resolve(page ? page() : Promise.reject(new Error("This page does not exist."))).catch((error) =>
  app.replaceChildren(top(), h("main", { class: "plain narrow" }, h("h1", {}, "That did not work"), h("p", {}, error.message), h("a", { class: "button main", href: "/" }, "To the first page")), foot()));
