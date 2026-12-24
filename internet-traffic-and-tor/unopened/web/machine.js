"use strict";
// Laying known phrases along a row of word lengths, as code breakers lay a guessed word along a cipher.
const number = Number(new URLSearchParams(location.search).get("talk")) || 0;
let sizes = [], phrases = [], laid = [], chosen = null, opened = null, filled = false;
const words = (phrase) => phrase.split(" ");
// Bytes, not letters, are what the wire shows; all texts here are plain letters, where both are the same.
const places = (phrase) => sizes.map((_, n) => n).filter((n) => words(phrase).every((w, k) => sizes[n + k] === w.length && !laid[n + k]));

function draw() {
  const starts = new Set(chosen === null || opened ? [] : places(phrases[chosen]));
  const inside = new Set([...starts].flatMap((n) => words(phrases[chosen]).map((_, k) => n + k)));
  $("speech").replaceChildren(...sizes.map((size, n) => {
    const text = opened ? opened[n] : laid[n]?.word;
    const wrong = opened && laid[n] && laid[n].word !== opened[n];
    return el("button", {class: `piece${text ? (opened && !laid[n] ? " open" : " laid") : ""}${inside.has(n) ? " fit" : ""}${wrong ? " wrong" : ""}`,
      style: `width:${Math.max(20, size * 10.4 + 10)}px`, "aria-label": text || `${size} characters`, onclick: () => press(n, inside), disabled: Boolean(opened) || filled},
      text || "", el("small", {}, String(size)));
  }));
  $("phrases").replaceChildren(...phrases.map((phrase, n) => {
    const count = filled ? 0 : places(phrase).length;
    return el("button", {"aria-pressed": String(n === chosen), class: count ? null : "none", disabled: Boolean(opened) || filled,
      onclick: () => { chosen = n === chosen ? null : n; draw(); tell(n === chosen ? (count ? `Fits in ${count} ${count === 1 ? "place" : "places"}.` : "Fits nowhere that is still free.") : hint); }}, phrase);
  }));
}
let hint = "";
const tell = (text) => { $("tip").textContent = text; };

function press(n, inside) {
  if (laid[n]) {  // takes the whole phrase away again
    const group = laid[n].group;
    laid = laid.map((l) => (l && l.group === group ? undefined : l));
  } else if (inside.has(n)) {
    const phrase = words(phrases[chosen]);
    const start = places(phrases[chosen]).find((s) => n >= s && n < s + phrase.length);
    const group = Symbol(phrases[chosen]);
    phrase.forEach((word, k) => { laid[start + k] = {word, group}; });
    chosen = null;
  } else {
    const box = el("input", {type: "text", maxlength: sizes[n], "aria-label": `A word of ${sizes[n]} characters`, autocapitalize: "none", autocomplete: "off",
      style: `width:${Math.max(44, sizes[n] * 11 + 26)}px;padding:5px 8px;height:38px`});
    let done = false;
    const lay = () => {
      if (done) return;
      done = true;
      if (box.value.length === sizes[n]) laid[n] = {word: box.value, group: Symbol(box.value)};
      else if (box.value) tell(`This envelope holds ${sizes[n]} characters, with comma or full stop.`);
      draw();
    };
    box.addEventListener("keydown", (event) => { if (event.key === "Enter") lay(); if (event.key === "Escape") { box.value = ""; lay(); } });
    box.addEventListener("blur", () => setTimeout(lay, 200));  // a press on a phrase must reach it before all is drawn anew
    $("speech").children[n].replaceWith(box);
    box.focus();
    return;
  }
  draw();
}

async function open() {
  try {
    const got = await ask(`/api/talk/${number}/open`, {});
    opened = got.answer.split(" ");
    const mine = Number(document.querySelector("#questions input:checked").value);
    const right = laid.filter((l, n) => l && l.word === opened[n]).length, all = laid.filter(Boolean).length;
    chosen = null;
    draw();
    tell("");
    const labels = $("questions").querySelectorAll("label");
    $("end").replaceChildren(
      el("h2", {}, mine === got.right ? "That was the question." : "It was another question."),
      el("p", {class: "says", style: "font-size:1.35rem"}, labels[got.right].textContent),
      el("p", {}, `You laid ${all} of ${opened.length} words, and ${right} of them were right.${all ? "" : " You guessed without laying any."}`),
      el("p", {}, "In 2024 researchers let a language model do this work. It rebuilt 29 of 100 answers of real chat machines and found the subject of 55."),
      el("p", {}, "It works because the answer is sent while it is being written. Here a piece is a whole word; real machines send parts of words, or several at once."));
    $("open").disabled = true;
  } catch (error) {
    $("trouble").textContent = error.message;
  }
}

async function load() {
  try {
    const got = await ask(`/api/talk/${number}${filled ? "/filled" : ""}`);
    ({sizes, phrases, hint} = got);
    laid = [];
    chosen = null;
    tell(filled ? "Every piece is 32 characters long now. No phrase fits anywhere better than another." : hint);
    if (!$("questions").children.length) {
      $("questions").append(...got.questions.map((question, n) => el("label", {}, el("input", {type: "radio", name: "question", value: n, onchange: () => { $("open").disabled = filled || Boolean(opened); }}), question)));
      $("more").append(...Array.from({length: got.of}, (_, n) => n === number ? el("strong", {}, `Conversation ${n + 1}`) : el("a", {href: `/machine?talk=${n}`}, `Conversation ${n + 1}`)),
        el("a", {href: "/crowd"}, "Next: who is writing to whom?"));
    }
    draw();
  } catch (error) {
    $("trouble").textContent = error.message;
  }
}
$("open").addEventListener("click", open);
$("fill").addEventListener("change", () => { filled = $("fill").checked; $("open").disabled = filled || !document.querySelector("#questions input:checked"); load(); });
load();
