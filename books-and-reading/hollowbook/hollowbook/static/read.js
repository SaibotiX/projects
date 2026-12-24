import { ask, doing, h } from "/static/common.js";

const token = location.pathname.split("/").pop();
const api = `/api/r/${token}`;
const main = document.getElementById("main");
const pocket = document.getElementById("pocket");
// Found words stay in this browser only. The giver sees nothing but the opened treasure.
const memory = `hollowbook-${token}`;
const mine = { found: {}, at: "cover", ...JSON.parse(localStorage.getItem(memory) ?? "{}") };
const keep = () => localStorage.setItem(memory, JSON.stringify(mine));
const count = () => Object.keys(mine.found).length;
let book, unfolded = false, saying = "", timer;

function closed() {
  pocket.hidden = true;
  const open = h("button", { "aria-label": `Open ${book.title}`, onclick: () => {
    room.classList.add("opening");
    setTimeout(() => titlepage(), matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 750);
  } }, h("img.cover", { src: `${api}/cover.jpg`, alt: `${book.title}, ${book.author}` }));
  const room = h(".closed", {}, open, h("p", {}, book.to ? `A book for ${book.to}. Open it.` : "A book for you. Open it."));
  main.replaceChildren(room);
}

const top = (at) => h(".top", {}, h("span", {}, book.title), h("select", { "aria-label": "Go to", onchange: (e) => turn(e.target.value) },
  h("option", { value: "title", selected: at === "title" }, "First page"),
  book.chapters.map((c, n) => h("option", { value: n, selected: at === n }, (c || `Part ${n + 1}`).slice(0, 60)))));

function titlepage() {
  mine.at = "title";
  keep();
  main.replaceChildren(h(".page", {}, top("title"), h(".titlepage", {}, h("h1", {}, book.title), h("p", { style: "margin-top:.8rem" }, book.author),
    book.to && h("p.to", {}, `For ${book.to}`),
    h("p.note", {}, book.dedication, book.from && `${book.dedication ? "\n" : ""}— ${book.from}`),
    h(".how", {}, h("p", {}, book.how), h("p", { style: "margin:0" }, "In this room you can simply tap a word, or type it below. If you get stuck, ask for help.")),
    h("button.main", { onclick: () => turn(0) }, "Begin to read"))));
  scrollTo(0, 0);
  pocket.hidden = true;
}

const turn = (where) => (where === "title" ? titlepage() : chapter(Number(where)));

async function chapter(n, look) {
  const { html } = await ask(`${api}/chapter/${n}`);
  mine.at = n;
  keep();
  const title = book.chapters[n] || `Part ${n + 1}`;
  const text = h(".text", { lang: book.lang, onclick: tap });
  text.innerHTML = html; // Escaped by the server, which made it.
  text.prepend(h(`h2${title.length > 60 ? ".lengthy" : ""}`, {}, title));
  for (const item of text.querySelectorAll(".lost li")) {
    const number = Number(item.id.slice(1));
    const input = h("input", { "aria-label": `Word ${number + 1}`, autocapitalize: "none", autocomplete: "off", spellcheck: false });
    item.append(h("form", { onsubmit: doing(async () => {
      if (!input.value.trim()) return;
      if (!(await found(input.value, number))) throw new Error("Not that one. It stands word for word in this chapter.");
    }) }, input, h("button", {}, "Fill in")));
  }
  const last = n === book.chapters.length - 1;
  main.replaceChildren(h(".page", {}, top(n), text, h(".turn", {},
    h("button", { onclick: () => turn(n ? n - 1 : "title") }, "Back"),
    last ? h("small", {}, book.source) : h("button.main", { onclick: () => turn(n + 1) }, "Next chapter"))));
  mark();
  if (look === undefined) scrollTo(0, 0);
  else {
    const p = document.getElementById(`p${look}`);
    p.scrollIntoView({ block: "center" });
    p.classList.add("look");
    setTimeout(() => p.classList.remove("look"), 6000);
  }
  bar();
}

// Shows found words in the text: a filled dot, a filled hole.
function mark() {
  const words = new Set(Object.values(mine.found));
  for (const dot of main.querySelectorAll(".dot")) {
    const word = (dot.textContent + (dot.nextSibling?.textContent ?? "")).match(/^\p{L}+/u)?.[0].toLowerCase();
    dot.classList.toggle("got", words.has(word));
  }
  for (const item of main.querySelectorAll(".lost li")) {
    const word = mine.found[item.id.slice(1)];
    if (!word) continue;
    const hole = item.querySelector(".hole");
    if (hole) hole.textContent = word;
    else if (item.querySelector("form")) item.append(h("b", {}, word));
    item.querySelector("form")?.remove();
  }
}

async function found(word, wanted) {
  const { n } = await ask(`${api}/check`, { word });
  if (n === null || (wanted !== undefined && n !== wanted)) return false;
  const fresh = !(n in mine.found);
  mine.found[n] = word.trim().toLowerCase();
  keep();
  mark();
  say(fresh ? `“${mine.found[n]}” is word ${n + 1}.` : `You already have “${mine.found[n]}”.`);
  return true;
}

function say(text) {
  saying = text;
  clearTimeout(timer);
  timer = setTimeout(() => { saying = ""; bar(); }, 3500);
  bar();
}

async function tap(event) {
  if (event.target.closest(".lost, a, button") || !getSelection().isCollapsed) return;
  let node, at;
  if (document.caretPositionFromPoint) ({ offsetNode: node, offset: at } = document.caretPositionFromPoint(event.clientX, event.clientY) ?? {});
  else { const range = document.caretRangeFromPoint(event.clientX, event.clientY); node = range?.startContainer; at = range?.startOffset; }
  const para = node?.parentElement?.closest("p");
  if (!para || node.nodeType !== Node.TEXT_NODE) return;
  // The dotted letter is an element of its own, so the word is looked for in the whole paragraph.
  const walk = document.createTreeWalker(para, NodeFilter.SHOW_TEXT);
  let before = 0;
  while (walk.nextNode() && walk.currentNode !== node) before += walk.currentNode.length;
  const text = para.textContent, spot = before + at;
  const start = text.slice(0, spot).match(/\p{L}*$/u).index;
  const word = text.slice(start).match(/^\p{L}+/u)?.[0];
  if (!word) return;
  try {
    if (!(await found(word))) say(`“${word}” is only a word.`);
  } catch (error) { say(error.message); }
}

function bar() {
  const all = count() === 24;
  const typed = h("input", { "aria-label": "A word that you found", placeholder: "A word you found", autocapitalize: "none", autocomplete: "off", spellcheck: false });
  const inside = unfolded && h(".inside", { id: "inside" },
    h("ol", {}, Array.from({ length: 24 }, (_, n) => h(n in mine.found ? "li.got" : "li", {}, mine.found[n] ?? "…"))),
    all ? null : h("form", { onsubmit: doing(async () => {
      if (typed.value.trim() && !(await found(typed.value))) throw new Error(`“${typed.value.trim()}” is not one of the 24.`);
    }) }, typed, h("button", {}, "Add")),
    all ? null : h(".row", {}, h("button", { onclick: doing(async () => {
      const hint = await ask(`${api}/hint`, { have: Object.keys(mine.found).map(Number) });
      unfolded = false;
      await chapter(hint.chapter, hint.paragraph);
      say(`Word ${hint.n + 1} is in the bright paragraph.`);
    }) }, "Help me with the next one"), h("small", { style: "color:#dce6e2" }, "Your words stay in this browser.")));
  pocket.hidden = false;
  pocket.replaceChildren(...[inside, h(".bar", {},
    h("div", {}, h(".say", { role: "status" }, saying || (all ? "All 24 words" : `${count()} of 24 words`)),
      h(".pips", { "aria-hidden": true }, Array.from({ length: 24 }, (_, n) => h(n in mine.found ? "i.got" : "i")))),
    h(".row", { style: "flex-wrap:nowrap;gap:.6rem" }, h("button", { "aria-expanded": unfolded, onclick: () => { unfolded = !unfolded; bar(); pocket.querySelector(unfolded ? "input" : "button")?.focus(); } }, unfolded ? "Close" : all ? "Words" : "Your words"),
      all && h("button.main", { onclick: vault }, "Open it")))].filter(Boolean));
}

const words = () => Array.from({ length: 24 }, (_, n) => mine.found[n]);

// The hollow in the pages, with as many coins as there is room for.
function hollow(full) {
  const coins = full ? [[178, 118, 0], [226, 124, 1], [274, 117, 2], [203, 104, 3], [250, 103, 4], [227, 90, 5]] : [];
  const picture = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 230" role="img" aria-label="${full ? "Coins in a hollow book" : "An empty hollow book"}">
    <path d="M14 46 L446 46 L456 212 L4 212Z" fill="#123f49"/><path d="M26 38 Q130 22 230 42 L230 196 Q124 178 16 198Z" fill="#e6e1cd"/>
    <path d="M434 38 Q330 22 230 42 L230 196 Q336 178 444 198Z" fill="#f4efdf"/>
    <path d="M24 192 Q126 172 230 190 Q334 172 436 192" fill="none" stroke="#b9b29a" stroke-width="2"/>
    <path d="M132 66 L328 66 L336 150 L124 150Z" fill="#241c17"/><path d="M132 66 L328 66 L322 80 L138 80Z" fill="#5a4a3c"/><path d="M132 66 L138 80 L132 150 L124 150Z" fill="#46382d"/><path d="M328 66 L322 80 L328 150 L336 150Z" fill="#46382d"/>
    ${[52, 66, 80, 94, 108, 122, 136, 150, 164].map((y) => `<path d="M40 ${y}h70M350 ${y}h70" stroke="#a9a28c" stroke-width="2"/>`).join("")}
    ${coins.map(([x, y, n]) => `<g class="coin" style="animation-delay:${0.25 + n * 0.13}s"><ellipse cx="${x}" cy="${y + 7}" rx="27" ry="15" fill="#80570f"/><ellipse cx="${x}" cy="${y}" rx="27" ry="15" fill="#e2b04a"/><ellipse cx="${x}" cy="${y}" rx="19" ry="9.5" fill="none" stroke="#99701d" stroke-width="2"/></g>`).join("")}</svg>`;
  const el = h("div");
  el.innerHTML = picture;
  return el;
}

function vault() {
  unfolded = false;
  pocket.hidden = true;
  const page = (...parts) => { main.replaceChildren(h(".page", {}, h(".top", {}, h("span", {}, book.title), h("button.plain", { onclick: () => turn(mine.at) }, "Back to the story")), h(".vault", {}, ...parts))); scrollTo(0, 0); };
  const answer = h("input", { id: "answer", autocomplete: "off", autocapitalize: "none", required: true });
  const again = mine.found[book.repeat];
  const unlock = doing(async () => reveal(page, await ask(`${api}/open`, { words: words(), answer: answer.value }), answer.value));
  page(h("h1", {}, "There is a room in this book."),
    h("p", { style: "margin-top:1rem" }, `You have 24 words. The 25th is one of them again: number ${book.repeat + 1}, “${again}”.`),
    book.question
      ? h("form.left", { onsubmit: unlock }, h("label", { htmlFor: "answer" }, book.question), h(".row", { style: "flex-wrap:nowrap" }, answer, h("button.main", {}, "Lift the pages")))
      : h(".row", { style: "justify-content:center" }, h("button.main", { onclick: unlock }, "Lift the pages")));
}

function reveal(page, inside, answer) {
  if (inside.state !== "full") {
    page(hollow(inside.state === "settling"), h("h1", {}, { settling: "It is still arriving.", empty: "Nothing yet.", opened: "This book has been opened.", back: "The hollow is empty." }[inside.state]),
      h("p", { style: "margin-top:1rem" }, { settling: `${inside.coins} XMR are on the way. They need about 20 minutes to settle. Come back then.`, empty: `${book.from || "The giver"} has not put anything in so far. Your words are right, so keep them.`, opened: mine.took ? `You took ${mine.took} XMR out of it. Now it is only a story again.` : `The ${inside.coins} XMR that were in it have been taken out. If that was not you, ask ${book.from || "the person who gave you the book"}.`, back: `${book.from || "The giver"} took the coins back.` }[inside.state]));
    return;
  }
  const claim = (address) => async () => {
    const got = await ask(`${api}/claim`, { words: words(), answer, address });
    mine.took = got.got;
    keep();
    page(hollow(true), h("h1", {}, "It is yours."), h("p.sum", {}, `${got.got} XMR`),
      h("p", {}, got.practice ? "They are in a practice wallet now. " : "They are on the way to your wallet, and will settle there in about 20 minutes. ", "A tiny part went to the network as postage."),
      h("p", {}, "The book remembers nothing. It is only a story again."));
  };
  const address = h("input", { id: "address", required: true, autocomplete: "off", spellcheck: false });
  page(hollow(true), h("p.sum", {}, `${inside.coins} XMR`), h("p", {}, `You read every word${book.from ? `, and ${book.from} hoped you would` : ""}.`),
    h(".left", {},
      book.practice && h("div", {}, h("p", {}, "These are practice coins: a real purse on a private network, worth nothing."), h(".row", {}, h("button.main", { onclick: doing(claim("practice")) }, "Take them out"))),
      h("details", { open: !book.practice, style: "margin-top:1.6rem" }, h("summary", {}, "Send them to my own wallet"),
        h("p", {}, "Monero is money on the internet. To keep it you need a wallet, a free app such as Cake Wallet on a phone or Feather on a computer. Choose “receive” there and copy the address."),
        h("form", { onsubmit: doing(async () => claim(address.value)()) }, h("label", { htmlFor: "address" }, "Your address"), address, h("button.main", { style: "margin-top:.8rem" }, "Send"))),
      h("details", {}, h("summary", {}, "Leave them in the book for now"),
        h("p", {}, "Nothing runs out. These 25 words, in this order, are the key. They open the purse in any Monero wallet", book.question && ", together with your answer", ". Write them on paper, and show them to nobody."),
        h("p.long", {}, inside.words))));
}

ask(api).then((answer) => {
  book = answer;
  document.title = book.title;
  if (mine.at === "cover") closed();
  else turn(mine.at);
}).catch((error) => main.replaceChildren(h(".page", {}, h("h1", {}, "No book here"), h("p.problem", {}, error.message))));
