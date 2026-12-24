// The pages. Where the reader is, and what they type, stays in this browser; see "Where it comes from".
import { drawMap, signPath } from "./draw.js";
import { GROUND, PAGE, advice, fromReaders, pages, plural, posts, rests } from "./signs.js";
import { findTyped, layOut, passage } from "./text.js";
import { markup, writeEpub } from "./epub.js";
import { ownView } from "./own.js";

const main = document.querySelector("#main");
const TABS = ["moby-dick", "war-and-peace", "don-quixote", "ulysses", "middlemarch"];

/** An element: h("p.small", {title: "x"}, "text", node, ...). */
export function h(what, ...rest) {
  const [tag, ...classes] = what.split("."), node = document.createElement(tag);
  if (classes.length) node.className = classes.join(" ");
  for (const part of rest.flat()) {
    if (part == null || part === false) continue;
    if (typeof part === "object" && !(part instanceof Node)) {
      for (const [key, value] of Object.entries(part)) {
        if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
        else if (value === true) node.setAttribute(key, "");
        else if (value !== false && value != null) node.setAttribute(key, value);
      }
    } else node.append(part);
  }
  return node;
}
export const svg = () => document.createElementNS("http://www.w3.org/2000/svg", "svg");

export async function ask(path, body, headers = {}) {
  let answer;
  try {
    answer = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body) } : { headers });
  } catch { throw new Error("The map server does not answer. Is it still running?"); }
  const content = await answer.json().catch(() => ({ error: "The answer cannot be read. Try again." }));
  if (!answer.ok) throw Object.assign(new Error(content.error || "Something went wrong. Try again."), { status: answer.status });
  return content;
}
const shelf = new Map();
/** Fetched once: maps and texts do not change while a page is open. */
function once(path) {
  if (!shelf.has(path)) shelf.set(path, ask(path).catch((error) => { shelf.delete(path); throw error; }));
  return shelf.get(path);
}
const wall = () => once("library/wall.json"), mapOf = (slug) => once(`library/maps/${slug}.json`);
const textOf = async (slug) => { const book = await once(`library/text/${slug}.json`); return { book, laid: (book.laid ??= layOut(book)) }; };

export const store = {
  get(key, otherwise) { try { return JSON.parse(localStorage.getItem("firmground." + key)) ?? otherwise; } catch { return otherwise; } },
  set(key, value) { try { localStorage.setItem("firmground." + key, JSON.stringify(value)); return true; } catch { return false; } },
};

export function save(blob, name) {
  const link = h("a", { href: URL.createObjectURL(blob), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}

const chapterAt = (map, at) => map.chapters.findLastIndex((chapter) => chapter.at <= at);
export function chapterName(map, c, long = true) {
  const { part, label, title } = map.chapters[c];
  return [part && part.replace(/: .{40,}$/, ""), label].filter(Boolean).join(", ") + (long && title ? `, “${title}”` : "");
}

/** The mockup's map with its slider; onmove(at) is called when the reader goes somewhere. */
export function mapBox(map, options) {
  const picture = svg(), box = h("div.mapbox", picture);
  let tool, state = { ...options };
  const draw = () => { if (picture.isConnected) tool = drawMap(picture, map, state); };
  if (options.onmove) picture.addEventListener("click", (event) => options.onmove(tool.place(event.clientX - picture.getBoundingClientRect().left)));
  else picture.style.cursor = "default";
  new ResizeObserver(draw).observe(picture);
  return { box, set(change) { Object.assign(state, change); draw(); } };
}

const KEY = { height: "The line is measured: high where people act and talk, low where sentences grow long and somebody explains. Blue: soft ground, drawn by hand. Flag: a place worth the walk.",
  speech: "High: much is said aloud. Low: nobody speaks.", sentence: "High: long sentences.", people: "High: he, she, I and you on every line. Low: nobody is on the page.",
  explains: "High: the author explains how things are. Low: the author tells what happened.", names: "High: many names you have not met before.", strange: "High: many words this book has not used before." };
const LAYERS = { height: "How it carries", speech: "Speech", sentence: "Long sentences", people: "People on the page", explains: "Explaining", names: "New names", strange: "Unusual words" };

async function bookView(slug) {
  const [map, all] = await Promise.all([mapOf(slug), wall()]);
  let readers = await ask(`api/readers/${slug}`);
  const kept = store.get("place." + slug, null), usual = Math.round(map.total / PAGE);
  const here = { pages: kept?.pages || (slug === "moby-dick" ? 620 : usual), at: kept?.at ?? (slug === "moby-dick" ? Math.round(map.total * 0.2442) : 0) };
  const perPage = () => map.total / here.pages;
  const pageOf = (at) => Math.max(1, Math.min(here.pages, Math.floor(at / perPage()) + 1));
  document.title = `${map.title}: Firm Ground`;

  // Choosing a book
  const choose = h("select", { "aria-label": "Another book", onchange: (event) => { if (event.target.value) location.hash = "#/" + event.target.value; } },
    h("option", { value: "" }, `All ${all.length} books`), [...all].sort((a, b) => a.title.localeCompare(b.title)).map((book) => h("option", { value: book.slug, selected: book.slug === slug && !TABS.includes(slug) }, book.title)));
  const tabs = h("div.books", { role: "group", "aria-label": "Choose a book" }, TABS.filter((t) => all.some((book) => book.slug === t)).map((t) =>
    h("button", { "aria-pressed": String(t === slug), onclick: () => { location.hash = "#/" + t; } }, all.find((book) => book.slug === t).title)), choose);

  // The map and the three ways to say where one is
  const slider = h("input", { type: "range", id: "place", min: 0, max: 1000, step: 1 }), shown = h("span");
  const said = h("p.said", { role: "status" });
  const pageBox = h("input", { type: "number", id: "page", min: 1, inputmode: "numeric" }), pagesBox = h("input", { type: "number", id: "pages", min: 20, max: 9000, inputmode: "numeric" });
  const chapterBox = h("select", { id: "chapter" }, map.chapters.map((_, c) => h("option", { value: c }, chapterName(map, c).slice(0, 90))));
  const wordsBox = h("input", { type: "text", id: "words", autocomplete: "off", placeholder: "five or more words from your page" }), hits = h("div.hits");
  const { box, set } = mapBox(map, { at: here.at, state: readers, onmove: (at) => go(at) });
  const resting = h("p.rests"), key = h("p.key", KEY.height);
  box.append(h("div.under", key, resting, h("div.where", h("label.big", { for: "place" }, h("span", "Where are you?"), shown), slider,
    h("div.pick",
      h("div", h("label", { for: "page" }, "Page"), pageBox, h("label", { for: "pages" }, "of"), pagesBox),
      h("div", h("label", { for: "chapter" }, "or begin of"), chapterBox),
      h("form", { onsubmit: search }, h("div", h("label", { for: "words" }, "or words on it"), wordsBox, h("button", "Find")))),
    said, hits)));
  const sign = h("div.sign"), give = h("div");

  slider.addEventListener("input", () => go((slider.value / 1000) * (map.total - 1), "slider"));
  pageBox.addEventListener("input", () => { const page = Number(pageBox.value); if (page >= 1 && page <= here.pages) go((page - 0.5) * perPage(), "page"); });
  pagesBox.addEventListener("change", () => {
    const n = Math.round(Number(pagesBox.value));
    if (!(n >= 20 && n <= 9000)) { pagesBox.value = here.pages; return tell("An edition of this book has between 20 and 9,000 pages."); }
    const page = Number(pageBox.value);
    here.pages = n;
    go((Math.min(page || 1, n) - 0.5) * perPage());
  });
  chapterBox.addEventListener("change", () => go(map.chapters[chapterBox.value].at, "chapter"));
  const tell = (text) => { said.textContent = text; };

  async function search(event) {
    event.preventDefault();
    hits.replaceChildren();
    if (wordsBox.value.trim().split(/\s+/).length < 3) return tell("Type at least three words, better five or six, as they stand on your page.");
    tell("Looking through the book ...");
    try {
      const { laid } = await textOf(slug), found = findTyped(laid.row, wordsBox.value);
      if (!found.length) return tell("These words are not in the text we have" + (map.translator ? `, the translation by ${map.translator}. In another translation, say the chapter instead.` : ". Try another line of the page, or say the chapter."));
      go(found[0].at);
      tell(found.length === 1 ? `Found${found[0].share < 1 ? ", with a word or two different" : ""}: ${chapterName(map, chapterAt(map, found[0].at))}.` : `These words stand in ${found[0].many > 5 ? "many" : found.length} places. Which one is yours?`);
      if (found.length > 1) hits.append(...found.map((hit) => h("button", { onclick: () => go(hit.at) }, `${chapterName(map, chapterAt(map, hit.at), false)}, page ${pageOf(hit.at)}`)));
    } catch (error) { tell(error.message); }
  }

  function go(at, from) {
    here.at = Math.max(0, Math.min(map.total - 1, Math.round(at)));
    store.set("place." + slug, here);
    if (from !== "slider") slider.value = Math.round((1000 * here.at) / (map.total - 1));
    if (from !== "page") pageBox.value = pageOf(here.at);
    pageBox.max = pagesBox.value = here.pages;
    if (from !== "chapter") chapterBox.value = chapterAt(map, here.at);
    if (from) { tell(""); hits.replaceChildren(); }
    shown.textContent = `page ${pageOf(here.at)} of ${here.pages}`;
    slider.setAttribute("aria-valuetext", `page ${pageOf(here.at)} of ${here.pages}, ${chapterName(map, chapterAt(map, here.at), false)}`);
    set({ at: here.at });
    showSign();
  }

  function showSign() {
    const now = advice(map, here.at, perPage()), s = now.stretch;
    const left = h("div", { "aria-live": "polite" }, h("h2", now.head), h("p.lead", now.lead),
      s && [h("p", s.text), h("p.small", `${GROUND[s.ground].name}: ${GROUND[s.ground].what}. ${chapterName(map, chapterAt(map, here.at))}.`),
        ...(fromReaders(readers, s.id).length ? fromReaders(readers, s.id).map((line) => h("p", line)) : [h("p.small", "This is a reading of the text by hand. How many readers turned back here, nobody has told us yet.")])],
      !s && h("p.small", `You are in ${chapterName(map, chapterAt(map, here.at))}.`));
    const marks = [...(s && s.to < map.total ? [{ at: s.to, name: "Firm ground", soft: true }] : []),
      ...map.stretches.filter((x) => x.from > here.at).map((x) => ({ at: x.from, name: x.name, soft: true })),
      ...map.hills.filter((x) => x.at > here.at).map((x) => ({ at: x.at, name: x.name })) ].sort((a, b) => a.at - b.at).slice(0, 4);
    const right = h("div", marks.map((m) => h("button." + (m.soft ? "arrow.soft" : "arrow"), { onclick: () => go(m.at), "aria-label": `${m.name}, in ${plural(pages(m.at - here.at, perPage()), "page")}. Go there on the map.` }, h("span", m.name), h("span", `${pages(m.at - here.at, perPage())} p.`))));
    if (s) right.append(opener(s.advice === "stop" ? "May I stop here?" : "Is there a way around?", () => around(s)));
    right.append(opener("Show me this page", () => pageHere()));
    right.append(h("button.b", { onclick: () => { give.replaceChildren(giving(s)); give.querySelector("button")?.focus(); } }, "Give a step to the map"));
    sign.replaceChildren(left, right);
    give.replaceChildren();
  }

  /** A button that turns into what it promises. */
  function opener(label, make) {
    const button = h("button.b", { "aria-expanded": "false", onclick: async () => {
      button.disabled = true;
      let content;
      try { content = await make(); } catch (error) { content = h("p.err", error.message); }
      content.tabIndex = -1;
      button.replaceWith(content);
      content.focus({ preventScroll: true });
    } }, label);
    return button;
  }
  function around(s) {
    return h("div.det", h("h3", s.detour.title), h("p", s.detour.text), h("p", h("b", "What you miss: "), s.miss),
      s.stones.length > 0 && [h("p", h("b", "Stones to step on:")), h("ul", s.stones.map((stone) => h("li", chapterName(map, stone.chapter, false) + ": " + stone.note)))],
      s.to < map.total && h("p", h("b", "Step back on at: "), `${chapterName(map, chapterAt(map, s.to))}, about page ${pageOf(s.to)} of yours.`));
  }
  async function pageHere() {
    const { book, laid } = await textOf(slug), found = passage(book, laid, here.at);
    const paper = h("div.page", { tabindex: 0 }, h("p.c", chapterName(map, found[0].c)));
    for (const { text } of found) { const p = h("p"); p.innerHTML = markup(text); paper.append(p); }
    return paper;
  }

  /** A step: first the word, then what exactly is sent, then a yes. */
  function giving(s) {
    const place = Math.round((1000 * here.at) / (map.total - 1));
    const crossed = s || map.stretches.findLast((x) => x.to <= here.at);
    const confirm = (word, where, text) => () => {
      const status = h("p", { role: "status" });
      const yes = h("button.b", { onclick: async () => {
        yes.disabled = true;
        try {
          readers = await ask("api/step", { book: slug, place: where, word });
          set({ state: readers }); resting.textContent = rests(readers); showSign();
          give.replaceChildren(h("div.give", { role: "status" }, h("p", h("b", "Thank you. Your step is on the map.")), h("p", rests(readers))));
        } catch (error) { status.className = "err"; status.textContent = error.message; yes.disabled = false; }
      } }, "Give it");
      give.replaceChildren(h("div.give", h("p", h("b", text)), h("p", "This is all that is sent:"), h("dl", h("dt", "Book"), h("dd", map.title), h("dt", "Place"), h("dd", `${where} of 1000`), h("dt", "Word"), h("dd", word)),
        h("p.small", "The map adds one to a count for this week. It keeps no name, no time and no link to anything else you give."), yes, h("button", { onclick: () => give.replaceChildren(giving(s)) }, "Back"), status));
      yes.focus();
    };
    const middle = crossed && Math.round((1000 * (crossed.from + crossed.to)) / 2 / map.total);
    return h("div.give", h("p", h("b", "What would you like to tell the next reader?")),
      h("p", h("button.b", { onclick: confirm("stopped", place, `You stop at page ${pageOf(here.at)}.`) }, `I stop here, page ${pageOf(here.at)}`), h("button.b", { onclick: confirm("finished", 1000, "You have read it to the end.") }, "I have finished it")),
      crossed && [h("p", `Or about “${crossed.name}”, if you walked through it:`), h("p", [["glad", "glad I did"], ["so-so", "so-so"], ["sorry", "should have gone around"]].map(([word, label]) => h("button.b", { onclick: confirm(word, middle, `You went through “${crossed.name}”: ${label}.`) }, label)))]);
  }

  // Everything below the sign
  const layerButtons = h("div.layers", { role: "group", "aria-label": "What the line shows" }, Object.entries(LAYERS).map(([name, label]) => h("button", { "aria-pressed": String(name === "height"), onclick: (event) => {
    for (const button of layerButtons.children) button.setAttribute("aria-pressed", String(button === event.currentTarget));
    set({ layer: name }); key.textContent = KEY[name];
  } }, label)));
  resting.textContent = rests(readers);
  main.replaceChildren(h("div.w", tabs, h("h1", map.title), h("p.about-book", h("b", `${map.author}, ${map.year}. `), map.welcome), box, h("div", { style: "margin-top:.6rem" }, layerButtons), sign, give),
    walkSection(map, go), numbersSection(map, all), map.tracks ? tracksSection(map) : "", bookSection(map));
  go(here.at);
}

function walkSection(map, go) {
  const place = (at) => `${chapterName(map, chapterAt(map, at))}`;
  const to = (at) => () => { go(at); document.querySelector(".mapbox").scrollIntoView(); };
  return h("section.band", h("div.w", h("h2", "The whole walk"), h("p", map.carries),
    h("ol.list", [...map.stretches.map((s, i) => ({ at: s.from, node: h("li", h("h3", h("span.no", String(i + 1)), h("button", { onclick: to(s.from) }, s.name)),
      h("p.s", `${GROUND[s.ground].name}, ${plural(pages(s.to - s.from), "page")}. ${{ on: "Go on", around: "There is a way around", stop: "You may stop here" }[s.advice]}. ${place(s.from)}`), h("p", s.text)) })),
      ...map.hills.map((x) => ({ at: x.at, node: h("li", h("h3", h("span.no.h", "⚑"), h("button", { onclick: to(x.at) }, x.name)), !/^(Chapter|Book|Part|Episode|“)/.test(x.text) && h("p.s", place(x.at)), h("p", x.text)) }))].sort((a, b) => a.at - b.at).map((item) => item.node))));
}

function numbersSection(map, all) {
  const rank = (key) => { const more = all.filter((book) => book.whole[key] < map.whole[key]).length; return more ? `more than in ${more} of the ${all.length} books here` : "less than in any other book here"; };
  const soft = map.stretches.reduce((sum, s) => sum + s.to - s.from, 0) / map.total;
  return h("section.plain", h("div.w", h("h2", "Counted in the text"), h("ul.facts",
    h("li", h("b", `${Math.round(map.total / 1000)},000`), h("span", `words, about ${pages(map.total).toLocaleString("en")} ordinary pages`)),
    h("li", h("b", `${Math.round(100 * map.whole.speech)}%`), h("span", `is said aloud, ${rank("speech")}`)),
    h("li", h("b", String(Math.round(map.whole.sentence))), h("span", `words in a sentence, ${rank("sentence")}`)),
    h("li", h("b", `${Math.round(100 * soft)}%`), h("span", "of the way is soft ground, as we drew it")))));
}

function tracksSection(map) {
  const { chapters, since, until, work } = map.tracks, first = chapters[0][1], picture = svg();
  picture.setAttribute("class", "tracks");
  const month = (text) => new Date(Date.UTC(text.slice(0, 4), text.slice(4) - 1)).toLocaleString("en", { month: "long", year: "numeric", timeZone: "UTC" });
  const draw = () => {
    picture.replaceChildren();
    const W = picture.clientWidth, H = 150, most = Math.max(...chapters.map((c) => c[1]));
    picture.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const add = (tag, a) => { const n = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in a) n.setAttribute(k, a[k]); picture.append(n); return n; };
    for (const [c, n] of chapters) {
      const x = 2 + (map.chapters[c].at / map.total) * (W - 14), height = Math.max(1, (n / most) * (H - 24));
      const bar = add("rect", { x, y: H - 4 - height, width: 7, height, fill: "#17301f" });
      const tip = document.createElementNS("http://www.w3.org/2000/svg", "title"); tip.textContent = `${chapterName(map, c)}: ${n.toLocaleString("en")}`; bar.append(tip);
    }
    picture.setAttribute("role", "img");
    picture.setAttribute("aria-label", chapters.map(([c, n]) => `${chapterName(map, c, false)}: ${n}`).join("; "));
  };
  new ResizeObserver(draw).observe(picture);
  const middle = chapters[chapters.length >> 1], last = chapters.at(-1);
  return h("section.plain", h("div.w", h("h2", "Tracks somewhere else"),
    h("p", `At Wikisource, a free library, ${chapterName(map, chapters[0][0], false)} was opened ${first.toLocaleString("en")} times from ${month(since)} to ${month(until)}. About half-way, ${chapterName(map, middle[0], false)}: ${middle[1].toLocaleString("en")} times. The end, ${chapterName(map, last[0], false)}: ${last[1].toLocaleString("en")} times.`), picture,
    h("p.small", "Each bar is a chapter", chapters.length < map.chapters.length * 0.9 ? " (a sample of them)" : "", ", where it stands in the book. These are openings of a page, not readers who turned back: a class may open only one chapter, and many look up the end. It is the only open count of this kind that we know. Source: Wikimedia page views of “", work, "”, CC0.")));
}

function bookSection(map) {
  const status = h("p.said", { role: "status" });
  const make = h("button.b", { onclick: async () => {
    make.disabled = true; status.textContent = "Putting up the signposts ...";
    try {
      const { book, laid } = await textOf(map.slug);
      save(await writeEpub(map, book, laid, posts(map), ["With signposts from Firm Ground, a walking map for long books.",
        "Where the ground gets soft, a framed note says what it is like, how far it goes, and lets you jump around it. The signposts were drawn by hand from the text.",
        `The text is in the public domain${map.translator ? `, translated by ${map.translator}` : ""}. It was typed and checked by the volunteers of Project Gutenberg (no. ${map.gutenberg.join(" and ")}).`]), `${map.slug}-firm-ground.epub`);
      status.textContent = "The book is in your downloads. It opens on every e-reader that reads EPUB.";
    } catch (error) { status.textContent = error.message; }
    make.disabled = false;
  } }, "Take the book with signposts (EPUB)");
  return h("section.plain", h("div.w", h("h2", "Take it with you"), h("p", "The whole book for any e-reader, free. Where it gets soft, a small framed signpost says how far it goes, and one tap takes you around."), make, " ", h("a.b", { href: "#/reader" }, "For KOReader: the add-on"), status));
}

// All maps side by side
async function allView() {
  const all = await wall();
  document.title = "All the maps: Firm Ground";
  const soft = (b) => b.stretches.reduce((n, s) => n + s.to - s.from, 0) / b.total, longest = Math.max(...all.map((b) => b.total));
  const SORT = { long: ["Longest first", (a, b) => b.total - a.total], old: ["Oldest first", (a, b) => a.year - b.year], talk: ["Most talk first", (a, b) => b.whole.speech - a.whole.speech], sentence: ["Shortest sentences first", (a, b) => a.whole.sentence - b.whole.sentence], firm: ["Firmest first", (a, b) => soft(a) - soft(b)] };
  let order = "long", only = null;
  const list = h("ul.wall"), lines = { long: (b) => `about ${plural(pages(b.total), "page")}`, old: (b) => String(b.year), talk: (b) => `${Math.round(100 * b.whole.speech)}% said aloud`, sentence: (b) => `${Math.round(b.whole.sentence)} words a sentence`, firm: (b) => `${Math.round(100 * soft(b))}% soft` };
  function show() {
    list.replaceChildren(...[...all].sort(SORT[order][1]).filter((b) => !only || b.stretches.some((s) => s.ground === only)).map((b) => {
      const picture = svg(), item = h("li", h("div", h("a", { href: "#/" + b.slug }, b.title), h("p.s", `${b.author}, ${lines[order](b)}`)), h("a", { href: "#/" + b.slug, tabindex: -1, "aria-hidden": "true", style: `width:${Math.max(12, (100 * b.total) / longest)}%` }, picture));
      picture.style.width = "100%";
      new ResizeObserver(() => drawMap(picture, b, { small: true, only })).observe(picture);
      return item;
    }));
  }
  const sorts = h("div.layers", { role: "group", "aria-label": "Order" }, Object.entries(SORT).map(([key, [label]]) => h("button", { "aria-pressed": String(key === order), onclick: (e) => { order = key; press(sorts, e.currentTarget); show(); } }, label)));
  const kinds = h("div.layers", { role: "group", "aria-label": "Kind of ground" }, h("button", { "aria-pressed": "true", onclick: (e) => { only = null; press(kinds, e.currentTarget); show(); } }, "All ground"),
    Object.entries(GROUND).map(([key, g]) => { const picture = svg(); picture.setAttribute("viewBox", "0 0 26 20"); picture.setAttribute("style", "width:26px;height:18px;vertical-align:-3px;margin-right:4px"); const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", signPath(key)); p.setAttribute("style", "fill:none;stroke:#2c6fa8;stroke-width:2"); picture.append(p); return h("button", { title: g.what, "aria-pressed": "false", onclick: (e) => { only = key; press(kinds, e.currentTarget); show(); } }, picture, g.name); }));
  const press = (group, button) => { for (const b of group.children) b.setAttribute("aria-pressed", String(b === button)); };
  const every = all.flatMap((b) => b.stretches.map((s) => ({ b, s })));
  const line = ({ b, s }, text) => h("li", h("a", { href: `#/${b.slug}/${s.id}` }, s.name), `, ${b.title}. `, text);
  const lucky = h("div");
  const open = h("button.b", { onclick: async () => {
    open.disabled = true;
    const b = all[Math.floor(Math.random() * all.length)], hill = b.hills[Math.floor(Math.random() * b.hills.length)];
    try {
      const [{ book, laid }, map] = await Promise.all([textOf(b.slug), mapOf(b.slug)]), found = passage(book, laid, hill.at, 170);
      const paper = h("div.page", { tabindex: 0 }, h("p.c", chapterName(map, found[0].c)));
      for (const { text } of found) { const p = h("p"); p.innerHTML = markup(text); paper.append(p); }
      lucky.replaceChildren(h("h3", `${hill.name}: ${b.title}, ${b.author}`), h("p", hill.text), paper, h("a.b", { href: `#/${b.slug}/@${hill.at}` }, "Show this place on its map"));
    } catch (error) { lucky.replaceChildren(h("p.err", error.message)); }
    open.disabled = false;
  } }, "Put me on a hill somewhere");
  main.replaceChildren(h("div.w", h("h1", `${all.length} long books, side by side`), h("p", "All drawn to one scale: the longer the strip, the longer the book. High where a book carries you by itself, blue where it is soft. You need not have read any of them."),
    h("p", open), lucky, sorts, kinds, list),
    h("section.band", { style: "margin-top:2rem" }, h("div.w.cols",
      h("div", h("h2", "Where you may stop"), h("p", "Places where one can close the book and still say one has read it."), h("ul.dots", every.filter((x) => x.s.advice === "stop").map((x) => line(x, `After ${Math.round((100 * x.s.from) / x.b.total)}% of the way.`)))),
      h("div", h("h2", "Soft from the first page"), h("p", "These books begin in wet ground. Many people think it stays like that."), h("ul.dots", every.filter((x) => x.s.from < x.b.total * 0.01).sort((a, b) => a.s.to - a.s.from - b.s.to + b.s.from).map((x) => line(x, `It carries after ${plural(pages(x.s.to), "page")}.`)))),
      h("div", h("h2", "The longest wading"), h("p", "If you gave up in one of these, you were not alone in finding it long."), h("ul.dots", every.sort((a, b) => b.s.to - b.s.from - a.s.to + a.s.from).slice(0, 8).map((x) => line(x, `${plural(pages(x.s.to - x.s.from), "page")}.`)))))));
  show();
}

// Readers played by the computer
async function practiceView() {
  const all = await wall();
  document.title = "How a map grows: Firm Ground";
  let map = await mapOf("moby-dick"), weeks = 0, flood = 0, turn = 0;
  const select = h("select", { id: "pbook", onchange: async (e) => { map = await mapOf(e.target.value); build(); } }, all.filter((b) => b.stretches.length > 3).map((b) => h("option", { value: b.slug }, b.title)));
  select.value = "moby-dick";
  const slider = h("input", { type: "range", id: "weeks", min: 0, max: 40, step: 1, value: 0, oninput: () => { weeks = Number(slider.value); show(); } }), shown = h("span");
  const falseVotes = h("button.b", { "aria-pressed": "false", onclick: () => { flood = flood ? 0 : 5000; falseVotes.setAttribute("aria-pressed", String(!!flood)); falseVotes.textContent = flood ? "Take the false votes out again" : "Let 5,000 false votes in"; if (flood && !weeks) { weeks = 12; slider.value = 12; } show(); } }, "Let 5,000 false votes in");
  const spot = h("div"), result = h("div", { "aria-live": "polite" });
  let set;
  function build() { const made = mapBox(map, {}); set = made.set; spot.replaceChildren(made.box); show(); }
  async function show() {
    const mine = ++turn;
    shown.textContent = weeks ? `${plural(weeks, "week")}, 25 played readers each` : "nobody yet";
    let state;
    try { state = await ask(`api/play/${map.slug}?weeks=${weeks}&flood=${flood}`); } catch (error) { return result.replaceChildren(h("p.err", error.message)); }
    if (mine !== turn) return;
    set({ state });
    const named = (verdict) => map.stretches.filter((s) => state.stretches[s.id].verdict === verdict).map((s) => s.name);
    const list = (names) => names.map((n) => `“${n}”`).join(", ");
    result.replaceChildren(h("h2", state.stage === "none" ? "Only the drawing." : state.stage === "few" ? `${plural(state.given, "reader")}: too few to change the drawing.` : `${plural(state.readers, "reader")} correct the drawing.`),
      state.stage === "readers" ? h("ul.dots",
        named("borne out").length > 0 && h("li", h("b", "Borne out: "), list(named("borne out")), ". Clearly more turned back there than elsewhere. A red dot shows how many of 100."),
        named("walked across").length > 0 && h("li", h("b", "Walked across: "), list(named("walked across")), ". Drawn as soft, but readers do not mind it. It fades."),
        named("open").length > 0 && h("li", h("b", "Cannot be told yet: "), list(named("open")), "."),
        state.found.length > 0 && h("li", h("b", "Found by readers: "), "a place that nobody had drawn, red on the map. Somebody has to go there, read it and describe it."))
        : h("p", "The page says how many there are and changes nothing until 20 readers in at least 4 weeks have come."),
      flood > 0 ? h("p", h("b", `${state.aside.toLocaleString("en")} of ${state.given.toLocaleString("en")} votes set aside. `), "The 5,000 false ones all say that people stop on the first pages. They came in one week, and one week can weigh at most three times the usual one and a quarter of all others together. Somebody with patience for months could still bend a map; nobody can do it in an evening.") : "");
  }
  main.replaceChildren(h("div.w.practice", h("h1", "How a map grows"), h("p.played", "Practice corner. These readers are played by the computer. They never touch the real maps."),
    h("p", { style: "margin-top:1rem" }, "On the first day a map is a drawing. Then readers come, and each gives a number and one word. Move the weeks and watch what they do to it."),
    h("p", h("label", { for: "pbook" }, "Book "), select), spot, h("div.under", { style: "border:2px solid;border-top:0" }, h("label.big", { for: "weeks", style: "display:flex;justify-content:space-between;font-weight:700" }, h("span", "Weeks gone by"), shown), slider), h("p", { style: "margin-top:1rem" }, falseVotes), result));
  build();
}

async function readerView() {
  document.title = "On your e-reader: Firm Ground";
  const all = await wall();
  main.replaceChildren(h("div.w", h("h1", "On your e-reader"), h("p", "Two ways. Both are free."),
    h("div.two", h("div", h("h2", "Any e-reader: a book with signposts"), h("p", `Each of the ${all.length} books here can be taken as an EPUB file. Where the ground gets soft, a framed note says what comes and how far it goes, and one tap takes you around.`),
      h("p", h("label", { for: "rb" }, "Book "), h("select", { id: "rb" }, all.map((b) => h("option", { value: b.slug }, b.title))), " ", h("button.b", { onclick: () => { location.hash = "#/" + document.querySelector("#rb").value + "/take"; } }, "Go to it")), h("p.small", "The file stays yours and never asks for anything. Your own books get signposts under ", h("a", { href: "#/yours" }, "A book of your own"), ".")),
    h("div", h("h2", "KOReader: the add-on"), h("p", "KOReader is a free reading program for Kindle, Kobo, PocketBook, Android and Linux. With the add-on it finds your place by itself, in your own copy, by the words on the page."),
      h("ul.dots", h("li", "When the ground gets soft, one line stands at the top: “Marsh: Whale lore. 59 pages. There is a way around.” Otherwise it is silent."), h("li", "If you have not opened the book for five days and come back in soft ground, it tells you where you are."), h("li", "It sends nothing by itself. “I stop here” shows what would be sent, and asks.")),
      h("p", h("a.b", { href: "firmground.koplugin.zip", download: true }, "Take the add-on")),
      h("ol.steps", h("li", "Unpack the file. You get a folder called firmground.koplugin."), h("li", "Connect the e-reader and put the folder into koreader/plugins."), h("li", "Start KOReader again and open one of these books. Tap the top of the page, then the tools menu, “More tools”, “Firm Ground”.")),
      h("p.small", "It works with the texts of these books in any EPUB, FB2 or similar file. In another translation or in a PDF the places are estimated from the page number, and it says “about”.")))));
}

async function aboutView() {
  document.title = "Where it comes from: Firm Ground";
  const [all, check] = await Promise.all([wall(), once("library/check.json")]);
  main.replaceChildren(h("div.w", h("h1", "Where the maps come from"),
    h("div.two", h("div", h("h2", "What each map rests on"),
      h("p", h("b", "The line is measured. "), "A program counts, for every 500 words, how much is said aloud, how long the sentences are, how often he, she, I and you occur, how much is explained instead of told, how many names and words are new. High means that the text carries by itself. It is no judgement of the book."),
      h("p", h("b", "The soft ground is drawn by hand. "), `Beginning, end and advice were written while looking at the text, by an AI and its helpers, not by scholars: they read every begin and end and samples from the middle, not every page. A program then looked up every place in the text. Measuring alone calls ${check.borne} of the ${check.drawn} stretches soft as well, though it calls only ${Math.round(100 * check.share)}% of all pages soft. That is a good sign and no proof: whoever drew had the measurements at hand. Where the two disagree, trust your own boots.`),
      h("p", h("b", "The red dots come from readers, "), "and only from readers. Until 20 of them have come in at least four weeks, there are none. ", h("a", { href: "#/practice" }, "See how a map changes"), "."),
      h("p", h("b", "Tracks at Wikisource "), "are counts of how often a chapter was opened there. They are shown beside the map and never mixed into it.")),
    h("div", h("h2", "What this server sees"), h("ul.dots",
      h("li", h("b", "Where you are in a book: nothing. "), "Your page, the words you type and the page you look at are worked out in your browser. It asks for a map, and for the text when you search in it. So the server can tell that somebody looks at Moby-Dick, not where they are."),
      h("li", h("b", "A step: "), "the book, a number from 0 to 1000 and one word. It adds one to this week’s count and forgets the rest. To hold back crowds it remembers until midnight, in memory only, how many steps came from a network; the key to that memory is thrown away each day."),
      h("li", h("b", "Your own books: nothing. "), "They are measured in your browser. When you pay to open one, the server keeps a mark that only your code and that file together can make."),
      h("li", h("b", "No list of visitors is kept, "), "no cookie is set, and nothing is loaded from anybody else. Whoever runs a server could change that; you cannot see it from outside."),
      h("li", h("b", "Money: "), "a payment with Monero shows neither who you are nor what you read.")),
      h("h2", { style: "margin-top:1.4rem" }, "Can somebody bend a map?"), h("p", "Not in an evening. A network can give three endings per book and day, and a single week weighs at most a quarter of all others together. Somebody who comes back for months, from many networks, can. Then a map would be wrong, and it could not be seen from the numbers alone."))),
    h("h2", { style: "margin-top:1.6rem" }, "Texts, sources, licences"), h("p", "The books are in the public domain in the United States and, as far as we could find out, in Europe, where 70 years must have passed since the death of author and translator. The texts come from Project Gutenberg; its name is a trademark and it has nothing to do with this site. Chapter openings: Wikimedia page views, CC0. Maps, drawings and advice were made for this site. There are no pictures and no fonts from others."),
    h("div", { style: "overflow-x:auto" }, h("table", h("thead", h("tr", ["Book", "Author", "Translated by", "Text"].map((t) => h("th", { scope: "col" }, t)))), h("tbody", check.books.map((b) => h("tr", h("td", h("a", { href: "#/" + b.slug }, b.title)), h("td", b.author), h("td", b.translator || ""), h("td", "Project Gutenberg no. " + b.gutenberg.join(", ")))))))));
}

async function show() {
  const [name = "", spot] = decodeURIComponent(location.hash.replace(/^#\/?/, "")).split("/");
  if (location.hash === "#main") return;
  const views = { all: allView, practice: practiceView, reader: readerView, about: aboutView, yours: () => ownView(main) };
  for (const link of document.querySelectorAll("nav a")) link.toggleAttribute("aria-current", link.dataset.nav === (views[name] ? name : "book"));
  try {
    if (views[name]) await views[name]();
    else {
      const slug = name || "moby-dick";
      if (spot && spot !== "take") {
        const map = await mapOf(slug), at = spot[0] === "@" ? Number(spot.slice(1)) : map.stretches.find((s) => s.id === spot)?.from;
        if (at >= 0) store.set("place." + slug, { pages: store.get("place." + slug, null)?.pages, at });
      }
      await bookView(slug);
    }
    if (spot === "take") main.lastElementChild.scrollIntoView(); else if (name) scrollTo(0, 0);
  } catch (error) {
    main.replaceChildren(h("div.w", h("h1", "This page did not open"), h("p.err", error.message), h("p", h("a.b", { href: "#/" }, "To the maps"))));
  }
}
addEventListener("hashchange", async () => { await show(); main.focus({ preventScroll: true }); });
show();
