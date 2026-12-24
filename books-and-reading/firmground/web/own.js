// A book the reader brings: measured in this browser and never sent. A quarter is free, the rest is
// opened with a map case.
import { ask, h, mapBox, save, store } from "./app.js";
import { PAGE, pages, plural } from "./signs.js";
import { layOut, passage, words } from "./text.js";
import { measure, measuredSoft } from "./measure.js";
import { readEpub, signEpub } from "./epub.js";

const FREE = 0.25;
const NAME = { speech: "Nobody speaks", people: "Nobody on the page", explains: "More explaining than telling", sentence: "Long sentences", strange: "Unusual words", names: "Many new names" };
const WHY = {
  speech: (r) => `Only ${Math.round(100 * r.here)}% is said aloud; in the whole book it is ${Math.round(100 * r.all)}%.`,
  people: (r) => `He, she, I and you are rarer: ${r.here.toFixed(1)} in a hundred words instead of ${r.all.toFixed(1)}.`,
  explains: (r) => `More is explained than told: “is” and “must” instead of “was” and “went”.`,
  sentence: (r) => `A sentence has ${Math.round(r.here)} words here, ${Math.round(r.all)} on average.`,
  strange: () => "Many words the book has not used before.",
  names: () => "Many names you have not met before.",
};

/** The map of a brought book, made from measuring alone. */
export function ownMap(own) {
  const laid = layOut(own.book), m = measure(own.book), total = laid.row.length;
  const stretches = measuredSoft(m).map((s, i) => {
    // A signpost stands at the beginning of a paragraph.
    const at = (place) => laid.paras.findLast((para) => para.at <= place).at;
    const from = at(s.from), to = s.to >= total ? total : at(s.to), pick = (place) => laid.row.slice(place, place + 9);
    return { id: `m${i + 1}`, ground: "measured", name: s.why[0] ? NAME[s.why[0].key] : "Slower than the rest", advice: "measured", from, to,
      find: pick(from), back: to < total ? pick(to) : null, text: s.why.map((r) => WHY[r.key](r)).join(" ") || "Several small things come together." };
  }).filter((s) => s.to - s.from >= 1000);
  return { map: { title: own.title, author: own.author, total, height: m.height, lines: {}, whole: m.whole, stretches, hills: [],
    chapters: own.book.chapters.map((c, i) => ({ label: c.label, at: laid.chapters[i] })) }, laid };
}

export async function markOf(code, own) {
  const text = own.book.chapters.map((c) => c.paras.join("\n")).join("\n");
  const digest = async (value) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value)))].map((b) => b.toString(16).padStart(2, "0")).join("");
  return digest(code.toUpperCase().replace(/[^0-9A-Z]/g, "") + "|" + await digest(text));
}

export async function ownView(main) {
  document.title = "A book of your own: Firm Ground";
  const { price } = await ask("api/desk");
  let own = null, made = null, open = false, timer = 0;
  const status = h("p.said", { role: "status" }), result = h("div"), desk = h("div");
  const input = h("input", { type: "file", id: "file", accept: ".epub,application/epub+zip", onchange: () => input.files[0] && take(input.files[0]) });

  async function take(file) {
    status.className = "said"; status.textContent = "Walking through your book ...";
    result.replaceChildren(); open = false;
    await new Promise((done) => setTimeout(done, 30));
    try {
      own = await readEpub(await file.arrayBuffer());
      const size = own.book.chapters.reduce((n, c) => n + c.paras.reduce((k, p) => k + words(p).length, 0), 0);
      if (size < 20000) throw new Error(`This book has only ${size.toLocaleString("en")} words. A map needs at least 20,000; a short book you can simply read.`);
      made = ownMap(own);
      own.name = file.name;
      status.textContent = "";
      const code = store.get("case", "");
      // Was it opened with this case before? Asking again costs nothing.
      if (code && store.get("opened", []).includes(await markOf(code, own))) open = true;
      show();
    } catch (error) { status.className = "err"; status.textContent = error.message; }
  }

  function show() {
    const { map, laid } = made, until = open ? 1 : FREE, edge = map.total * until;
    const sign = h("div.sign"), slider = h("input", { type: "range", id: "ownplace", min: 0, max: 1000, step: 1, value: 0 }), shown = h("span");
    const count = pages(map.total), { box, set } = mapBox(map, { at: 0, until, onmove: (at) => go(Math.min(at, edge - 1)) });
    slider.addEventListener("input", () => go(Math.min((slider.value / 1000) * (map.total - 1), edge - 1)));
    function go(at) {
      const page = pages(at) , s = map.stretches.find((x) => at >= x.from && at < x.to), next = map.stretches.find((x) => x.from > at);
      slider.value = Math.round((1000 * at) / map.total); shown.textContent = `about page ${page} of ${count}, ${Math.round((100 * at) / map.total)}%`;
      set({ at });
      const seen = (x) => x && x.from < edge;
      const left = h("div", { "aria-live": "polite" });
      if (s) {
        const end = s.to <= edge ? `about ${plural(pages(s.to - at), "more page")}, then it changes.` : open ? "until the end." : "and it goes on beyond the free part.";
        const back = s.to < map.total && s.to <= edge ? passage(own.book, laid, s.to, 20)[0].text.split(" ").slice(0, 14).join(" ") : "";
        left.append(h("h2", `Slower ground: ${end}`), h("p", s.text), back && h("p", "It changes at the words: “", back, " ...”"));
      } else left.append(h("h2", "Firm ground here."), h("p", seen(next) ? `In about ${plural(pages(next.from - at), "page")} it gets slower, for about ${plural(pages(next.to - next.from), "page")}.` : open ? "Nothing slower is measured from here to the end." : "Nothing slower is measured in the rest of the free part."));
      left.append(h("p.small", "This is measured only. Nobody has read the book for you: a slow page can be the best one."));
      const right = h("div", map.stretches.filter((x) => x.from > at && seen(x)).slice(0, 4).map((x) => h("button.arrow.soft", { onclick: () => go(x.from) }, h("span", x.name), h("span", `${pages(x.from - at)} p.`))));
      sign.replaceChildren(left, right);
    }
    result.replaceChildren(h("h2", { style: "margin-top:1.4rem" }, map.title), h("p", map.author && map.author + ". ", `${Math.round(map.total / 1000)},000 words, ${Math.round(100 * map.whole.speech)}% said aloud, ${Math.round(map.whole.sentence)} words in a sentence.`),
      box, h("div.under", { style: "border:2px solid;border-top:0" }, h("p.rests", open ? "Measured from the text in your browser. Nobody has read it by hand." : "Measured from the text in your browser. The first quarter, free."), h("label", { for: "ownplace", style: "display:flex;justify-content:space-between;font-weight:700" }, h("span", "Where are you?"), shown), slider), sign,
      open ? takeAway() : h("div.give", h("p", h("b", `Unfold the other three quarters: ${price} XMR, once.`)), h("p", "You get the whole map, your own file with signposts in it, and the map for the KOReader add-on. This book stays open for you for good."), h("button.b", { onclick: unfold }, "Unfold it with a map case")));
    go(0);
  }

  async function unfold() {
    const code = store.get("case", "");
    if (!code) { status.className = "said"; desk.scrollIntoView(); return showDesk("Get a map case first, or type the code of the one you have. Your book waits here."); }
    try {
      const mark = await markOf(code, own);
      await ask("api/case/open", { mark }, { "X-Case": code });
      store.set("opened", [...new Set([...store.get("opened", []), mark])]);
      open = true; show(); showDesk();
      result.scrollIntoView();
    } catch (error) { showDesk(error.message); desk.scrollIntoView(); }
  }

  function takeAway() {
    const { map, laid } = made, said = h("p.said", { role: "status" });
    const spot = (at) => own.spots[laid.paras.findLastIndex((para) => para.at <= at)];
    const signed = async () => {
      const signs = map.stretches.map((s) => ({ spot: spot(s.from), title: `Slower ground: ${s.name}`, lines: [s.text, `About ${plural(pages(s.to - s.from), "page")}. Measured from the text by Firm Ground.`], toSpot: s.to < map.total ? spot(s.to) : null, toText: "Jump to where it changes" }));
      save(await signEpub(own, signs), own.name.replace(/\.epub$/i, "") + "-firm-ground.epub");
      said.textContent = "The copy is in your downloads. Your own file is unchanged.";
    };
    const small = () => {
      save(new Blob([JSON.stringify({ books: [{ slug: null, title: map.title, author: map.author, total: map.total, hills: [], stretches: map.stretches.map((s) => ({ id: s.id, kind: "Slower ground", name: s.name, advice: "measured", from: s.from, to: s.to, find: s.find, back: s.back, text: s.text, miss: null, detour: null, rests: "Measured from the text. Nobody has read it by hand." })) }] })], { type: "application/json" }), map.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 40) + ".json");
      said.textContent = "Put this file into the folder firmground.koplugin/own on your e-reader.";
    };
    return h("div", h("button.b", { onclick: () => signed().catch((error) => { said.textContent = error.message; }) }, "Take my book with signposts"), h("button.b", { onclick: small }, "Take the map for the KOReader add-on"), said);
  }

  async function showDesk(note = "") {
    clearTimeout(timer);
    const code = store.get("case", ""), problem = note && h("p.err", { role: "alert" }, note);
    const typed = h("input", { type: "text", id: "code", autocomplete: "off", spellcheck: "false", placeholder: "XXXX-XXXX-XXXX-XXXX-XXXX" });
    if (!code) {
      return desk.replaceChildren(problem, h("p", h("button.b", { onclick: async () => {
        try { store.set("case", (await ask("api/case", {})).code); showDesk(); } catch (error) { showDesk(error.message); }
      } }, "Get a new map case")), h("form", { onsubmit: async (event) => {
        event.preventDefault();
        try { await ask("api/case", null, { "X-Case": typed.value }); store.set("case", typed.value.trim()); showDesk(); } catch (error) { showDesk(error.message); }
      } }, h("label", { for: "code" }, "I have one: "), typed, " ", h("button", "Use it")));
    }
    let now;
    try { now = await ask("api/case", null, { "X-Case": code }); } catch (error) {
      return desk.replaceChildren(problem, h("p.err", error.message), h("button.b", { onclick: () => { store.set("case", ""); showDesk(); } }, "Put this code away"));
    }
    if (!desk.isConnected && desk.childElementCount) return;
    const square = h("div"); square.innerHTML = now.square; // drawn by our own server
    const pay = (books, label) => h("button", { onclick: async (event) => { event.currentTarget.disabled = true; try { await ask("api/practice-pay", { books }, { "X-Case": code }); showDesk(); } catch (error) { showDesk(error.message); } } }, label);
    desk.replaceChildren(problem, h("div.case", h("div.two", h("div", h("p.s", "Your map case. Write the code down: it is the only key, and nobody can send it to you again."), h("p.code", code),
      h("p", { role: "status" }, h("b", now.left ? `${plural(now.left, "map")} left in it.` : "No map left in it."), ` ${plural(now.opened, "book")} opened.`, now.over !== "0" && ` ${now.over} XMR over; they count towards the next one.`, now.arriving !== "0" && ` ${now.arriving} XMR are on their way: they count after the next block.`, now.held !== "0" && ` ${now.held} XMR were locked by the sender and count when they open.`),
      own && !open && now.left > 0 && h("p", h("button.b", { onclick: unfold }, `Unfold “${own.title.slice(0, 40)}”`)),
      h("button", { onclick: () => { store.set("case", ""); showDesk(); } }, "Put the code away on this device")),
      h("div", h("p", `Send ${price} XMR for each book to this address. More or less is fine: everything counts, whenever it comes.`), square, h("p.addr", now.address),
        h("p.played", "Practice coins, worth nothing:"), h("p", { style: "margin-top:.6rem;display:flex;gap:.5rem;flex-wrap:wrap" }, pay(1, "Pay for one book"), pay(3, "for three"), pay(0.5, "half a book"))))));
    if (now.arriving !== "0") timer = setTimeout(() => desk.isConnected && showDesk(), 2500);
  }

  main.replaceChildren(h("div.w", h("h1", "A book of your own"), h("p", "The maps here are of old books. For a new one, or any other, bring your file: it is measured on this device and never sent. You see where sentences get longer, where nobody speaks and somebody explains, and, above all, where that stops."),
    h("p", h("label", { for: "file" }, h("b", "Your book as EPUB, without a lock: ")), h("br"), input), status, result,
    h("section", { style: "margin-top:2rem" }, h("h2", "Map case"), h("p", `The first quarter of every book is free. The whole map costs ${price} XMR per book, once. No account, no name: a code holds your maps, and Monero does not tell anybody what you read.`), desk)));
  await showDesk();
}
