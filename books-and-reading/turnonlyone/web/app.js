import { TURNS, begin, turn, drawTwo, Text } from "./core.js";
import { readEpub } from "./epub.js";

const $ = (q) => document.querySelector(q);
const table = $("#table");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const FIRST_PAIR = [16389, 5230];
const TIMES = ["", "turned once", "once more and it is yours"];

/* What the browser remembers: how often a book lay here, and the place in each book begun. */
const memory = (() => {
  try {
    return { seen: {}, begun: {}, ...JSON.parse(localStorage.getItem("turnonlyone")) };
  } catch {
    return { seen: {}, begun: {} };
  }
})();
function remember() {
  try {
    localStorage.setItem("turnonlyone", JSON.stringify(memory));
  } catch { /* A browser that keeps nothing still plays the round. */ }
}

function make(tag, name, ...inside) {
  const el = document.createElement(tag);
  if (name) el.className = name;
  el.append(...inside);
  return el;
}

function button(text, action, name) {
  const b = make("button", name, text);
  b.type = "button";
  b.onclick = action;
  return b;
}

function say(big, ...rest) {
  $("#say").replaceChildren(make("p", "big", big), ...rest.map((r) => make("p", "", ...[r].flat())));
}

const glide = "cubic-bezier(.45, .05, .25, 1)";
/** Moves an element and leaves it in its last position. */
async function move(el, frames, duration, easing = glide) {
  const last = Array.isArray(frames) ? frames.at(-1) : frames;
  if (!still.matches) await el.animate(frames, { duration, easing, fill: "forwards" }).finished;
  for (const [k, v] of Object.entries(last)) if (k !== "offset") el.style[k] = v;
  el.getAnimations().forEach((a) => a.cancel());
}
const wait = (ms) => new Promise((done) => setTimeout(done, still.matches ? 0 : ms));

/* ---- one book on the table ---- */

const word = (w) => {
  const m = /^(\n?[^_\n]*)_([^_]+)_([^_]*)$/.exec(w);
  return m ? [m[1], make("em", "", m[2]), m[3]] : [w];
};

class Book {
  constructor({ id, title, author, year, paras }) {
    Object.assign(this, { id, title, author, year, text: new Text(paras), place: 0 });
    this.own = String(id).startsWith("own:");
    this.page = this.side();
    this.ruler = this.side();
    this.ruler.classList.add("measure");
    this.ruler.setAttribute("aria-hidden", "true");
    this.inside = make("div", "inside", this.ruler, this.page);
    this.body = make("div", "body", this.inside, make("div", "back"));
    this.stage = make("div", "stage", this.body);
    this.pull = make("div", "pull");
    this.el = make("section", "book", this.stage, this.pull);
    this.leaves = [];
  }

  side() {
    return make("div", "side", make("div", "text"), make("div", "foot"));
  }

  write(side, from, to, foot) {
    side.firstChild.replaceChildren(...this.text.slice(from, to).map((p) => {
      const el = make(p.heading ? "h3" : "p", "");
      if (p.verse || p.begun) el.classList.add("flush");
      p.words.forEach((w, i) => el.append(...(i ? [" "] : []), ...word(w)));
      return el;
    }));
    side.lastChild.textContent = foot;
  }

  fits = (from, to) => {
    this.write(this.ruler, from, to, "");
    const box = this.ruler.firstChild;
    return box.scrollHeight <= box.clientHeight;
  };

  /** What stands at the foot of a page that begins at `place`. */
  foot(place) {
    if (this !== reading) return String(round.turned[books.indexOf(this)] + 1);
    const p = (100 * place) / this.text.length;
    return (p < 10 ? p.toFixed(1) : Math.floor(p)) + " % read";
  }

  /** Lays the page that begins at the present place. */
  lay() {
    this.end = this.text.pageEnd(this.place, this.fits);
    this.ruler.firstChild.replaceChildren();
    this.write(this.page, this.place, this.end, this.foot(this.place));
  }

  /** A leaf that carries `front` and hangs on the spine. */
  leaf(front) {
    const shade = make("div", "shade");
    front.append(shade);
    const leaf = make("div", "leaf", front, make("div", "side rear"));
    leaf.shade = shade;
    this.inside.append(leaf);
    return leaf;
  }

  turnedOver() {
    const width = parseFloat(getComputedStyle(this.el).getPropertyValue("--sliver"));
    return "rotateY(-180deg) scaleX(" + width * (1 - 0.18 * Math.min(this.leaves.length, 3)) + ")";
  }

  async over(leaf) {
    const flat = { transform: "rotateY(0deg) scaleX(1)" };
    move(leaf.shade, [{ opacity: 0 }, { opacity: 0.28 }, { opacity: 0 }], 850);
    await move(leaf, [flat, { transform: this.turnedOver() }], 850);
    leaf.style.zIndex = this.leaves.length;
    this.leaves.push(leaf);
    if (this.leaves.length > 4) this.leaves.shift().remove();
  }

  /** Turns to the next page: the old one swings over, the new one lies under it. */
  async forward() {
    const old = this.page.cloneNode(true);
    const leaf = this.leaf(old);
    this.place = this.end;
    this.lay();
    await this.over(leaf);
  }

  async backward() {
    const from = this.text.pageStart(this.place, this.fits);
    const front = this.side();
    this.write(front, from, this.place, this.foot(from));
    this.leaves.pop()?.remove();
    const leaf = this.leaf(front);
    await move(leaf, [{ transform: this.turnedOver() }, { transform: "rotateY(0deg) scaleX(1)" }], 850);
    this.place = from;
    this.lay();
    leaf.remove();
  }

  /** Shuts the book and lays it on its face. */
  async close() {
    this.el.classList.remove("open");
    await Promise.all(this.leaves.map((l) => move(l, { opacity: 0 }, 200)));
    this.leaves.forEach((l) => l.remove());
    this.leaves = [];
    await move(this.body, [{ transform: "rotateY(0deg)" },
      { transform: "translateY(-14px) rotateY(-90deg)" }, { transform: "rotateY(-180deg)" }], 900);
    this.page.hidden = true;
    this.pull.replaceChildren();
  }

  cover() {
    const name = make("b", this.title.length > 34 ? "long" : "", this.title);
    return make("div", "cover", name, make("span", "", this.author + (this.year ? ", " + this.year : "")));
  }

  async reveal(kept) {
    this.el.classList.add(kept ? "kept" : "lost");
    this.front = this.cover();
    this.inside.append(this.front);
    await move(this.body, [{ transform: "rotateY(-180deg) scale(1)" },
      { transform: "translateY(-22px) rotateY(-270deg) scale(1)" },
      { transform: "rotateY(-360deg) scale(" + (kept ? 1 : 0.86) + ")" }], 1100);
  }

  /** Opens the cover; the page that waits lies under it. */
  async open() {
    this.body.style.transform = "";
    this.page.hidden = false;
    this.front?.remove();
    const leaf = this.leaf(this.cover());
    this.lay();
    await this.over(leaf);
    this.el.classList.add("open");
  }
}

/** Brings something back into sight on a small screen, where one has scrolled between two books. */
function show(el) {
  const { top } = el.getBoundingClientRect();
  if (top < 0 || top > innerHeight / 2) {
    scrollBy({ top: top - 24, behavior: still.matches ? "auto" : "smooth" });
  }
}

/* ---- the round ---- */

const lead = [...$("#say").children];
let house = [];
let own = [];
let books = [];
let round = begin();
let reading = null;
let busy = false;

/** One movement at a time: what is pressed meanwhile does not count. */
const alone = (action) => async (...args) => {
  if (busy) return;
  busy = true;
  try {
    await action(...args);
  } finally {
    busy = false;
  }
};

async function fetchBook(id) {
  const answer = await fetch("books/" + id + ".json");
  if (!answer.ok) throw new Error(answer.status);
  return answer.json();
}

function trouble() {
  say("The books cannot be reached.", "Is start.py still running? Then load this page again.");
}

const deal = alone(async () => {
  let pair;
  if (own.length >= 2) {
    const ids = drawTwo([...own.keys()], {}, Math.random);
    pair = ids.map((i) => own[i]);
    own = own.filter((b) => !pair.includes(b));
    say("Your own pile.", "Two of your books lie here without covers. Turn only the one you want to go on with.");
  } else {
    const fresh = Object.keys(memory.seen).length === 0;
    const ids = fresh ? FIRST_PAIR : drawTwo(house, memory.seen, Math.random);
    try {
      pair = await Promise.all(ids.map(fetchBook));
    } catch {
      return trouble();
    }
    for (const id of ids) memory.seen[id] = (memory.seen[id] ?? 0) + 1;
    remember();
    $("#say").replaceChildren(...lead);
    offerBegun();
  }
  reading = null;
  round = begin();
  books = pair.map((b) => new Book(b));
  table.className = "";
  table.replaceChildren(...books.map((b) => b.el));
  $("#act").replaceChildren();
  books.forEach((b, i) => {
    b.el.setAttribute("aria-label", i ? "The second book" : "The first book");
    b.el.classList.add("open");
    b.count = make("span", "count", TIMES[0]);
    b.pull.append(button("Turn this one", () => turnOne(i)), b.count);
    b.lay();
    b.stage.onclick = (e) => {
      if (e.target.closest(".side") && getSelection().isCollapsed) turnOne(i);
    };
  });
});

const turnOne = alone(async (i) => {
  if (round.kept !== null || reading) return;
  round = turn(round, i);
  const n = round.turned[i];
  if (round.kept === null) books[i].count.textContent = TIMES[n];
  else books.forEach((b) => (b.pull.style.visibility = "hidden"));
  await books[i].forward();
  if (round.kept === null) return;
  await wait(250);
  show(table);
  await Promise.all(books.map((b) => b.close()));
  say("One of them is yours.", "You turned it three times. Which book was it?");
  const go = button("Turn them over", reveal);
  $("#act").replaceChildren(go);
  go.focus({ preventScroll: true });
  $("#act").scrollIntoView({ block: "nearest", behavior: still.matches ? "auto" : "smooth" });
});

const by = (b) => b.title + (b.author ? ", by " + b.author : "");

const reveal = alone(async () => {
  $("#act").replaceChildren();
  const kept = books[round.kept];
  const lost = books[1 - round.kept];
  await Promise.all([kept.reveal(true), lost.reveal(false)]);
  say("You keep " + kept.title + ".",
    "Three pages of it are already behind you. What you put back was " + by(lost) + ".");
  if (kept.own) {
    const { words } = kept.text.slice(kept.place, kept.place + 7)[0];
    $("#say").append(make("p", "", "To go on in your e-reader, search there for: “" + words.join(" ") + "”"));
  }
  const go = button("Read on", () => readOn(kept, lost));
  $("#act").replaceChildren(go, button("Two other books", deal, "quiet"));
  go.focus({ preventScroll: true });
});

/* ---- reading on ---- */

function keep(b) {
  if (b.own) return;
  memory.begun[b.id] = { title: b.title, place: b.place, when: Date.now() };
  remember();
}

const readOn = alone(async (book, other) => {
  reading = book;
  $("#act").replaceChildren();
  if (other) {
    await move(other.el, { opacity: 0 }, 300);
    const before = book.el.getBoundingClientRect();
    other.el.remove();
    table.className = "one";
    const after = book.el.getBoundingClientRect();
    move(book.el, [{ transform: "translate(" + (before.x - after.x) + "px," + (before.y - after.y) + "px)" },
      { transform: "none" }], 600);
    await wait(600);
  }
  show(table);
  say(book.title + ".", [book.author + ". ", ...(book.own ? [] : [source(book)])]);
  await book.open();
  book.stage.onclick = (e) => {
    if (e.target.closest(".side") && getSelection().isCollapsed) leafOn();
  };
  controls(book);
  keep(book);
});

function source(book) {
  const a = make("a", "", "The whole book for your e-reader, free at Project Gutenberg.");
  a.href = "https://www.gutenberg.org/ebooks/" + book.id;
  a.rel = "noreferrer";
  return a;
}

function controls(book) {
  const next = button("Turn the page", leafOn);
  const back = button("Back", leafBack, "quiet");
  $("#act").replaceChildren(back, next, button("Two other books", deal, "quiet"));
  book.refresh = () => {
    back.disabled = book.place === 0;
    next.disabled = book.end >= book.text.length;
  };
  book.refresh();
  next.focus({ preventScroll: true });
}

const leafOn = alone(async () => {
  const b = reading;
  if (!b || b.end >= b.text.length) return;
  await b.forward();
  b.refresh();
  keep(b);
});

const leafBack = alone(async () => {
  const b = reading;
  if (!b || b.place === 0) return;
  await b.backward();
  b.refresh();
  keep(b);
});

function offerBegun() {
  const begun = Object.entries(memory.begun).sort((a, b) => b[1].when - a[1].when).slice(0, 3);
  if (!begun.length) return;
  const line = make("p", "", "Or go on where you were: ");
  begun.forEach(([id, { title, place }], i) => {
    const a = make("a", "", title);
    a.href = "#" + id;
    a.onclick = async (e) => {
      e.preventDefault();
      let data;
      try {
        data = await fetchBook(id);
      } catch {
        return trouble();
      }
      const book = new Book(data);
      book.place = Math.min(place, book.text.length - 1);
      table.className = "one";
      table.replaceChildren(book.el);
      books = [];
      readOn(book);
    };
    line.append(i ? ", " : "", a);
  });
  line.append(".");
  $("#say").append(line);
}

/* ---- what lies around the table ---- */

$("#others").onclick = async () => {
  await deal();
  scrollTo({ top: 0, behavior: still.matches ? "auto" : "smooth" });
};

$("#files").onchange = async (e) => {
  const files = [...e.target.files];
  e.target.value = "";
  const good = [];
  const bad = [];
  for (const file of files) {
    try {
      good.push(await readEpub(file));
    } catch (error) {
      bad.push(file.name + " " + (error instanceof RangeError ? "is damaged" : error.message) + ".");
    }
  }
  if (files.length && good.length < 2) bad.push("It takes two books that can be opened. Please choose more.");
  $("#trouble").textContent = bad.join("\n");
  if (good.length < 2) return;
  own = good;
  await deal();
  scrollTo({ top: 0, behavior: still.matches ? "auto" : "smooth" });
};

addEventListener("keydown", (e) => {
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  if (e.key === "ArrowLeft") reading ? leafBack() : books.length && turnOne(0);
  else if (e.key === "ArrowRight") reading ? leafOn() : books.length && turnOne(1);
});

let later;
addEventListener("resize", () => {
  clearTimeout(later);
  later = setTimeout(alone(async () => {
    if (reading) {
      reading.lay();
      reading.refresh?.();
    } else if (round.kept === null) {
      books.forEach((b) => b.lay());
    }
  }), 200);
});

try {
  const answer = await fetch("books/list.json");
  house = await answer.json();
  await deal();
} catch {
  trouble();
}
