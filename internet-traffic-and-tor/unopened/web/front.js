"use strict";
// The front page: what is typed goes out through the wire letter by letter, and the listener's guess comes back.
const who = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");
const ROUND = 1024;
let sent = null, busy = false, weighed = [];
const step = () => ($("fill").checked ? ROUND : 0);

async function send() {
  if (busy) return;
  busy = true;
  try {
    while (sent !== $("word").value + step()) {
      sent = $("word").value + step();
      show(await ask("/api/type", {who, text: $("word").value, step: step()}));
    }
    $("trouble").textContent = "";
  } catch (error) {
    sent = null;
    $("trouble").textContent = error.message;
  }
  busy = false;
}

function envelopes() {
  const largest = Math.max(600, ...weighed.map((l) => l.down));
  $("letters").replaceChildren(...weighed.slice(-9).map((l) => el("div", {},
    el("span", {class: "sealed up", style: "width:14px"}), el("span", {class: "sealed", style: `width:${Math.round(l.down / largest * 62)}%`}),
    el("span", {class: "weight"}, thousands(l.down)))));
}

function show(got) {
  weighed = got.typed ? [...weighed, ...got.letters] : [];
  envelopes();
  $("tries").hidden = Boolean(got.typed);
  $("hits").hidden = !got.typed;
  $("hits").replaceChildren(...got.suggestions.map(([name, slug]) => el("li", {}, el("button", {onclick: () => read(slug)}, name))));
  const post = got.post;
  if (!got.typed) {
    $("told").textContent = "Nothing yet. Every letter you type sends a sealed question and brings back a sealed answer.";
    $("guess").textContent = $("why").textContent = "";
  } else if (!post) {
    $("told").textContent = "The listener writes:";
    $("guess").textContent = "?".repeat(got.typed.length);
    $("why").textContent = "All envelopes weigh the same now. The listener can count your letters and no more.";
  } else {
    $("told").textContent = "The listener writes:";
    const [first, ...others] = post.fits;
    $("guess").textContent = (first ?? "") + "?".repeat(first === undefined ? post.length : post.lost);
    $("why").textContent = post.lost ? "The library has nothing under these letters, so its answer is always the same empty one. There the listener loses you."
      : others.length ? `or ${others.slice(0, 6).join(", ")}. The next letter will tell.` : "";
  }
}

async function read(slug) {
  $("told").textContent = "The listener is weighing.";
  try {
    const got = await ask("/api/open", {who, page: slug, step: step()});
    $("page").innerHTML = got.html;  // our own texts, reduced to a few plain tags when they were taken over
    for (const link of $("page").querySelectorAll("a")) {
      link.addEventListener("click", (event) => { event.preventDefault(); read(link.getAttribute("href").split("/").pop()); });
    }
    $("page").scrollTop = 0;
    $("searching").hidden = true;
    $("reading").hidden = false;
    weighed = [...weighed, {down: got.down}];
    envelopes();
    $("told").textContent = "The listener writes: this one is reading";
    $("guess").textContent = got.many === 1 ? got.fits[0] : `one of ${got.many} pages`;
    $("why").textContent = got.many === 1 ? `Of ${thousands(got.of)} pages in the library only this one weighs that much. Follow a link and see.`
      : got.many < 7 ? `${got.fits.join(", or ")}.` : `Among them ${got.fits.slice(0, 5).join(", ")}. The envelope says no more.`;
    $("trouble").textContent = "";
    page = slug;
  } catch (error) {
    $("trouble").textContent = error.message;
  }
}
let page = null;

$("word").addEventListener("input", send);
$("word").addEventListener("focus", () => { if (matchMedia("(max-width: 760px)").matches) document.querySelector(".wire").scrollIntoView(); });
for (const example of $("tries").querySelectorAll("button")) {
  example.addEventListener("click", async () => {
    $("tries").hidden = true;
    for (let n = 1; n <= example.textContent.length; n++) {
      $("word").value = example.textContent.slice(0, n);
      send();
      await new Promise((later) => setTimeout(later, 260));
    }
    $("word").focus();
  });
}
$("back").addEventListener("click", () => { $("reading").hidden = true; $("searching").hidden = false; page = null; weighed = []; sent = null; $("word").value = ""; send(); $("word").focus(); });
$("fill").addEventListener("change", () => {
  $("cost").textContent = $("fill").checked ? "Every answer is filled with random letters up to the next 1,024 bytes." : "One change at the library, nothing at your end.";
  weighed = [];
  if (page) read(page);
  else if ($("word").value) again();
});
/** The same word once more from its first letter, so that all its envelopes are shown in the new way. */
async function again() {
  const word = $("word").value;
  await ask("/api/type", {who, text: "", step: step()}).catch(() => {});
  if (word === $("word").value) { sent = null; send(); }
}
if ($("word").value) again();
