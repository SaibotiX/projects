// The pages of the library. Everything that depends on the reader's pay happens here, in the browser.

import { pieces, readEpub, writeEpub } from "./epub.js";
import { findSums } from "./money.js";
import { readText } from "./text.js";
import * as reckon from "./reckon.js";

const main = document.getElementById("main");
const PRACTICE = "This is a practice library with worthless coins. The addresses look real; send no real coins to them.";
const KINDS = {
  roof: "A roof", table: "At table", road: "On the road", clothes: "Clothes", help: "Paid help", heart: "Love and gifts",
  grave: "Sickness and death", books: "Books and learning", crime: "Crime and rewards", luck: "Debts and luck",
  alms: "Alms and tips", sold: "People sold",
};
const SLAVERY = new Set([203]); // sums there are often the price of a human being: never matched with anybody's coffee

// ---------- small tools

function h(tag, attributes, ...children) {
  const [name, ...classes] = tag.split("."), node = document.createElement(name || "div");
  if (classes.length) node.className = classes.join(" ");
  if (attributes && (attributes instanceof Node || typeof attributes !== "object" || Array.isArray(attributes))) { children.unshift(attributes); attributes = null; }
  for (const [key, value] of Object.entries(attributes || {})) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && key !== "list" && key !== "form") node[key] = value;
    else if (value !== false && value !== null) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}
const show = (title, ...nodes) => { document.title = title + " · Ten Thousand a Year"; main.replaceChildren(...nodes.flat().filter(Boolean)); };
const byId = (id) => library.catalogue.find((book) => book.id === id);

class Problem extends Error { constructor(message, status) { super(message); this.status = status; } }
async function ask(path, { body, ticket } = {}) {
  let answer;
  try {
    answer = await fetch(path, { method: body ? "POST" : "GET", body: body && JSON.stringify(body),
      headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...(ticket ? { Authorization: "Ticket " + ticket } : {}) } });
  } catch { throw new Problem("The library does not answer. Is it still running? Then load this page again."); }
  const data = await answer.json();
  if (!answer.ok) throw new Problem(data.error, answer.status);
  return data;
}

const memory = {
  get: (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } },
  set: (key, value) => { try { value === null ? localStorage.removeItem(key) : localStorage.setItem(key, JSON.stringify(value)); } catch { /* a private window forgets; the page still works */ } },
};

const library = {};
let sumsAsked, own = null, ticketCode = memory.get("ticket"), timer;

// Every sum of every book, as objects.
function allSums() {
  sumsAsked ??= ask("library/sums.json").then(({ books, sums }) => {
    library.catalogue = books;
    const years = new Map(books.map((book) => [book.id, book.year]));
    return sums.map(([book, chapter, paragraph, where, dollars, value, per, before, sum, after, cutBefore, cutAfter]) => {
      const money = dollars ? "usd" : "gbp";
      return { book, chapter, paragraph, where, money, value, per, before: (cutBefore ? "… " : "") + before, sum, after: after + (cutAfter ? " …" : ""), weight: reckon.weigh(value, money, years.get(book)) };
    });
  }).catch((error) => { sumsAsked = null; throw error; });
  return sumsAsked;
}

// ---------- the reader

function home() {
  const region = (navigator.language || "").split("-")[1]?.toUpperCase();
  const three = { AU: "AUS", AT: "AUT", BE: "BEL", CA: "CAN", CZ: "CZE", DK: "DNK", EE: "EST", FI: "FIN", FR: "FRA", DE: "DEU", GR: "GRC", HU: "HUN", IE: "IRL", IL: "ISR", IT: "ITA", JP: "JPN", KR: "KOR", LV: "LVA", LT: "LTU", LU: "LUX", MX: "MEX", NL: "NLD", NZ: "NZL", NO: "NOR", PL: "POL", PT: "PRT", SK: "SVK", SI: "SVN", ES: "ESP", SE: "SWE", CH: "CHE", US: "USA" }[region];
  return three || "GBR";
}
// Who reads: { pay, per, place, currency, ordinary, known }. Without an answer, an ordinary person.
function reader() {
  const kept = memory.get("reader") || {};
  const place = kept.place || home(), country = reckon.countries().find(([code]) => code === place);
  const ordinary = country ? country[3] : kept.ordinary, currency = country ? country[2] : "";
  const known = kept.pay > 0 && ordinary > 0;
  return known ? { pay: kept.pay, per: kept.per, place, currency, ordinary, known } : { pay: ordinary || 1, per: "year", place, currency, ordinary: ordinary || 1, known: false };
}
const symbol = (you) => reckon.cash(1, you).replace(/[\d.,\s]/g, "") || "money";

function payForm(redraw) {
  const you = reader(), kept = memory.get("reader") || {};
  const other = you.place === "other";
  const pay = h("input", { id: "pay", inputMode: "decimal", autocomplete: "off", value: you.known ? String(kept.pay) : "", placeholder: you.place === "other" ? "" : reckon.cash(you.ordinary / 12, { currency: "" }) });
  const per = h("select", { id: "per", ariaLabel: "for how long" }, ["year", "month", "week", "day", "hour"].map((unit) => h("option", { value: unit, selected: unit === (kept.per || "month") }, "a" + (unit === "hour" ? "n " : " ") + unit)));
  const place = h("select", { id: "place", ariaLabel: "country" }, [...reckon.countries()].map(([code, name]) => h("option", { value: code, selected: code === you.place }, name)), h("option", { value: "other", selected: other }, "another country"));
  const usual = h("input", { id: "usual", inputMode: "decimal", autocomplete: "off", value: kept.ordinary || "" });
  const message = h("p.problem", { role: "alert" });
  const number = (field) => Number(field.value.replace(/[\s'’]/g, "").replace(/[.,](?=\d{3}(?:\D|$))/g, "").replace(",", "."));
  const save = (event) => {
    event?.preventDefault();
    const typed = pay.value.trim(), value = number(pay);
    if (typed && !(value > 0)) { message.textContent = "Please type your pay as a number, like 2400. Leave it empty to look on with an ordinary pay."; return pay.focus(); }
    const elsewhere = place.value === "other";
    if (elsewhere && event?.type === "submit" && !(number(usual) > 0)) { message.textContent = "Please type what an ordinary full-time job pays in a year where you live. A rough guess will do."; return usual.focus(); }
    memory.set("reader", { pay: typed ? value : null, per: per.value, place: place.value, ordinary: elsewhere ? number(usual) || null : null });
    redraw();
  };
  place.addEventListener("change", save);
  return h("form.pay", { onsubmit: save, noValidate: true },
    h("p.sentence", h("label", { htmlFor: "pay" }, "I earn "), h("span.field", h("span.unit", symbol(you)), pay), " ", per, h("span", " before tax, in "), place, "."),
    other && h("p.usual", h("label", { htmlFor: "usual" }, "An ordinary full-time job there pays, in a year: "), usual),
    h("button.big", { type: "submit" }, "Find me in a book"), message);
}

const payNote = (you) => you.known
  ? h("p.reading", "Reckoned for " + reckon.cash(you.pay, you) + " a" + (you.per === "hour" ? "n " : " ") + you.per + ". ", h("a", { href: "#/" }, "Change"))
  : h("p.reading", "Reckoned for an ordinary pay. ", h("a", { href: "#/" }, "Say what you earn"), ", and it speaks to you.");

// ---------- pieces of a page

const place = (book) => h("span.place", h("a", { href: "#/book/" + book.id }, book.title), ", " + book.author + ", set about " + book.year);
function quotation(before, sum, after) { return h("blockquote", before, h("mark", sum), after); }
const quoted = (entry) => {
  const at = entry.quote.indexOf(entry.sum), whole = /[.!?;”"’'—-]$/.test(entry.quote);
  return quotation((/^[a-z]/.test(entry.quote) ? "… " : "") + entry.quote.slice(0, at), entry.sum, entry.quote.slice(at + entry.sum.length) + (whole ? "" : " …"));
};

function inYourLife(sum, year, you) {
  const told = reckon.tell(sum, year, you);
  return h("p.told", h("strong", told.money), " ", h("span", told.life));
}
const minor = (entry) => ({ value: entry.amount * (byId(entry.book).money === "gbp" ? 240 : 100), money: byId(entry.book).money, per: entry.per });

function scene(sum, you) {
  const book = byId(sum.book);
  return h("article.scene", quotation(sum.before, sum.sum, sum.after), inYourLife(sum, book.year, you),
    h("p.where", place(book), " ", h("a.go", { href: "#/read/" + book.id + "/" + sum.chapter + "/" + sum.paragraph }, "Read on from here")));
}

function grow(list, draw, step) {
  let shown = 0;
  const holder = h("div.scenes"), more = h("button.quiet", { type: "button", onclick: () => add() });
  const add = () => {
    holder.append(...list.slice(shown, shown + step).map(draw));
    shown = Math.min(shown + step, list.length);
    more.hidden = shown >= list.length;
    more.textContent = "Show more (" + (list.length - shown) + " left)";
  };
  add();
  return [holder, more];
}

// ---------- your place

const weightOf = (person) => { const sum = minor(person); return reckon.weigh(sum.value, sum.money, byId(person.book).year) * reckon.TIMES[person.per]; };

function placePage() {
  const you = reader(), mine = reckon.yourWeight(you);
  const ladder = library.people.filter((person) => !SLAVERY.has(person.book)).map((person) => ({ person, weight: weightOf(person) })).sort((a, b) => a.weight - b.weight);
  const distance = (rung) => Math.abs(Math.log(rung.weight / mine));
  const near = ladder.reduce((best, rung) => (distance(rung) < distance(best) ? rung : best));
  const at = ladder.indexOf(near), poorer = ladder.filter((rung) => rung.weight < mine).length;

  const card = ({ person, weight }) => {
    const book = byId(person.book);
    return h("section.found", { ariaLabel: "Your neighbour in literature" },
      h("p.lead", you.known ? "Among all these people, you live next door to" : "On an ordinary pay, you would live next door to"),
      h("h2", person.name), h("p.does", person.does + " in ", h("a", { href: "#/book/" + book.id }, book.title)),
      quoted(person), h("p.line", person.line),
      h("p.told", h("strong", reckon.cash(weight * you.ordinary, you) + " a year"), " is what " + (person.earns ? "that work" : "that income") + " would be today, where you live. An ordinary person then had " + pounds(reckon.ordinaryThen(book.money, book.year), book.money) + " a year."),
      h("p", h("a.go", { href: "#/book/" + book.id }, "All the money in " + book.title)));
  };
  const least = Math.log(ladder[0].weight), most = Math.log(ladder.at(-1).weight);
  const bar = (weight) => { const span = h("span.bar"); span.style.setProperty("--long", 4 + (96 * (Math.log(weight) - least)) / (most - least) + "%"); return span; };
  const rung = ({ person, weight }) => h("li", h("details", h("summary", h("b", person.name), h("span.what", person.does), bar(weight), h("span.sum", reckon.cash(weight * you.ordinary, you))),
    quoted(person), h("p.line", person.line), h("p.where", place(byId(person.book)))));
  const yours = () => h("li.you", h("div", h("b", you.known ? "You" : "An ordinary pay"), h("span.what", poorer + " below, " + (ladder.length - poorer) + " above"), bar(Math.min(Math.max(mine, ladder[0].weight), ladder.at(-1).weight)), h("span.sum", reckon.cash(reckon.yearlyPay(you), you))));
  const list = h("ol.ladder"), whole = h("button.quiet", { type: "button", onclick: () => draw(ladder.map((_, i) => i)) }, "Show the whole ladder, " + ladder.length + " people");
  const draw = (shown) => {
    list.replaceChildren(...shown.filter((i) => i < poorer).map((i) => rung(ladder[i])), yours(), ...shown.filter((i) => i >= poorer).map((i) => rung(ladder[i])));
    whole.hidden = shown.length === ladder.length;
  };
  // the neighbours, and a few further away so that the whole height can be seen
  const some = new Set([-2, -1, 0, 1].map((step) => poorer + step));
  for (let step = 0; step <= 8; step++) some.add(Math.round((step / 8) * (ladder.length - 1)));
  draw([...some].filter((i) => ladder[i]).sort((a, b) => a - b));

  show("Your place",
    h("section.cover", h("p.series", "A circulating library of old novels"), h("h1", "Ten Thousand", h("br"), "a Year"), h("p.pitch", "Mr. Darcy has it. What do you have? Say what you earn, and " + library.catalogue.length + " old novels will show you who lived on the same, what your rent would have paid for, and every sum of money in them as a piece of your own life."), payForm(placePage)),
    card(near), at >= 0 && h("section", h("h2", "The ladder"), h("p", "Your neighbours, and some people far above and below, in what their income would be where you live. A bar twice as long stands for far more than twice the money. Open a rung to read about them."), list, whole),
    sameWeight(you));
}
const pounds = (amount, money) => money === "gbp" ? "£" + Math.round(amount) : "$" + Math.round(amount).toLocaleString("en-GB");

function sameWeight(you) {
  const field = h("input", { id: "mine", inputMode: "decimal", autocomplete: "off" }), result = h("div", { ariaLive: "polite" });
  const examples = [["a coffee", 0.00008], ["a pair of shoes", 0.002], ["a month's rent", 0.022], ["a car", 0.55], ["a flat", 6]];
  const look = async (event) => {
    event?.preventDefault();
    const value = Number(field.value.replace(/[\s'’]/g, "").replace(/[.,](?=\d{3}(?:\D|$))/g, "").replace(",", "."));
    if (!(value > 0)) { result.replaceChildren(h("p.problem", "Please type a sum, like 850.")); return; }
    result.replaceChildren(h("p.wait", "Looking through the shelves …"));
    try {
      const weight = value / you.ordinary, taken = new Map();
      const near = (await allSums()).filter((sum) => !sum.per && !SLAVERY.has(sum.book)).map((sum) => ({ sum, off: Math.abs(Math.log(sum.weight / weight)) })).filter(({ off }) => off < 0.14).sort((a, b) => a.off - b.off)
        .map((hit) => { const seen = taken.get(hit.sum.book) || 0; taken.set(hit.sum.book, seen + 1); return { ...hit, seen }; })
        .filter(({ seen }) => seen < 3).sort((a, b) => a.seen - b.seen);
      result.replaceChildren(near.length ? h("p", "In these scenes the money weighs what " + reckon.cash(value, you) + " weighs for people where you live today.") : h("p", "Nobody in our books handles a sum of that weight. Try one a little larger or smaller."), ...(near.length ? grow(near, ({ sum }) => scene(sum, you), 6) : []));
    } catch (error) { result.replaceChildren(h("p.problem", error.message)); }
  };
  return h("section.same", h("h2", "What did you pay today?"), h("p", "Type any sum from your own life. The library finds the scenes in which somebody pays, owes, steals or inherits the same."),
    h("form.row", { onsubmit: look, noValidate: true }, h("label", { htmlFor: "mine" }, symbol(you)), field, h("button", { type: "submit" }, "Find the scenes")),
    h("p.chips", "For example ", examples.map(([name, weight]) => h("button.chip", { type: "button", onclick: () => { field.value = Number((weight * you.ordinary).toPrecision(2)); look(); } }, name))), result);
}

// ---------- shelves and books

function shelvesPage() {
  const you = reader(), sums = new Map(), tone = (book) => ["red", "blue", "green", "black"][book.id % 4];
  // the picture on a cover is the money in the book: early sums left, late ones right, heavy ones high
  const picture = (book) => {
    const art = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    art.setAttribute("viewBox", "0 0 150 90");
    art.setAttribute("aria-hidden", "true");
    for (const sum of sums.get(book.id) || []) {
      const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      dot.setAttribute("cx", 5 + sum.where * 140);
      dot.setAttribute("cy", Math.min(Math.max(42 - Math.log(sum.weight) * 3.6, 4), 86));
      dot.setAttribute("r", 2.6);
      art.append(dot);
    }
    return art;
  };
  const wide = (book) => (book.title.split(/[\s-]/).some((word) => word.length > 10) ? ".wide" : "");
  const cover = (book) => h("li", h("a.book." + tone(book), { href: "#/book/" + book.id }, h("span.author", book.author), h("span.title" + wide(book), book.title), picture(book), h("span.sums", book.sums + " sums of money"), h("span.year", "set about " + book.year)), h("p.open", book.free ? "Open to everybody" : "To read with a ticket"));
  const list = h("ul.books"), order = h("select", { id: "order", onchange: () => draw() }, [["money", "most money first"], ["year", "by the year of the story"], ["author", "by author"]].map(([value, name]) => h("option", { value }, name)));
  const sorts = { money: (a, b) => b.sums - a.sums, year: (a, b) => a.year - b.year, author: (a, b) => a.author.split(" ").at(-1).localeCompare(b.author.split(" ").at(-1)) || a.year - b.year };
  const draw = () => list.replaceChildren(...[...library.catalogue].sort((a, b) => Boolean(b.free) - Boolean(a.free) || sorts[order.value](a, b)).map(cover));
  show("The shelves", h("h1", "The shelves"), h("p", "The money in every book can be looked at freely. Three books stand open to be read whole, with notes in your money, and the others need a ", h("a", { href: "#/ticket" }, "ticket"), ". The dots on a cover are the money inside: from the first page on the left to the last on the right, small change low and fortunes high."), payNote(you),
    h("p", h("label", { htmlFor: "order" }, "Order: "), order), list);
  return allSums().then((all) => { for (const sum of all) sums.has(sum.book) ? sums.get(sum.book).push(sum) : sums.set(sum.book, [sum]); draw(); });
}

async function bookPage(id) {
  const book = byId(+id);
  if (!book) throw new Problem("This book is not on our shelves.");
  const you = reader(), sums = (await allSums()).filter((sum) => sum.book === book.id), people = library.people.filter((person) => person.book === book.id);
  const biggest = h("input", { type: "checkbox", id: "biggest", onchange: () => draw() }), holder = h("div");
  const draw = () => holder.replaceChildren(...grow(biggest.checked ? [...sums].sort((a, b) => b.weight - a.weight) : sums, (sum) => scene(sum, you), 12));
  draw();
  show(book.title, h("section.title", h("p.series", book.author), h("h1", book.title), h("p.pitch", book.line)),
    book.id === 203 && h("p.grave", "Many of the sums in this book are prices put on human beings. They are translated like all others, because that is what they were: a year of somebody's wages for somebody's child."),
    payNote(you), h("p.row", h("a.big", { href: "#/read/" + book.id + "/0" }, "Read it with notes in your money"), h("span", book.free ? "This book is open to everybody." : "Reading it needs a ticket.")),
    sums.length > 3 && h("section", h("h2", "All the money, from the first page to the last"), chart(sums, book, you)),
    people.length > 0 && h("section", h("h2", "Who lives on what"), people.map((person) => h("article.scene", h("h3", person.name), h("p.does", person.does), quoted(person), inYourLife(minor(person), book.year, you), h("p.line", person.line)))),
    h("section", h("h2", "Every sum in the book"), h("p", h("label", { htmlFor: "biggest" }, biggest, " heaviest first")), holder),
    h("p.small", "The story is set about " + book.year + "; an ordinary person " + (book.money === "gbp" ? "in Britain" : "in the United States") + " then earned about " + pounds(reckon.ordinaryThen(book.money, book.year), book.money) + " in a full year. The text comes from Project Gutenberg, book " + book.id + "."));
}

// Every sum as a dot: along the book from left to right, heavier ones higher, in steps of a working life.
function chart(sums, book, you) {
  const life = reckon.yourWeight(you), steps = [["an hour", 1 / 2080], ["a day", 1 / 260], ["a week", 1 / 52], ["a month", 1 / 12], ["a year", 1], ["ten years", 10], ["a lifetime", 45]].map(([name, years]) => [name, years * life]);
  const weights = sums.map((sum) => sum.weight), low = Math.log(Math.min(...weights) / 1.6), high = Math.log(Math.max(...weights) * 1.6);
  const wide = Math.min(960, main.clientWidth - 36), tall = 340, left = 86, svg = (tag, attributes, ...kids) => { const node = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(attributes)) node.setAttribute(k, v); node.append(...kids); return node; };
  const x = (where) => left + where * (wide - left - 14), y = (weight) => 12 + ((high - Math.log(weight)) / (high - low)) * (tall - 24);
  const picture = svg("svg", { viewBox: "0 0 " + wide + " " + tall, role: "img", "aria-label": "Each dot is one sum of money in the book. The list below has them all." });
  for (const [name, weight] of steps) if (Math.log(weight) > low && Math.log(weight) < high) picture.append(svg("line", { x1: left, x2: wide, y1: y(weight), y2: y(weight), class: "grid" }), svg("text", { x: left - 10, y: y(weight) + 5, "text-anchor": "end" }, name));
  const tip = h("div.tip", { hidden: true }), box = h("div.chart", picture, tip);
  const dots = sums.map((sum) => { const dot = svg("circle", { cx: x(sum.where), cy: y(sum.weight), r: 5 }); picture.append(dot); return dot; });
  let near = -1;
  const find = (event) => {
    const area = picture.getBoundingClientRect(), px = ((event.clientX - area.left) / area.width) * wide, py = ((event.clientY - area.top) / area.height) * tall;
    let best = -1, least = 900;
    sums.forEach((sum, i) => { const off = (x(sum.where) - px) ** 2 + (y(sum.weight) - py) ** 2; if (off < least) { least = off; best = i; } });
    if (best === near) return;
    dots[near]?.classList.remove("on");
    near = best;
    tip.hidden = near < 0;
    if (near < 0) return;
    dots[near].classList.add("on");
    picture.append(dots[near]);
    const sum = sums[near], told = reckon.tell(sum, book.year, you);
    tip.replaceChildren(h("b", sum.sum), h("br"), told.money + ", " + told.life, h("p", "… " + sum.before.slice(-60).replace(/^\S*\s/, "") + sum.sum + sum.after.slice(0, 40).replace(/\s\S*$/, "") + " …"));
    tip.style.left = Math.min(Math.max((x(sum.where) / wide) * area.width - 130, 0), area.width - 260) + "px";
    tip.style.top = (y(sum.weight) / tall) * area.height + 14 + "px";
  };
  picture.addEventListener("pointermove", find);
  picture.addEventListener("pointerdown", find);
  picture.addEventListener("pointerleave", () => { tip.hidden = true; dots[near]?.classList.remove("on"); near = -1; });
  return h("figure", box, h("figcaption", "Every dot is a sum. The lines are pieces of your working life: a dot on “a month” costs you a month's pay. Point at a dot to see it; the list below has them all."));
}

// ---------- reading

const opened = new Map();
async function fetchBook(id) {
  if (id === "own") { if (!own) throw new Problem("Your book was closed with the page. Bring it again."); return own; }
  if (!opened.has(id)) opened.set(id, await ask("library/books/" + id + ".json", { ticket: ticketCode }));
  return opened.get(id);
}

const sumsIn = (chapter) => chapter.paragraphs.reduce((sum, paragraph) => sum + (paragraph.sums?.length || 0), 0);

async function readPage(id, number = "0", spot) {
  let book;
  try { book = await fetchBook(id); } catch (error) {
    if (error.status === 402) return show("A ticket, please", h("h1", "A ticket, please"), h("p", "“" + byId(+id).title + "” can be read with a ticket. The money in it can be looked at without one, and three books stand open to everybody."), h("p.row", h("a.big", { href: "#/ticket" }, "See what a ticket costs"), h("a", { href: "#/book/" + id }, "Back to the book")));
    if (error.status === 503 || !byId(+id)) throw error.status ? error : new Problem(id === "own" ? error.message : "This book is not on our shelves.");
    throw error;
  }
  const you = reader(), c = Math.min(Math.max(+number || 0, 0), book.chapters.length - 1), chapter = book.chapters[c];
  const link = (n) => "#/read/" + id + "/" + n;
  const choose = h("select", { ariaLabel: "Chapter", onchange: (event) => { location.hash = link(event.target.value); } }, book.chapters.map((each, i) => h("option", { value: i, selected: i === c }, each.title + " (" + sumsIn(each) + ")")));
  const first = chapter.paragraphs.findIndex((paragraph) => paragraph.sums?.length), inside = sumsIn(chapter);
  const turn = () => h("nav.turn", { ariaLabel: "Chapters" }, c > 0 ? h("a", { href: link(c - 1) }, "Previous chapter") : h("span"), c + 1 < book.chapters.length ? h("a", { href: link(c + 1) }, "Next chapter") : h("span", "The end"));
  const text = chapter.paragraphs.map((paragraph, i) => {
    const words = pieces(paragraph).map(([part, italic, sum]) => { const inner = italic ? h("i", part) : part; return sum ? h("mark", inner) : inner; });
    const notes = (paragraph.sums || []).map((sum) => { const told = reckon.tell(sum, book.year, you); return h("p", h("strong", told.money), h("span", told.life)); });
    return h("div.para" + (i === +spot ? ".here" : ""), { id: "p" + i }, h("p" + (paragraph.text.includes("\n") ? ".verse" : ""), words), notes.length > 0 && h("aside", { ariaLabel: "In your money" }, notes));
  });
  show(book.title, h("p.series", id === "own" ? h("a", { href: "#/own" }, "Your own book") : h("a", { href: "#/book/" + id }, book.title)), h("h1.chapter", chapter.title), payNote(you),
    h("p.row", choose, h("button", { type: "button", onclick: () => takeHome(book, you) }, "Take it home for an e-reader")),
    h("p.small", "The file has a note at every sum in the whole book. It tells what you earn to anybody you lend it to."), turn(),
    h("p.small", inside ? [inside + (inside === 1 ? " sum" : " sums") + " of money in this chapter. ", h("button.chip", { type: "button", onclick: () => document.getElementById("p" + first).scrollIntoView({ block: "center" }) }, "Go to the first")] : "No sum of money in this chapter. The numbers in the list of chapters say where they are."), h("div.page", text), turn());
  if (spot) document.getElementById("p" + +spot)?.scrollIntoView({ block: "center" });
}

function takeHome(book, you) {
  const pay = reckon.cash(you.pay, you) + " a" + (you.per === "hour" ? "n " : " ") + you.per;
  const file = writeEpub(book, (sum) => { const told = reckon.tell(sum, book.year, you); return told.money + ", or " + told.life + "."; }, [
    you.known ? "An edition for one reader, who earns " + pay + "." : "An edition for a reader with an ordinary pay.",
    "At every sum of money there is a small number. Its note says what the sum would be today where you live, and how long you would work for it.",
    "The story is set about " + book.year + ". An ordinary person then earned about " + pounds(reckon.ordinaryThen(book.money, book.year), book.money) + " in a full year; every sum is weighed against that. Measured by prices instead of pay, old sums come out smaller.",
    ...(book.id ? ["Text: Project Gutenberg, book " + book.id + ". Notes: Ten Thousand a Year."] : []),
  ]);
  const link = h("a", { href: URL.createObjectURL(file), download: book.title.replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "") + "-in-my-money.epub" });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}

// ---------- what things cost

function pricesPage(kind = "all") {
  const you = reader(), field = h("input", { id: "word", type: "search", autocomplete: "off" }), result = h("div", { ariaLive: "polite" });
  const chosen = library.prices.filter((price) => kind === "all" ? price.kind !== "sold" : price.kind === kind).map((price) => { const sum = minor(price); return { price, sum, weight: reckon.weigh(sum.value, sum.money, byId(price.book).year) }; }).sort((a, b) => a.weight - b.weight);
  const item = ({ price, sum }) => h("article.scene", h("h3", price.what), quoted(price), inYourLife(sum, byId(price.book).year, you), h("p.where", place(byId(price.book))));
  const look = async (event) => {
    event.preventDefault();
    const word = field.value.trim().toLowerCase();
    if (word.length < 3) { result.replaceChildren(h("p.problem", "Please type a word of three letters or more, like horse.")); return; }
    try {
      const starts = new RegExp("(?<![a-z])" + word.replace(/[.*+?^$(){}|[\]\\]/g, "\\$&"), "i");
      const hits = (await allSums()).filter((sum) => starts.test(sum.before + sum.sum + sum.after));
      result.replaceChildren(h("p", hits.length ? hits.length + (hits.length === 1 ? " sum is" : " sums are") + " mentioned next to “" + field.value.trim() + "”." : "No sum stands next to that word. Try dinner, horse, doctor, piano or funeral."), ...(hits.length ? grow(hits, (sum) => scene(sum, you), 8) : []));
    } catch (error) { result.replaceChildren(h("p.problem", error.message)); }
  };
  show("What things cost", h("h1", "What things cost"), payNote(you), h("p", "A dinner, a governess, a bribe: what people in the books paid, cheapest first, in your money and your time. Or look for a word near any sum in all the books."),
    h("form.row", { onsubmit: look }, h("label", { htmlFor: "word" }, "A thing or a person"), field, h("button", { type: "submit" }, "Look")), result,
    h("nav.kinds", { ariaLabel: "Kinds of things" }, [["all", "Everything"], ...Object.entries(KINDS)].filter(([key]) => key === "all" || library.prices.some((price) => price.kind === key)).map(([key, name]) => h("a", { href: "#/prices/" + key, "aria-current": key === kind ? "page" : null }, name))),
    kind === "sold" && h("p.grave", "Human beings were bought and sold. These books recorded the prices. They are set in your wages so that nobody can read past them."),
    ...grow(chosen, item, 12));
}

// ---------- your own book

async function ownPage() {
  const valid = ticketCode && (await ask("api/ticket", { ticket: ticketCode }).catch(() => null))?.valid;
  const file = h("input", { type: "file", id: "file", accept: ".txt,.epub" }), year = h("input", { id: "year", inputMode: "numeric", value: own?.year || "" });
  const money = h("select", { id: "money" }, h("option", { value: "gbp" }, "Britain, in pounds"), h("option", { value: "usd" }, "the United States, in dollars"));
  const message = h("p.problem", { role: "alert" });
  const bring = async (event) => {
    event.preventDefault();
    const chosen = file.files[0], when = Number(year.value);
    if (!chosen) return message.replaceChildren("Please choose a file first.");
    if (!(when >= 1650 && when <= 1930)) return message.replaceChildren("Please type the year the story is set in, between 1650 and 1930. That is as far as our wages go.");
    if (chosen.size > 40e6) return message.replaceChildren("This file is larger than 40 megabytes. Please choose a smaller one.");
    try {
      const book = /\.epub$/i.test(chosen.name) ? await readEpub(await chosen.arrayBuffer()) : { chapters: readText(await chosen.text()) };
      let found = 0;
      for (const chapter of book.chapters) for (const paragraph of chapter.paragraphs) { paragraph.sums = findSums(paragraph.text, money.value); found += paragraph.sums.length; }
      if (!book.chapters.length) return message.replaceChildren("There was no text in this file. A scanned book is only pictures; look for one with text.");
      own = { title: book.title || chosen.name.replace(/\.\w+$/, ""), author: book.author || "", year: when, chapters: book.chapters, found };
      own.first = book.chapters.findIndex((chapter) => chapter.paragraphs.some((paragraph) => paragraph.sums.length));
      ownPage();
    } catch (error) { message.replaceChildren(error.message || "This file could not be read."); }
  };
  show("Your own book", h("h1", "Your own book"), h("p", "Bring any old English or American novel you have as a file, a plain text or an EPUB without a lock. Your browser finds the money in it and writes the notes. The book is not sent to the library."),
    own && h("section.found", h("h2", own.title), h("p", own.found + " sums of money found in " + own.chapters.length + " chapters."), own.found > 0 && h("p", h("a.big", { href: "#/read/own/" + Math.max(own.first, 0) }, "Read it with notes"))),
    valid ? h("form.stack", { onsubmit: bring, noValidate: true }, h("label", { htmlFor: "file" }, "The book"), file, h("label", { htmlFor: "money" }, "The story is set in"), money, h("label", { htmlFor: "year" }, "in about the year"), year, h("button.big", { type: "submit" }, "Find the money in it"), message)
      : h("p.row", h("a.big", { href: "#/ticket" }, "This needs a ticket"), h("span", "Try the notes first in a book that is open to everybody, such as ", h("a", { href: "#/book/5348" }, "Ragged Dick"), ".")));
}

// ---------- the ticket

async function ticketPage() {
  clearTimeout(timer);
  const { price } = await ask("api/desk");
  const mudie = reckon.weigh(252, "gbp", 1842), you = reader();
  const message = h("p.problem", { role: "alert" });
  const intro = [h("h1", "The ticket"), h("p.pitch", "In 1842 Mudie's library in London lent out novels for a guinea a year, more than an ordinary person earned in " + Math.floor(mudie * 52) + " weeks. Ours costs " + price + " Monero a year, an example price."),
    h("ul.plain", h("li", "Read all " + library.catalogue.length + " books with notes in your money."), h("li", "Take them home as files for your e-reader. They stay yours when the ticket has run out."), h("li", "Have your own books annotated, as many as you like.")),
    h("p", "Pay what you like. Money buys time in proportion: half the price is half a year, twice the price is two years. No name, no e-mail, no account.")];
  if (!ticketCode) {
    const typed = h("input", { id: "code", autocomplete: "off", spellcheck: false });
    return show("Ticket", ...intro, h("p.small", PRACTICE), h("p", h("button.big", { type: "button", onclick: async () => { try { ticketCode = (await ask("api/ticket", { body: {} })).code; memory.set("ticket", ticketCode); ticketPage(); } catch (error) { message.textContent = error.message; } } }, "Get a ticket")),
      h("form.row", { onsubmit: async (event) => { event.preventDefault(); try { await ask("api/ticket", { ticket: typed.value.trim() || "-" }); ticketCode = typed.value.trim(); memory.set("ticket", ticketCode); ticketPage(); } catch (error) { message.textContent = error.message; } } }, h("label", { htmlFor: "code" }, "I have one already, its number is"), typed, h("button", { type: "submit" }, "Use it")), message);
  }
  let ticket;
  try { ticket = await ask("api/ticket", { ticket: ticketCode }); } catch (error) {
    if (error.status !== 404) throw error;
    return show("Ticket", ...intro, h("p.problem", "The ticket kept in this browser is not known here: " + ticketCode), h("p", h("button", { type: "button", onclick: () => { ticketCode = null; memory.set("ticket", null); ticketPage(); } }, "Put it away")));
  }
  if (!location.hash.startsWith("#/ticket")) return;
  const until = new Date(ticket.until * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  const state = +ticket.arriving ? "Your coins are on their way: " + ticket.arriving + ". They count as soon as the next block is found, usually within a few minutes; here it takes seconds."
    : ticket.valid ? "Valid until " + until + "." : +ticket.paid ? "This ticket ran out on " + until + ". Pay again to go on with it." : "Nothing paid yet.";
  const amount = h("input", { id: "amount", inputMode: "decimal", value: price }), buys = h("span");
  const tellTime = () => { const days = (Number(amount.value.replace(",", ".")) / price) * 365; buys.textContent = days > 0 ? "buys " + (days >= 700 ? reckon.count(days / 365) + " years" : days >= 1.5 ? Math.round(days) + " days" : Math.max(1, Math.round(days * 24)) + " hours") : ""; };
  amount.addEventListener("input", tellTime);
  tellTime();
  const square = h("img", { alt: "The address as a square code", width: 190, height: 190, src: "data:image/svg+xml," + encodeURIComponent(ticket.square) });
  const pay = async (event) => {
    event.preventDefault();
    const button = event.target.querySelector("button");
    button.disabled = true;
    try { await ask("api/practice/pay", { body: { amount: amount.value.replace(",", ".") }, ticket: ticketCode }); ticketPage(); } catch (error) { message.textContent = error.message; button.disabled = false; }
  };
  show("Ticket", h("h1", "Your ticket"), h("section.ticket", h("p.series", "Reader's ticket"), h("p.code", ticketCode), h("p.state", { role: "status" }, state), +ticket.held > 0 && h("p", ticket.held + " more has arrived, but its sender locked it until later. It counts from the day it opens."), h("p.small", "Write this number down. It is the only key: whoever has it can use the ticket, and we cannot find it for you.")),
    ticket.valid && h("p.row", h("a.big", { href: "#/shelves" }, "To the shelves"), h("a", { href: "#/own" }, "Bring your own book")),
    h("h2", ticket.valid ? "Add more time" : "Pay"), h("p", "Send Monero to this address, any amount, at any time. It belongs to this ticket for good, so late money still counts."),
    h("div.till", square, h("p.address", ticket.address)), h("p.small", PRACTICE),
    h("form.row.practice", { onsubmit: pay }, h("label", { htmlFor: "amount" }, "Pay from the practice purse"), amount, buys, h("button", { type: "submit" }, "Pay with practice coins")), message,
    h("details", h("summary", "What is Monero, and why do you ask for it?"), h("p", "Monero is money on the internet that works like coins in a hand: it goes from one person to another without a bank, and nobody looking on can see who paid whom or how much. You keep it in a wallet, a small program on your phone or computer."), h("p", "A library that takes cards must keep a list of who its readers are. This one wants no such list. It knows a ticket number and what was paid for it.")),
    h("p", h("button.quiet", { type: "button", onclick: () => { if (confirm("Put this ticket away? Without its number you cannot use it again.")) { ticketCode = null; memory.set("ticket", null); opened.clear(); ticketPage(); } } }, "Put this ticket away on this computer")));
  const watch = async () => {
    const now = await ask("api/ticket", { ticket: ticketCode || "-" }).catch(() => null);
    if (!location.hash.startsWith("#/ticket")) return;
    if (now && (now.arriving !== ticket.arriving || now.paid !== ticket.paid)) ticketPage(); else timer = setTimeout(watch, 3000);
  };
  timer = setTimeout(watch, 3000);
}

// ---------- how we reckon

function reckoningPage() {
  const you = reader(), darcy = reckon.weigh(10000 * 240, "gbp", 1811), from = reckon.sources();
  show("How we reckon", h("h1", "How we reckon"),
    h("h2", "One rule"), h("p", "We ask how big a share a sum was of what an ordinary person earned in a full year, in that country, in the year of the story. The same share of an ordinary pay today, where you live, is what the sum would be to you. Then we divide by your own pay, and it becomes time."),
    h("p", "Mr. Darcy's ten thousand pounds: around 1811 an ordinary person earned about " + pounds(reckon.ordinaryThen("gbp", 1811), "gbp") + " a year, so he has the pay of " + reckon.count(darcy) + " people. Today, where you live, that is " + reckon.cash(darcy * you.ordinary, you) + " a year."),
    h("h2", "Why others tell you less"), h("p", "Most converters go by prices: how much bread the money bought. By that measure old sums come out many times smaller, because people today are richer and bread is cheaper for them. Both answers are right. Ours tells what a sum meant among the people in the room: whether it was a tip, a month or a life."),
    h("h2", "What is certain and what is not"), h("ul.plain", h("li", "Every quotation stands in the book, letter by letter. A program checks that."), h("li", "A program finds the sums. It leaves out what is vague, like “a few pounds”, and it can miss one or, seldom, take a wrong one."), h("li", "The year of a story is often our estimate, from the story itself."), h("li", "Old wages are the work of historians piecing together records. They are estimates, not exact to the penny. Wages of women, children and servants were far lower than the average."), h("li", "Servants and farm hands often had bed and board besides their pay. A governess with £30 was poor, but fed."), h("li", "A year of work is counted as 52 weeks, 260 days of 8 hours for you, and 300 days for them.")),
    h("h2", "Where the wages come from"), h("ul.plain", h("li", "Britain: " + from.gbp), h("li", "United States: " + from.usd), h("li", "Today: " + from.now)),
    h("h2", "Your pay is your business"), h("p", "What you type is kept in this browser and reckoned with here. The library's computer is asked for the same pages whatever you earn, so it cannot tell. It could see which book a ticket opens. It does not write that down."),
    h("p", h("button.quiet", { type: "button", onclick: () => { memory.set("reader", null); location.hash = "#/"; } }, "Forget what I earn")));
}

// ---------- finding the way

const pages = { "": placePage, shelves: shelvesPage, book: bookPage, read: readPage, prices: pricesPage, own: ownPage, ticket: ticketPage, reckoning: reckoningPage };
async function go() {
  clearTimeout(timer);
  const [name = "", ...rest] = location.hash.replace(/^#\/?/, "").split("/");
  for (const link of document.querySelectorAll("header nav a")) {
    const here = link.hash === "#/" + name || (["book", "read"].includes(name) && link.hash === "#/shelves");
    here ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current");
  }
  window.scrollTo(0, 0);
  try {
    if (!pages[name]) throw new Problem("There is no such page.");
    await pages[name](...rest);
  } catch (error) {
    if (!(error instanceof Problem)) console.error(error);
    show("Something is missing", h("h1", "Something is missing"), h("p.problem", error instanceof Problem ? error.message : "This page could not be drawn."), h("p", h("a", { href: "#/" }, "Back to the front desk")));
  }
}
document.getElementById("skip").addEventListener("click", (event) => { event.preventDefault(); main.focus(); });

try {
  const [catalogue, people, prices, wages] = await Promise.all(["catalogue", "people", "prices", "wages"].map((name) => ask("library/" + name + ".json")));
  Object.assign(library, { catalogue, people, prices });
  reckon.useWages(wages);
  window.addEventListener("hashchange", go);
  await go();
} catch (error) { main.replaceChildren(h("p.problem", error.message)); }
