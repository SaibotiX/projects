"use strict";
// Today's evening: each envelope starts with every page of its weight; comparing two neighbours strikes out pages without a link.
const asked = Number(new URLSearchParams(location.search).get("evening"));
const number = Number.isInteger(asked) && asked > 0 && asked < 9999999 ? asked : today();
let titles, next, left = [], letters = [], looks = 0;

function draw() {
  $("evening").replaceChildren(...letters.map((letter, n) => el("div", {class: "letter"},
    el("div", {class: "sealed", title: `${letter.weight} bytes`}, el("span", {}, letter.clock)),
    el("div", {}, el("div", {class: "count"}, String(left[n].length)), el("div", {class: "quiet"}, left[n].length === 1 ? "page" : "pages fit")),
    el("ul", {tabindex: left[n].length > 6 ? "0" : null, "aria-label": `Pages for the envelope of ${letter.clock}`},
      ...left[n].map((slug) => el("li", {class: left[n].length === 1 ? "sure" : null}, titles[slug]))))));
  $("between").replaceChildren(...letters.slice(1).map((_, n) => el("button", {class: "plain", onclick: () => compare(n)}, `Lay ${n + 1} beside ${n + 2}`)));
  if (left.every((l) => l.length === 1)) finish();
}

function compare(n) {
  looks++;
  const from = left[n].filter((a) => next[a].some((b) => left[n + 1].includes(b)));
  const to = left[n + 1].filter((b) => from.some((a) => next[a].includes(b)));
  const struck = left[n].length + left[n + 1].length - from.length - to.length;
  [left[n], left[n + 1]] = [from, to];
  draw();
  $("trouble").textContent = "";
  if (left.every((l) => l.length === 1)) $("which").textContent = "";
  else $("which").textContent = struck ? `${struck} ${struck === 1 ? "page" : "pages"} struck out.` : "Nothing new from these two at the moment. A neighbour that has become shorter may help.";
  $("between").children[n]?.focus();
}

async function finish() {
  $("between").replaceChildren();
  try {
    const {walk} = await ask(`/api/evening/${number}/open`, {});
    const right = walk.every(([slug], n) => left[n][0] === slug);
    $("end").hidden = false;
    $("end").replaceChildren(
      el("h2", {}, right ? "You know what the stranger read. You opened nothing." : "The envelopes say something else."),
      el("p", {class: "says", style: "font-size:1.4rem"}, walk.map(([, title]) => title).join(", then ")),
      el("p", {}, `It took you ${looks} looks. A person who reads these five pages in this order has told nobody. The one who runs the Wi-Fi, the internet provider and the office network were able to know it all the same.`),
      el("h3", {}, "What would have helped"),
      el("p", {}, "Rounding to 64 bytes was not enough, because the links between the pages give the rest away. Rounded to 1,024 bytes, the library has only four sorts of envelopes, and the rarest sort still fits twelve pages. Tor Browser helps too: everything travels in pieces of one size, and the listener does not even see that it was the health library. It still sees how much was loaded and when."),
      el("div", {class: "row"}, el("a", {class: "button", href: `/stranger?evening=${Math.floor(Math.random() * 1e6) + 1}`}, "Another evening"), el("a", {href: "/machine"}, "Next: what was the machine asked?")));
  } catch (error) {
    $("trouble").textContent = error.message;
  }
}

(async () => {
  try {
    const [book, evening] = await Promise.all([ask("/api/notebook"), ask(`/api/evening/${number}`)]);
    titles = Object.fromEntries(book.pages.map(([slug, title]) => [slug, title]));
    next = Object.fromEntries(book.pages.map(([slug, , , links]) => [slug, links]));
    letters = evening.letters;
    left = letters.map((letter) => book.pages.filter((p) => p[2] === letter.weight).map((p) => p[0]));
    $("which").textContent = number === today() ? "This is the evening of today. There is a new one tomorrow. The stranger is played by the computer." : "The stranger is played by the computer.";
    draw();
  } catch (error) {
    $("trouble").textContent = error.message;
  }
})();
