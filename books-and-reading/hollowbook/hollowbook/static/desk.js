import { ask, doing, h } from "/static/common.js";

const main = document.getElementById("main");
let shop;

const STATES = {
  draft: () => "not bound yet",
  empty: () => "nothing inside yet",
  settling: (g) => `${g.coins} XMR on its way`,
  full: (g) => `closed, ${g.coins} XMR inside`,
  opened: () => "opened",
  back: () => "you took it back",
};
const state = (g) => h(`span.state.${g.state}`, {}, STATES[g.state](g));
const day = (seconds) => new Date(seconds * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const time = (b) => (b.minutes < 60 ? `${b.minutes} minutes` : `${Math.round(b.minutes / 60)} hour${b.minutes < 90 ? "" : "s"}`);
const reading = (g) => `${shop.reading}/r/${g.token}`;
const cover = (src, alt) => h("img.cover", { src, alt });
const show = (...parts) => { main.replaceChildren(...parts); scrollTo(0, 0); };

function home() {
  const ready = shop.gifts.find((g) => g.example && g.book.slug === "library-boat" && g.state === "full");
  show(
    h(".hero", {},
      h("div", {},
        h("h1", {}, "Give a book with something real inside."),
        h("p", {}, "Choose a story for somebody. 24 of its own words, in the order in which they are read, become the key to a small purse of coins. Nobody can open it by shaking it. You have to read."),
        h(".row", {}, h("a.button.main", { href: "#/choose" }, "Make a book"),
          ready && h("a.button", { href: reading(ready), target: "_blank" }, "Read one first"))),
      ready && h("figure", {},
        h("a", { href: reading(ready), target: "_blank" }, cover(`/cover/gift/${ready.id}.jpg`, "The Library Boat, for you")),
        h("figcaption", {}, h("small", {}, "This one is for you. Ten minutes, and there is something in it.")))),
    h("section", {},
      h(".head", {}, h("h2", {}, "Books you gave"), h("small", {}, "You can always see whether one has been opened.")),
      shop.gifts.length ? h(".shelf", {}, shop.gifts.map((g) =>
        h("a", { href: `#/gift/${g.id}` }, cover(`/cover/gift/${g.id}.jpg`, ""),
          h("b", {}, g.to ? `For ${g.to}` : g.book.title), state(g),
          g.example && h("div", {}, h("small", {}, "an example")))))
        : h("p", {}, "None yet.")),
    stories(),
    h(".foot", {},
      h("div", {}, h("h3", {}, "What is in it?"), h("p", {}, h("small", {}, "Monero, a kind of money on the internet that needs no bank. The purse belongs to whoever knows the words, so it works with no shop, no account and no Hollowbook, also in thirty years. No stranger can look up how much is inside, or who gave it."))),
      h("div", {}, h("h3", {}, "And if the book gets lost?"), h("p", {}, h("small", {}, "You keep a copy of the key here, and can take the coins back for as long as nobody has opened the book. A finder of the book, though, can read it too. Treat it like an envelope with a banknote in it."))),
      shop.practice && h("div", {}, h("h3", {}, "Practice coins"), h("p", {}, h("small", {}, "Right now everything here runs on a private practice network. The coins are real in every way except that they are worth nothing. Try whatever you like.")))));
}

function stories() {
  const files = h("input", { type: "file", id: "own", accept: ".txt,.epub,text/plain,application/epub+zip" });
  const title = h("input", { id: "own-title", placeholder: "Leave empty to use the one in the file" });
  const paste = h("textarea", { id: "own-text", rows: 5 });
  return h("section", { id: "stories" },
    h(".head", {}, h("h2", {}, "Choose a story"), h("small", {}, "The key words are in the language of the book. A nice trap for somebody who is learning it.")),
    h(".shelf", {}, shop.library.map((b) => h("a", { href: `#/make/${b.slug}` },
      cover(`/cover/book/${b.slug}.jpg`, ""), h("b", {}, b.title),
      h("small", {}, `${b.language}, about ${time(b)}`), h("div", {}, h("small", {}, b.blurb))))),
    h("details", { style: "margin-top:2.4rem" }, h("summary", {}, "Or bring your own: a story you wrote, the family recipes, any book without a lock"),
      h("form", { onsubmit: doing(async () => {
        if (!files.files.length && !paste.value.trim()) throw new Error("Choose a file, or paste a text.");
        const data = files.files[0] ?? new Blob([paste.value]);
        const book = await ask(`/api/bring?title=${encodeURIComponent(title.value)}`, new Blob([data]));
        shop.library.push(book);
        location.hash = `#/make/${book.slug}`;
      }) },
        h(".pair", {},
          h(".field", {}, h("label", { htmlFor: "own" }, "A text file or an EPUB"), files),
          h(".field", {}, h("label", { htmlFor: "own-title" }, "Title"), title)),
        h(".field", {}, h("label", { htmlFor: "own-text" }, "or paste a text here ", h("small", {}, "(a few thousand words; you are told if it is too short)")), paste),
        h("button.main", {}, "Use this text"))));
}

async function make(slug) {
  const book = shop.library.find((b) => b.slug === slug);
  if (!book) throw new Error("That story is not here. Choose another one.");
  const words = await ask(`/api/words/${slug}`);
  const wishes = [];
  const field = (id, label, input, hint) => h(".field", {}, h("label", { htmlFor: id }, label, hint && h("small", {}, " " + hint)), Object.assign(input, { id }));
  const to = h("input", { maxLength: 60, required: true, autocomplete: "off" });
  const from = h("input", { maxLength: 60, autocomplete: "off" });
  const dedication = h("textarea", { rows: 3, maxLength: 600 });
  const question = h("input", { maxLength: 160, placeholder: "What did we call the old car?" });
  const answer = h("input", { maxLength: 80, autocomplete: "off" });
  const wish = h("input", { list: "carriers", autocomplete: "off", placeholder: `for example: ${words[Math.floor(words.length / 3)]}, ${words[Math.floor(words.length / 2)]}` });
  const chips = h(".chips");
  const drawChips = () => chips.replaceChildren(...wishes.map((w) => h("button", { type: "button", title: "Take it out", onclick: () => { wishes.splice(wishes.indexOf(w), 1); drawChips(); } }, `${w} ×`)));
  const add = doing(() => {
    const w = wish.value.trim().toLowerCase();
    if (!w) return;
    if (!words.includes(w)) throw new Error(`“${w}” cannot carry a part of the key in this book. Start typing and pick one of the suggestions.`);
    if (wishes.length >= 6 && !wishes.includes(w)) throw new Error("Six is the most. The rest must be left to chance, or the key could be guessed.");
    if (!wishes.includes(w)) wishes.push(w);
    wish.value = "";
    drawChips();
  });
  const way = (value, title, text) => h("label", {}, h("b", {}, h("input", { type: "radio", name: "style", value, checked: value === "both" }), title), text);
  const form = h("form", { onsubmit: doing(async () => {
    const gift = await ask("/api/draft", { slug, to: to.value, from: from.value, dedication: dedication.value, wishes,
      style: form.elements.style.value, question: question.value, answer: answer.value });
    shop.gifts.unshift(gift);
    location.hash = `#/gift/${gift.id}`;
  }) },
    h(".pair", {}, field("to", "Who is it for?", to), field("from", "Who is it from?", from)),
    field("dedication", "A few words for the first page", dedication),
    h("fieldset.ways", {}, h("legend", {}, "How are the words hidden?"),
      way("dots", "Tiny dots", h("span", {}, "A dot under a letter, as secret letters once did it: “a ", h("i.dot", {}, "v"), "elvet jacket”. You have to look.")),
      way("gaps", "Lost words", h("span", {}, "Chapters end with a sentence from them that lost a word. You have to remember.")),
      way("both", "Both", "Dots and lost words take turns.")),
    h(".field", {}, h("label", { htmlFor: "wish" }, "Words you would like to use ", h("small", {}, "(up to six, if you want)")),
      h(".row", { style: "flex-wrap:nowrap" }, Object.assign(wish, { id: "wish", onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); addButton.click(); } } }),
        Object.assign(h("button", { type: "button", onclick: add }, "Add"), { id: "add" })), chips,
      h("datalist", { id: "carriers" }, words.map((w) => h("option", { value: w })))),
    h("details", {}, h("summary", {}, "Ask something that only this person knows"),
      h("p", {}, h("small", {}, "Then the words alone are not enough, and a stranger who finds the book cannot open it at once.")),
      h(".pair", {}, field("question", "Question", question), field("answer", "Answer", answer, "(small and capital letters are the same)"))),
    h("button.main", {}, "Hide the words"));
  const addButton = form.querySelector("#add");
  show(h(".make", {}, side(book, `/cover/book/${slug}.jpg`), h("div", {}, h("h1", {}, "A book for somebody"), form)));
}

const side = (book, src, more) => h("aside", {}, cover(src, ""), h("div", {}, h("b", {}, book.title), h("div", {}, h("small", {}, [book.author, book.language, `about ${time(book)}`].filter(Boolean).join(", "))), more));

function draft(g) {
  const redraw = (fresh) => { const y = scrollY; put(fresh); draft(fresh); scrollTo(0, y); };
  const deed = (name, body = {}) => ask(`/api/gift/${g.id}/${name}`, body);
  const list = h(".finds");
  let chapter;
  g.finds.forEach((f, n) => {
    if (f.chapter !== chapter) list.append(h(".chap", {}, (chapter = f.chapter) || "The text"));
    const own = h("input", { value: f.riddle, maxLength: 240, "aria-label": `Your riddle for ${f.word}`, placeholder: "Your own riddle. Enter keeps it, empty removes it." });
    const form = h("form", { hidden: true, onsubmit: doing(async () => redraw(await deed("riddle", { n, text: own.value }))) }, own, h("button", {}, "Keep"));
    list.append(h(".one", {}, h("span.num", {}, String(n + 1)), h("div", {},
      f.riddle ? h("div", {}, `“${f.riddle}” `, h("mark", {}, f.word)) : h("div", {}, f.before, h("mark", {}, f.word), f.after),
      h(".row", {}, h("small", {}, f.riddle ? "your riddle, at the end of the chapter" : f.kind === "dot" ? "a dot under it" : "missing at the end of the chapter"),
        h("button.plain", { onclick: doing(async () => redraw(await deed("swap", { n }))), "aria-label": `Another word instead of ${f.word}` }, "Another word"),
        h("button.plain", { onclick: () => { form.hidden = !form.hidden; own.focus(); } }, "Write a riddle")), form)));
  });
  const amount = h("input", { id: "amount", inputMode: "decimal", value: "0.25", required: true });
  show(h(".make", {}, side(g.book, `/cover/gift/${g.id}.jpg`),
    h("div", {}, h("h1", {}, `24 words${g.to ? ` for ${g.to}` : ""}`),
      h("p", {}, `Chance picked these from the story. Look them over: change one that is too hard, or write a riddle about something you two remember. The 25th word is always one of them again; here it is number ${g.repeat + 1}, and the book says so.`),
      h(".row", {}, h("button", { onclick: doing(async () => redraw(await deed("shuffle"))) }, "Shuffle all"), g.finds.some((f) => f.riddle) && h("small", {}, "This also removes your riddles.")),
      list,
      h(".bind", {}, h("h2", {}, "Close the book"), h("p", {}, "Now the words become a key. After this they cannot be changed. You can put in more coins at any time."),
        h("form", { onsubmit: doing(async () => {
          put(await deed("bind"));
          try { put(await deed("fill", { amount: amount.value })); }
          catch (error) { await gift(g.id, `The book is bound, but the coins did not go in. ${error.message}`); return; }
          await gift(g.id);
        }) },
          h("label", { htmlFor: "amount" }, "How much goes in?"),
          h(".row", {}, amount, h("span", {}, shop.practice ? "XMR, practice coins" : "XMR"), h("button.main", {}, "Bind and fill"))),
        h("p", { style: "margin:1em 0 0" }, h("small", {}, shop.practice ? "A practice coin is worth nothing. With real ones, look up the price first: a whole Monero is a very generous present." : "This spends real coins from your purse."))))));
}

const put = (fresh) => { shop.gifts = shop.gifts.map((g) => (g.id === fresh.id ? fresh : g)); return fresh; };

async function gift(id, trouble) {
  let g = await ask(`/api/gift/${id}`);
  if (g.state === "draft") return draft(g);
  drawGift(g, trouble);
  // Asking the chain takes seconds, so the page first shows what was known last time.
  const now = await ask(`/api/gift/${id}/look`, {});
  put(now);
  if (location.hash === `#/gift/${id}` && (now.state !== g.state || now.coins !== g.coins)) drawGift(now, trouble);
}

function drawGift(g, trouble) {
  const id = g.id;
  const deed = (name, body = {}) => ask(`/api/gift/${id}/${name}`, body);
  const who = g.to || "The reader";
  const verdict = {
    empty: "The book is bound, but nothing is inside yet.",
    settling: `${g.coins} XMR are on their way in. That takes about 20 minutes.`,
    full: `Still closed. ${g.coins} XMR are inside.`,
    opened: `${who} opened it on ${g.opened_at ? day(g.opened_at) : "an unknown day"}. There were ${g.coins} XMR inside.`,
    back: "You took the coins back. The book is still a book.",
  }[g.state];
  const amount = h("input", { id: "more", inputMode: "decimal", value: "0.1", style: "width:8em" });
  const purse = h("small", {}, "Counting your purse …");
  ask("/api/purse").then((p) => {
    purse.replaceChildren(`Your ${shop.practice ? "practice " : ""}purse holds ${p.coins} XMR.`);
    if (!shop.practice) purse.append(" Fill it at this address: ", h("span.long", {}, p.address));
  }).catch((error) => purse.replaceChildren(error.message));
  const copy = h("button", { onclick: async () => { await navigator.clipboard.writeText(reading(g)); copy.textContent = "Copied"; } }, "Copy link");
  show(h(".make", { style: "grid-template-columns:" }, side(g.book, `/cover/gift/${id}.jpg`),
    h("div", {}, h("h1", { style: "margin-bottom:.4rem" }, g.to ? `For ${g.to}` : g.book.title),
      h("p.verdict", {}, verdict), trouble && h("p.problem", { role: "alert" }, trouble),
      h("h2", {}, "Give it"),
      h(".give", {},
        h("div", {}, h("h3", {}, "To read here"), h("p", {}, "A private page that turns like a book and helps when somebody is stuck."),
          h(".row", {}, h("a.button.main", { href: reading(g), target: "_blank" }, "Open"), copy)),
        h("div", {}, h("h3", {}, "For an e-reader"), h("p", {}, "An EPUB file for Kobo, Kindle, Tolino or a phone. It works without internet."),
          h("a.button", { href: `/gift/${id}/book.epub` }, "Get the EPUB")),
        h("div", {}, h("h3", {}, "On paper"), h("p", {}, "An A5 book for your printer, with a leaf at the end to write the words on."),
          h("a.button", { href: `/gift/${id}/print`, target: "_blank" }, "Print view"))),
      h("h2", {}, "Put something in"),
      h("p", { style: "margin-top:.6rem" }, "A treasure can grow while the book stands on the shelf: a little on every birthday."),
      h(".add", {}, h("div", {},
        h("form", { onsubmit: doing(async () => { await deed("fill", { amount: amount.value }); await gift(id); }) },
          h("label", { htmlFor: "more" }, "Amount in XMR"), h(".row", {}, amount, h("button.main", {}, "Put it in"))),
        h("p", { style: "margin-top:.5rem" }, purse),
        h("p", {}, h("small", {}, "Others can add to it, too. Give them this address. It only lets coins in, and it tells nobody what is inside or who else gave.")),
        h(".long", {}, g.address)),
        h("img", { src: `/code.svg?text=${encodeURIComponent("monero:" + g.address)}`, alt: "The address as a square code for a phone" })),
      h("details", { style: "margin-top:2.4rem" }, h("summary", {}, "The key, for your eyes only"),
        h("ol.key", {}, g.finds.map((f) => h("li", {}, f.word)), h("li", {}, g.finds[g.repeat].word)),
        g.question && h("p", {}, `${g.question} `, h("b", {}, g.answer)),
        h("p", {}, h("small", {}, `These words open the purse in any Monero wallet. If it asks for a block height, say ${g.height}.`))),
      h("details", {}, h("summary", {}, "Take it back"),
        ["full", "settling"].includes(g.state)
          ? h("div", {}, h("p", {}, "If the book is lost, or was a trial, all coins go back to your purse. The words will then open an empty book."),
            h(".row", {}, h("button", { onclick: doing(async () => { await deed("back"); await gift(id); }) }, "Take the coins back")))
          : h("div", {}, h("p", {}, "There are no coins in this book. You can take it off your shelf; copies that you gave away stay readable, but the reading link stops working."),
            h(".row", {}, h("button", { onclick: doing(async () => { await deed("remove"); shop.gifts = shop.gifts.filter((x) => x.id !== id); location.hash = "#/"; }) }, "Remove from my shelf")))))));
}

async function go() {
  const [, page, id] = location.hash.split("/");
  try {
    shop = await ask("/api/start").then((fresh) => ({ ...fresh, library: [...fresh.library, ...(shop?.library ?? []).filter((b) => !fresh.library.some((f) => f.slug === b.slug))] }));
    if (page === "make") await make(id);
    else if (page === "gift") await gift(id);
    else {
      home();
      if (page === "choose") document.getElementById("stories").scrollIntoView();
    }
  } catch (error) {
    show(h("h1", {}, "That did not work"), h("p.problem", {}, error.message), h("a.button", { href: "#/" }, "Back to the shelf"));
  }
}
addEventListener("hashchange", go);
go();
