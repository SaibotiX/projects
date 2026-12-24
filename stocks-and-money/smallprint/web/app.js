import * as story from "./story.js";

const main = document.querySelector("main");
const memory = {
  get(name) { try { return JSON.parse(localStorage.getItem("smallprint." + name)); } catch { return null; } },
  set(name, value) { try { value === null ? localStorage.removeItem("smallprint." + name) : localStorage.setItem("smallprint." + name, JSON.stringify(value)); } catch { /* a browser that keeps nothing */ } },
};

/** h("p.small", {title: "x"}, "text", child): an element. */
function h(what, ...rest) {
  const [tag, ...classes] = what.split("."), element = document.createElement(tag);
  if (classes.length) element.className = classes.join(" ");
  for (const part of rest.flat(3)) {
    if (part === null || part === undefined || part === false) continue;
    if (typeof part === "object" && !(part instanceof Node)) for (const [name, value] of Object.entries(part)) {
      if (value === undefined || value === false) continue;
      if (name in element && name !== "list") element[name] = value; else element.setAttribute(name, value);
    } else element.append(part);
  }
  return element;
}
function svg(tag, attributes, ...children) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) name.startsWith("on") ? element.addEventListener(name.slice(2), value) : element.setAttribute(name, value);
  element.append(...children.flat());
  return element;
}

async function ask(path, { body, ticket } = {}) {
  let answer;
  try {
    answer = await fetch(path, { method: body ? "POST" : "GET", body: body && JSON.stringify(body),
      headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...(ticket ? { Authorization: "Ticket " + ticket } : {}) } });
  } catch { throw new Error("The register does not answer. Is it still running?"); }
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw Object.assign(new Error(data.error || "Something went wrong. Try again."), { status: answer.status });
  return data;
}

let ticketCode = memory.get("ticket"), timer;
const catalogue = await ask("library/catalogue.json"), notices = await ask("library/notices.json");
const bySlug = Object.fromEntries(catalogue.map((entry) => [entry.slug, entry]));
const FIRST = Math.min(...catalogue.map((entry) => entry.per[0][0])), LAST = Math.max(...catalogue.map((entry) => entry.per.at(-1)[0]));
const YEARS = Array.from({ length: LAST - FIRST + 1 }, (_, i) => FIRST + i);
const REPORTS = catalogue.reduce((sum, entry) => sum + entry.per.length, 0);
const TRADES = { tech: "Computers and the internet", money: "Banks and money", shops: "Shops", food: "Food and drink", makers: "Things people buy", media: "Media and play", cars: "Cars and motorcycles", planes: "Planes and airlines", travel: "Travel and transport", health: "Health", tobacco: "Tobacco", energy: "Energy", phones: "Telephones" };
const number = (value) => value.toLocaleString("en-GB");
const plural = (count, one, many = one + "s") => number(count) + " " + (count === 1 ? one : many);
const PRACTICE = "This register runs with practice coins that are worth nothing.";

function show(title, ...content) {
  clearTimeout(timer); hideTip();
  document.title = title ? title + " - The Small Print" : "The Small Print";
  main.replaceChildren(...content.flat(3).filter(Boolean));
}
function problem(title, error) {
  show(title, h("h1", title), h("p.problem", error.message), h("p", h("button", { type: "button", onclick: route }, "Try again")));
}

// ---------- small drawings

/** The engraved band of a share certificate: one curve wound many times. */
function engraving(seed, wide = 1200, high = 90) {
  const lines = [];
  for (let k = 0; k < 9; k++) {
    let path = "";
    for (let x = 0; x <= wide; x += 4) {
      const t = x / wide * Math.PI * 2, y = high / 2 + Math.sin(t * (7 + seed % 5) + k * Math.PI / 9) * high * 0.3 * Math.cos(t * (2 + seed % 3) + k * 0.22) + Math.sin(t * 23 + k) * high * 0.1;
      path += (x ? "L" : "M") + x + " " + y.toFixed(1);
    }
    lines.push(svg("path", { d: path }));
  }
  return svg("svg", { class: "engraving", viewBox: "0 0 " + wide + " " + high, preserveAspectRatio: "none", "aria-hidden": "true" }, lines);
}
const seedOf = (slug) => [...slug].reduce((sum, letter) => sum + letter.charCodeAt(0), 0);

/** The life of a sentence on the line of all years. */
function strip(from, to, lives, dead) {
  const place = (year) => (year - from) / (to - from + 1) * 100;
  const line = svg("svg", { class: "strip" + (dead ? " dead" : ""), viewBox: "0 0 100 6", preserveAspectRatio: "none", "aria-hidden": "true" }, svg("rect", { class: "base", x: 0, y: 2.5, width: 100, height: 1 }));
  for (const [a, b] of lives) line.append(svg("rect", { class: "life", x: place(a), y: 0, width: Math.max(0.8, place(b + 1) - place(a)), height: 6 }));
  if (dead) line.append(svg("rect", { class: "end", x: Math.min(99, place(lives.at(-1)[1] + 1)), y: 0, width: 1, height: 6 }));
  return line;
}
const tip = document.body.appendChild(h("div.tip", { hidden: true }));
function hideTip() { tip.hidden = true; }
function showTip(event, words) {
  tip.textContent = words; tip.hidden = false;
  const box = tip.getBoundingClientRect(), target = event.target.getBoundingClientRect();
  tip.style.left = Math.max(8, Math.min(innerWidth - box.width - 8, target.left + target.width / 2 - box.width / 2)) + "px";
  tip.style.top = (target.top > box.height + 12 ? target.top - box.height - 8 : target.bottom + 8) + scrollY + "px";
}
const marked = (before, after) => story.changes(before, after).flatMap((part) => [part.kind === "same" ? part.text : h(part.kind === "gone" ? "del" : "ins", part.text), " "]);
/** The text with the looked-for words marked, also in another form: tariff, tariffs. */
function pickOut(text, phrase) {
  const stems = phrase.toLowerCase().match(/[\p{L}\p{N}]+/gu)?.map((word) => word.length > 5 ? word.slice(0, -2) : word.length > 3 ? word.replace(/s$/, "") : word) || [];
  const wanted = new RegExp("(?<![\\p{L}\\p{N}])(" + stems.map((stem) => stem + "[\\p{L}\\p{N}]*").join("[^\\p{L}\\p{N}]+") + ")", "giu");
  return stems.length ? text.split(wanted).map((part, i) => i % 2 ? h("mark", part) : part) : [text];
}
const quote = (text, long = 420) => text.length > long ? text.slice(0, text.lastIndexOf(" ", long)) + " ..." : text;

// ---------- first page

const EXAMPLES = ["pandemic", "artificial intelligence", "subprime", "climate change", "ransomware", "tariffs", "newspapers", "social media", "bitcoin", "ChatGPT"];
function searchForm(value = "") {
  const field = h("input", { type: "search", id: "word", value, placeholder: "a word, or a few", maxLength: 80, autocomplete: "off", required: true });
  return h("form.search", { role: "search", onsubmit: (event) => { event.preventDefault(); if (field.value.trim()) location.hash = "#/word/" + encodeURIComponent(field.value.trim()); } },
    h("label", { htmlFor: "word" }, "Who said it first, and who stopped?"), h("div", field, h("button.big", { type: "submit" }, "Look")),
    h("p.chips", "Try ", EXAMPLES.map((word) => h("a", { href: "#/word/" + encodeURIComponent(word) }, word))));
}
function notice(entry) {
  const company = bySlug[entry.slug], link = "#/c/" + entry.slug + "/s/" + entry.life;
  return h("article.notice", h("h3", h("a", { href: link }, company.name)),
    entry.before ? h("p.said", marked(entry.before, entry.after)) : h("p.said" + (entry.kind === "gone" ? ".lost" : ""), quote(entry.text)),
    strip(FIRST, LAST, [[entry.born, entry.last]], entry.kind === "gone"),
    h("p.when", entry.kind === "gone" ? "Said from " + entry.born + " to " + entry.last + ". Not since." : entry.kind === "could" ? "Reworded in the report of " + entry.changed + "." : "In the report of " + entry.born + "."),
    entry.note && h("p.note", entry.note));
}
function homePage() {
  const starred = (memory.get("stars") || []).filter((slug) => bySlug[slug]);
  const column = (kind, title, words, more) => h("section", h("h2", title), h("p.lead", words), notices.filter((entry) => entry.kind === kind).map(notice), more);
  show("", h("section.hero", h("div", h("h1", "Once a year, big companies rewrite what they say about themselves."),
      h("p.pitch", "By law they must tell what they do and what could go wrong. Hardly anybody reads it, so nobody notices when a sentence quietly disappears. This register does: it has followed every sentence of " + catalogue.length + " companies through " + number(REPORTS) + " yearly reports, from the year it was first said to the year it was gone."),
      searchForm()), engraving(3)),
    starred.length > 0 && h("section", h("h2", "Your companies"), h("ul.directory", starred.map((slug) => directoryEntry(bySlug[slug])))),
    h("div.notices", column("gone", "No longer said", "Sentences that stood for years and then did not."),
      column("could", "From could to did", "A danger that might happen one day, and the year the wording changed.", h("p", h("a", { href: "#/could" }, "All of these, company by company"))),
      column("first", "First said", "Words that came early, and words that came with a shock.")),
    h("p.row", h("a.big", { href: "#/companies" }, "Choose a company"), h("span", "Ten are open to everybody.")));
}

// ---------- companies

function directoryEntry(entry) {
  const [last, , , , gone] = entry.per.at(-1);
  return h("li", h("a", { href: "#/c/" + entry.slug }, entry.name), h("span.years", entry.per[0][0] + "-" + last), h("span.what", entry.end ? entry.end : plural(gone, "sentence") + " gone in the last report"), entry.free && h("span.free", "open"));
}
function companiesPage() {
  const list = h("div"), field = h("input", { type: "search", id: "find", placeholder: "name", autocomplete: "off" });
  const draw = () => {
    const wanted = catalogue.filter((entry) => entry.name.toLowerCase().includes(field.value.trim().toLowerCase()));
    list.replaceChildren(...(wanted.length ? [["Open to everybody", wanted.filter((entry) => entry.free)], ["Came to an end", wanted.filter((entry) => entry.end && !entry.free)], ...Object.entries(TRADES).map(([trade, title]) => [title, wanted.filter((entry) => entry.trade === trade && !entry.free && !entry.end)])]
      .filter(([, entries]) => entries.length).map(([title, entries]) => h("section", h("h2", title), h("ul.directory", entries.map(directoryEntry)))) : [h("p", "No company of that name is in the register. It holds " + catalogue.length + " American companies.")]));
  };
  field.addEventListener("input", draw); draw();
  show("Companies", h("h1", "Companies"), h("p.pitch", "Every register shows the last report coloured by the age of its sentences, and what came and went in each year. The search on the first page covers all of them; to open a company that is not marked open you need a ", h("a", { href: "#/ticket" }, "ticket"), "."),
    h("form.row", { onsubmit: (event) => event.preventDefault() }, h("label", { htmlFor: "find" }, "Find"), field), list);
}

const opened = new Map();
async function register(slug) {
  if (!opened.has(slug)) opened.set(slug, story.open(await ask("api/company/" + slug, { ticket: ticketCode })));
  return opened.get(slug);
}
function closedPage(entry) {
  const [last, , fresh, other, gone] = entry.per.at(-1);
  show(entry.name, head(entry), h("section.gate", h("h2", "A ticket, please"), h("p", "The report of " + last + " has " + plural(fresh, "new sentence") + ", " + number(other) + " reworded and " + number(gone) + " that are gone. To read them you need a ticket."),
    entry.could > 0 && h("p", plural(entry.could, "time") + ' in all these years a "could" or "may" turned into a "has" or "have".'), h("p.row", h("a.big", { href: "#/ticket" }, "See what a ticket costs"), h("a", { href: "#/companies" }, "Companies open to everybody"))),
    yearsChart(entry, null));
}
function head(entry) {
  const starred = () => (memory.get("stars") || []).includes(entry.slug);
  const star = h("button.quiet", { type: "button", onclick: () => { const all = memory.get("stars") || []; memory.set("stars", starred() ? all.filter((slug) => slug !== entry.slug) : [...all, entry.slug]); star.textContent = label(); } });
  const label = () => starred() ? "On your first page. Take it off" : "Keep on my first page";
  star.textContent = label();
  return h("header.certificate", engraving(seedOf(entry.slug), 1200, 70), h("div", h("h1", entry.name), h("p", plural(entry.per.length, "yearly report") + ", filed from " + entry.per[0][0] + " to " + entry.per.at(-1)[0] + "." + (entry.end ? " " + entry.end + "." : "")), star));
}

/** New sentences go up, lost ones down; a year is a button. */
function yearsChart(entry, chosen, choose) {
  const per = entry.per, top = Math.max(1, ...per.slice(1).flatMap(([, , fresh, , gone]) => [fresh, gone])), wide = 1000, step = wide / per.length, high = 90;
  const drawing = svg("svg", { class: "years", viewBox: "0 0 " + wide + " " + (high * 2 + 2), preserveAspectRatio: "none", role: "img", "aria-label": "New and lost sentences in each yearly report; the same numbers are in the table below" });
  per.forEach(([year, total, fresh, other, gone], at) => {
    const x = at * step, bar = Math.max(4, step - 4);
    if (year === chosen) drawing.append(svg("rect", { class: "chosen", x, y: 0, width: step, height: high * 2 + 2 }));
    if (at) drawing.append(svg("rect", { class: "fresh", x: x + 2, y: high - fresh / top * high, width: bar, height: fresh / top * high }), svg("rect", { class: "gone", x: x + 2, y: high + 2, width: bar, height: gone / top * high }));
    drawing.append(svg("rect", { class: "hit" + (choose ? " can" : ""), x, y: 0, width: step, height: high * 2 + 2, onmouseenter: (event) => showTip(event, at ? year + ": " + number(fresh) + " new, " + number(other) + " reworded, " + number(gone) + " gone, of " + number(total) : year + ": the first report here, " + plural(total, "sentence")), onmouseleave: hideTip, onclick: () => choose?.(year) }));
  });
  const labels = h("div.axis", { ariaHidden: "true" }, h("span", String(per[0][0])), h("span", String(per[Math.floor(per.length / 2)][0])), h("span", String(per.at(-1)[0])));
  return h("figure.chart", h("figcaption", h("span.key.fresh", "new sentences"), h("span.key.gone", "sentences gone")), drawing, labels,
    h("details", h("summary", "As a table"), h("div.scroll", h("table.plain", h("thead", h("tr", ["Report of", "Sentences", "New", "Reworded", "Gone"].map((name) => h("th", { scope: "col" }, name)))), h("tbody", per.map((line, at) => h("tr", line.map((value, i) => h(i ? "td" : "th", i > 1 && !at ? "" : i ? number(value) : String(value))))))))));
}

const VIEWS = { age: "The report, by age", gone: "No longer said", other: "Reworded", fresh: "New", could: "From could to did", never: "So far, so good", long: "Said longest" };
const AGES = [[0, "new"], [1, "1 to 4 years"], [5, "5 to 9"], [10, "10 to 19"], [20, "20 and more"]];
const ageClass = (age) => "age" + AGES.findLastIndex(([from]) => age >= from);

async function companyPage(slug, wanted, view) {
  const entry = bySlug[slug];
  if (!entry) return show("Not found", h("h1", "This company is not in the register"), h("p", h("a", { href: "#/companies" }, "All companies")));
  let pack;
  try { pack = await register(slug); } catch (error) { return error.status === 402 || error.status === 404 ? closedPage(entry) : problem(entry.name, error); }
  if (!(view in VIEWS)) view = "age";
  const at = wanted === "all" ? null : Math.max(0, wanted ? pack.reports.findIndex((report) => report.year === +wanted) : pack.end);
  const now = at === null ? "all" : pack.reports[at].year, go = (year, look) => "#/c/" + slug + "/" + year + "/" + look;
  const stay = (year, look) => { const y = scrollY; keep = y; location.hash = go(year, look); };
  const oldest = story.longest(pack, pack.end)[0], lost = story.gone(pack, null)[0];
  const years = h("select", { id: "year", onchange: () => stay(years.value, view) }, h("option", { value: "all" }, "all years"), [...pack.reports].reverse().map((report) => h("option", { value: report.year }, String(report.year))));
  years.value = String(now);
  show(entry.name, head(entry),
    h("dl.facts", h("div", h("dt", "of the last report has been said for ten years or more"), h("dd", entry.old + "%")),
      oldest && h("div", h("dt", "the oldest sentence still said is from"), h("dd", h("a", { href: "#/c/" + slug + "/s/" + oldest.id }, String(story.year(pack, oldest.born))))),
      lost && h("div", h("dt", "years was the longest life of a sentence that is gone"), h("dd", h("a", { href: "#/c/" + slug + "/s/" + lost.id }, String(story.span(pack, lost)))))),
    yearsChart(entry, at === null ? null : now, (year) => stay(year, view)),
    h("div.controls", h("p", h("label", { htmlFor: "year" }, "Report of "), years), h("nav.tabs", { ariaLabel: "Views" }, Object.entries(VIEWS).map(([name, title]) => h("a", { href: go(name === "age" || name === "other" || name === "fresh" ? (now === "all" ? pack.reports[pack.end].year : now) : now, name), "aria-current": view === name ? "page" : undefined, onclick: () => { keep = scrollY; } }, title)))),
    h("section.view", drawView(pack, entry, view, at)),
    pack.left_out.length > 0 && h("p.small", "Not used: the report" + (pack.left_out.length > 1 ? "s" : "") + " of " + pack.left_out.join(", ") + ", because the text was mostly in a printed report that is not part of the source."));
}

function sentenceLine(pack, life, words) {
  const wasSaid = story.year(pack, life.born) + (life.last === life.born ? "" : "-" + story.year(pack, life.last));
  return h("li", h("a.said", { href: "#/c/" + pack.slug + "/s/" + life.id }, words || story.text(pack, life)), h("span.when", wasSaid + ", " + plural(story.span(pack, life), "year") + (life.last === pack.end ? ", still said" : "")), strip(story.year(pack, 0), story.year(pack, pack.end), [[story.year(pack, life.born), story.year(pack, life.last)]], life.last < pack.end));
}
/** A long list is shown in portions and can be sieved by a word. */
function longList(items, line, textOf) {
  let upTo = 40;
  const list = h("ol.sentences"), more = h("button", { type: "button", onclick: () => { upTo += 100; draw(); } }), sieve = h("input", { type: "search", id: "sieve", autocomplete: "off" }), count = h("span", { role: "status" });
  const draw = () => {
    const wanted = sieve.value.trim().toLowerCase(), left = wanted ? items.filter((item) => textOf(item).toLowerCase().includes(wanted)) : items;
    list.replaceChildren(...left.slice(0, upTo).map(line)); more.hidden = left.length <= upTo; more.textContent = "Show more of the " + number(left.length); count.textContent = plural(left.length, "sentence");
  };
  sieve.addEventListener("input", () => { upTo = 40; draw(); }); draw();
  return [items.length > 12 && h("p.row", h("label", { htmlFor: "sieve" }, "Only with the word"), sieve, count), list, more];
}
function drawView(pack, entry, view, at) {
  const said = (life) => story.text(pack, life), when = at === null ? "at any time since " + story.year(pack, 0) : "in the report of " + story.year(pack, at);
  const nothing = (words) => h("p", words);
  const first = at === 0 && ["gone", "other", "fresh"].includes(view);
  if (first) return nothing("This is the first report here, so there is nothing to compare it with. Choose a later year.");
  if (view === "age") {
    const report = pack.reports[at ?? pack.end], where = at ?? pack.end;
    const body = h("div.report"), order = pack.order[where];
    let upTo = 150;
    const more = h("button", { type: "button", onclick: () => { upTo += 400; draw(); } });
    const draw = () => {
      body.replaceChildren(...order.slice(0, upTo).map((wording) => { const life = pack.lifeOf[wording], old = story.age(pack, life, where), ends = life.last === where && where < pack.end;
        return h("a." + ageClass(old) + (ends ? ".last" : ""), { href: "#/c/" + pack.slug + "/s/" + life.id }, h("span.since", String(story.year(pack, life.born))), h("span", pack.texts[wording]), ends && h("span.bye", "said here for the last time")); }));
      more.hidden = order.length <= upTo; more.textContent = "Read on, " + number(order.length - upTo) + " sentences are left";
    };
    draw();
    const parts = AGES.map(([from], i) => order.filter((wording) => ageClass(story.age(pack, pack.lifeOf[wording], where)) === "age" + i).length);
    const bar = h("div.agebar", { role: "img", ariaLabel: AGES.map(([, name], i) => name + ": " + parts[i]).join(", ") }, parts.map((part, i) => { const piece = h("span.age" + i); piece.style.flexGrow = part; return part > 0 && piece; }));
    return [h("h2", "The report of " + report.year + ", coloured by age"), h("p", "In the margin stands the year in which each sentence was first said. Tables, titles and the accounts are left out. ", h("a", { href: report.url, rel: "noreferrer" }, "The original at sec.gov"), ", filed on " + report.date + "."),
      bar, h("ul.legend", AGES.map(([, name], i) => h("li", h("span.age" + i), name + " (" + Math.round(100 * parts[i] / order.length) + "%)"))), body, more];
  }
  if (view === "gone") { const list = story.gone(pack, at); return [h("h2", "No longer said " + when), h("p", "Those said longest come first. Each was compared with the whole later report, notes to the accounts too, before it was called gone."), list.length ? longList(list, (life) => sentenceLine(pack, life), said) : nothing("Nothing went missing.")]; }
  if (view === "fresh") { const list = story.fresh(pack, at); return [h("h2", "Said for the first time " + when), list.length ? longList(list, (life) => sentenceLine(pack, life), said) : nothing("Nothing new.")]; }
  if (view === "long") return [h("h2", "Said longest"), longList(story.longest(pack, at), (life) => sentenceLine(pack, life), said)];
  if (view === "other") { const list = story.reworded(pack, at); return [h("h2", "Reworded " + when), h("p", h("del", "Struck out"), " is what went, ", h("ins", "underlined"), " is what came. Sentences with new figures only are not listed."), list.length ? longList(list, ({ life, before, after }) => sentenceLine(pack, life, marked(pack.texts[before], pack.texts[after])), ({ before, after }) => pack.texts[before] + " " + pack.texts[after]) : nothing("No sentence was reworded.")]; }
  if (view === "never") { const list = story.soFar(pack, at); return [h("h2", "So far, so good, " + when), h("p", '"We have never had a strike." "To date we have not suffered a loss." Sentences like these stand until the day they no longer can, or until a lawyer finds them unwise. Those that are gone come first.'), list.length ? longList(list, (life) => sentenceLine(pack, life), said) : nothing("None here.")]; }
  const list = pack.could.filter(([, , after]) => at === null || pack.saidIn[after][0] === at);
  return [h("h2", "From could to did, " + when), h("p", 'A plain rule finds these: a "may", "might" or "could" went and a "has" or "have" with a deed came. It does not know what happened. Read both wordings and judge for yourself.'),
    list.length ? h("ol.sentences", list.map(([life, before, after]) => { const line = sentenceLine(pack, pack.lives[life], marked(pack.texts[before], pack.texts[after])); line.querySelector(".when").textContent = "changed in the report of " + story.year(pack, pack.saidIn[after][0]); return line; })) : nothing("None here." + (at === null ? "" : " Choose “all years” above."))];
}

// ---------- one sentence

async function sentencePage(slug, id) {
  const entry = bySlug[slug];
  let pack;
  try { pack = await register(slug); } catch (error) { return entry && error.status === 402 ? closedPage(entry) : problem("The sentence", error); }
  const life = pack.lives[+id];
  if (!life) return show("Not found", h("h1", "There is no such sentence"), h("p", h("a", { href: "#/c/" + slug }, "The register of " + entry.name)));
  const from = story.year(pack, 0), to = story.year(pack, pack.end), dead = life.last < pack.end, born = story.year(pack, life.born), last = story.year(pack, life.last);
  const steps = [], late = Math.min(...life.wordings.map((wording) => pack.saidIn[wording][0])) > life.born;
  life.wordings.slice().sort((a, b) => pack.saidIn[a][0] - pack.saidIn[b][0]).forEach((wording, i, all) => {
    const before = all[i - 1], same = before !== undefined && story.words(pack.texts[before]) === story.words(pack.texts[wording]);
    const said = story.spans(pack, [wording]).map(([a, b]) => a === b ? String(a) : a + "-" + b).join(", "), report = pack.reports[pack.saidIn[wording][0]];
    steps.push(h("li", h("p.when", h("strong", said), same ? " only the figures are new" : i ? " reworded" : late ? " as a sentence of its own for the first time" : " as first said", ". ", h("a", { href: report.url, rel: "noreferrer" }, "Report filed on " + report.date)), h("p.said", same || !i ? pack.texts[wording] : marked(pack.texts[before], pack.texts[wording]))));
  });
  const place = pack.saidIn[life.wordings.at(-1)].at(-1), order = pack.order[place], here = order.indexOf(life.wordings.at(-1));
  const near = (offset) => order[here + offset] === undefined ? null : h("p", h("a", { href: "#/c/" + slug + "/s/" + pack.lifeOf[order[here + offset]].id }, pack.texts[order[here + offset]]));
  const copy = h("button", { type: "button", onclick: async () => { const report = pack.reports[place]; try { await navigator.clipboard.writeText('"' + story.text(pack, life) + '" ' + entry.name + ", yearly report (Form 10-K) filed on " + report.date + ", " + report.url); copy.textContent = "Copied"; } catch { copy.textContent = "Your browser does not allow it. Mark the text by hand."; } } }, "Copy with its source");
  show(entry.name, h("p.back", h("a", { href: "#/c/" + slug }, entry.name)),
    h("h1.sentence", quote(story.text(pack, life), 700)), strip(from, to, [[born, last]], dead), h("div.axis", { ariaHidden: "true" }, h("span", String(from)), h("span", String(to))),
    h("p.pitch", dead ? "Said from " + born + " to " + last + ", " + plural(story.span(pack, life), "year") + ". The report of " + story.year(pack, life.last + 1) + " does not have it." : born === from ? "Said since the oldest report here, " + born + ", and still in the last one." : "First said in " + born + ", and still in the last report."),
    (life.kept || late) && h("p.small", "In some years its words stood inside another sentence or in the notes to the accounts. Those years are counted as said."),
    h("p.row", copy, dead && h("a", { href: "#/c/" + slug + "/" + story.year(pack, life.last + 1) + "/gone" }, "What else went missing that year")),
    h("h2", life.wordings.length > 1 ? "Its " + life.wordings.length + " wordings" : "Its one wording"), h("ol.steps", steps),
    h("h2", "Where it stood in " + story.year(pack, place)), h("div.near", near(-2), near(-1), h("p.it", pack.texts[life.wordings.at(-1)]), near(1), near(2)));
}

// ---------- a word in all companies

async function wordPage(phrase) {
  show(phrase, h("h1", "“" + phrase + "”"), searchForm(phrase), h("p", { role: "status" }, "Looking through " + number(REPORTS) + " reports ..."));
  let found;
  try { found = await ask("api/search?q=" + encodeURIComponent(phrase)); } catch (error) { return problem(phrase, error); }
  if (location.hash !== "#/word/" + encodeURIComponent(phrase)) return;
  if (found.common) return show(phrase, h("h1", "“" + phrase + "”"), searchForm(phrase), h("p", "Almost every company says that all the time. Try a rarer word, or two together."));
  const rows = Object.entries(found.companies).map(([slug, hit]) => {
    const entry = bySlug[slug], counts = Object.fromEntries(Object.entries(hit.counts).map(([at, count]) => [entry.per[at][0], count]));
    return { entry, hit, counts, from: entry.per[hit.first.at][0], to: entry.per[hit.last.at][0], always: hit.first.at === 0, stopped: hit.last.at < entry.per.length - 1 };
  }).sort((a, b) => a.from - b.from || b.to - a.to || a.entry.name.localeCompare(b.entry.name));
  if (!rows.length) return show(phrase, h("h1", "“" + phrase + "”"), searchForm(phrase), h("p", "None of the " + catalogue.length + " companies has ever said that in its yearly report. Try fewer words."));
  const stopped = rows.filter((row) => row.stopped && !row.entry.end), names = (list) => list.slice(0, 3).map((row) => row.entry.name).join(", ") + (list.length > 3 ? " and " + (list.length - 3) + " more" : "");
  const perYear = YEARS.map((year) => rows.filter((row) => row.counts[year]).length), most = Math.max(...perYear);
  const table = h("table.grid", h("thead", h("tr", h("th", { scope: "col" }, "Companies that say it"), h("td.bars", { colSpan: YEARS.length }, svg("svg", { viewBox: "0 0 " + YEARS.length * 10 + " 40", preserveAspectRatio: "none", role: "img", "aria-label": YEARS.map((year, i) => year + ": " + perYear[i]).join(", ") }, perYear.map((count, i) => [svg("rect", { x: i * 10 + 1, y: 40 - count / most * 40, width: 8, height: count / most * 40 }), svg("rect", { class: "hit", x: i * 10, y: 0, width: 10, height: 40, onmouseenter: (event) => showTip(event, YEARS[i] + ": " + plural(count, "company", "companies")), onmouseleave: hideTip })]).flat())), h("td")),
    h("tr.scale", h("th"), YEARS.map((year) => h("td" + (year > LAST - 4 ? ".late" : ""), year % 5 === 0 ? h("span", String(year)) : "")), h("td"))));
  for (const row of rows) {
    const has = new Set(row.entry.per.map(([year]) => year)), detail = h("tr.detail", { hidden: true });
    const button = h("button.name", { type: "button", ariaExpanded: "false", onclick: () => { const closed = detail.hidden; if (closed && !detail.childNodes.length) detail.append(h("td", { colSpan: YEARS.length + 2 }, ends(row, phrase))); detail.hidden = !closed; button.ariaExpanded = String(closed); } }, row.entry.name);
    const line = h("tr", { onclick: (event) => { if (event.target !== button) button.click(); } }, h("th", { scope: "row" }, button), YEARS.map((year) => { const count = row.counts[year] || 0; return h("td." + (count ? "n" + Math.min(4, Math.ceil(Math.log2(count + 1))) : has.has(year) ? "silent" : "none"), { onmouseenter: (event) => showTip(event, row.entry.name + ", " + year + ": " + (count ? plural(count, "sentence") : has.has(year) ? "not said" : "no report")), onmouseleave: hideTip }); }), h("td.span", row.from + (row.to !== row.from ? "-" + row.to : "")));
    table.append(line, detail);
  }
  show(phrase, h("h1", "“" + phrase + "”"), h("p.pitch", opening(rows), rows.length + " of " + catalogue.length + " companies have said it.", stopped.length ? " No longer: " + names(stopped) + "." : ""),
    h("blockquote", h("p.said", h("a", { href: "#/c/" + rows[0].entry.slug + "/s/" + rows[0].hit.first.life }, pickOut(rows[0].hit.first.text, phrase))), h("p.when", rows[0].entry.name + ", report of " + rows[0].from)),
    h("div.scroll", table), h("ul.legend", h("li", h("span.n1"), "said once"), h("li", h("span.n4"), "said often"), h("li", h("span.silent"), "not said"), h("li", h("span.none"), "no report here")),
    h("p.small", "Press a company for its first and its last sentence. A row that begins with its first report may be older than this register. Tables and accounts are not searched, so somebody may have said it a little earlier there. Other forms of the word count too."), searchForm());
}
/** Who was first; a company whose oldest report has the word may have said it long before. */
function opening(rows) {
  const names = (list) => list.slice(0, 3).map((row) => row.entry.name).join(", ") + (list.length > 3 ? " and " + (list.length - 3) + " more" : "");
  const old = rows.filter((row) => row.always), later = rows.filter((row) => !row.always), first = later.filter((row) => row.from === later[0].from);
  const taken = later.length ? "First to take it up" + (old.length ? " after that" : "") + ": " + names(first) + ", in " + later[0].from + ". " : "";
  return (old.length && (!later.length || old[0].from <= later[0].from) ? "Already in the oldest report here: " + names(old) + ". " + taken : taken.replace(" after that", ""));
}
function ends({ entry, hit, always, stopped }, phrase) {
  const side = (title, end) => h("div", h("p.when", title + " " + entry.per[end.at][0]), h("p.said", h("a", { href: "#/c/" + entry.slug + "/s/" + end.life }, pickOut(end.text, phrase))));
  const once = hit.first.life === hit.last.life && hit.first.text === hit.last.text;
  return h("div.ends", side(always ? "In its oldest report here," : "First said in", hit.first), !once && side(stopped ? "Last said in" : "In its newest report,", hit.last));
}

// ---------- from could to did

function couldPage() {
  const rows = catalogue.filter((entry) => entry.could).sort((a, b) => b.could - a.could), most = rows[0].could;
  show("From could to did", h("h1", "From could to did"), h("p.pitch", "A report warns that something could happen. One year the sentence says that it has. These are the times a company changed its wording that way."),
    h("div.notices.two", notices.filter((entry) => entry.kind === "could").map(notice)),
    h("h2", "Company by company"), h("p", "Counted by a plain rule, so read the sentences before you make anything of a number. Long reports have more of everything."),
    h("ul.counts", rows.map((entry) => { const bar = h("span.bar"); bar.style.width = entry.could / most * 100 + "%"; return h("li", h("a", { href: "#/c/" + entry.slug + "/all/could" }, entry.name), h("span.track", bar), h("span", number(entry.could)), entry.free && h("span.free", "open")); })));
}

// ---------- the ticket

async function ticketPage() {
  let desk;
  try { desk = await ask("api/desk"); } catch (error) { return problem("The ticket", error); }
  const intro = [h("h1", "The ticket"), h("p.pitch", "A year costs " + desk.price + " Monero, an example price. Any other amount, small or large, buys its share."),
    h("ul.plain", h("li", "All " + catalogue.length + " registers, with every sentence of every year."), h("li", "No name, no e-mail, no account."), h("li", "What you can do without one: search every company for a word, read the first and the last sentence that has it, and open ten companies whole."))];
  const message = h("p.problem", { role: "alert" });
  if (!desk.open) { show("Ticket", ...intro, h("p", { role: "status" }, "The desk is not open. After a start it takes about half a minute; if the register was started with --no-money it stays closed.")); timer = setTimeout(() => location.hash === "#/ticket" && ticketPage(), 4000); return; }
  if (!ticketCode) {
    const typed = h("input", { id: "code", autocomplete: "off", spellcheck: false, size: 26 });
    return show("Ticket", ...intro, h("p.small", PRACTICE), h("p", h("button.big", { type: "button", onclick: async () => { try { ticketCode = (await ask("api/ticket", { body: {} })).code; memory.set("ticket", ticketCode); ticketPage(); } catch (error) { message.textContent = error.message; } } }, "Get a ticket")),
      h("form.row", { onsubmit: async (event) => { event.preventDefault(); try { await ask("api/ticket", { ticket: typed.value.trim() || "-" }); ticketCode = typed.value.trim(); memory.set("ticket", ticketCode); ticketPage(); } catch (error) { message.textContent = error.message; } } }, h("label", { htmlFor: "code" }, "I have one already, its number is"), typed, h("button", { type: "submit" }, "Use it")), message);
  }
  let ticket;
  try { ticket = await ask("api/ticket", { ticket: ticketCode }); } catch (error) {
    if (error.status !== 404) return problem("The ticket", error);
    return show("Ticket", ...intro, h("p.problem", "The ticket kept in this browser is not known here: " + ticketCode), h("p", h("button", { type: "button", onclick: () => { ticketCode = null; memory.set("ticket", null); ticketPage(); } }, "Put it away")));
  }
  if (location.hash !== "#/ticket") return;
  const until = new Date(ticket.until * 1000).toLocaleString("en-GB", { day: "numeric", month: "long", year: "numeric", ...(ticket.until * 1000 - Date.now() < 3 * 86400000 ? { hour: "2-digit", minute: "2-digit" } : {}) });
  const state = +ticket.arriving ? "Your coins are on their way: " + ticket.arriving + ". They count with the next block, usually within a few minutes; here it takes seconds." : ticket.valid ? "Valid until " + until + "." : +ticket.paid ? "This ticket ran out on " + until + ". Pay again to go on with it." : "Nothing paid yet.";
  const amount = h("input", { id: "amount", value: desk.price, inputMode: "decimal", size: 8 });
  const pay = h("button.big", { type: "submit" }, "Pay with practice coins");
  show("Ticket", h("h1", "Your ticket"), h("section.ticket", engraving(7, 1200, 60), h("p.code", ticketCode), h("p.state", { role: "status" }, state), +ticket.held > 0 && h("p", ticket.held + " more has arrived, but its sender locked it until later. It counts from the day it opens."), h("p.small", "Write this number down. It is the only key: whoever has it can use the ticket, and nobody can find it for you.")),
    ticket.valid && h("p.row", h("a.big", { href: "#/companies" }, "To the companies")),
    h("h2", ticket.valid ? "Add more time" : "Pay"), h("form.row", { onsubmit: async (event) => { event.preventDefault(); pay.disabled = true; try { await ask("api/practice/pay", { body: { amount: amount.value.replace(",", ".") }, ticket: ticketCode }); ticketPage(); } catch (error) { message.textContent = error.message; pay.disabled = false; } } }, h("label", { htmlFor: "amount" }, "Amount"), amount, pay), message, h("p.small", PRACTICE + " The button pays from a practice purse on this computer."),
    h("p", "With real coins you would send them from your own wallet to this address, any amount, at any time. It belongs to this ticket for good, so late money still counts."),
    h("div.till", h("img", { alt: "The address as a square code", width: 190, height: 190, src: "data:image/svg+xml," + encodeURIComponent(ticket.square) }), h("p.address", ticket.address)),
    h("details", h("summary", "What is Monero, and why do you ask for it?"), h("p", "Monero is money on the internet that works like coins in a hand: it goes from one person to another without a bank, and nobody looking on can see who paid whom or how much. You keep it in a wallet, a small program on your phone or computer."), h("p", "Which company somebody reads about is telling: the employer they worry about, the shares they hold. A card would put a name beside it. This register knows a ticket number and what was paid for it. Whoever runs it could still see which companies a ticket opens and which words are looked up; it does not write that down.")),
    h("p", h("button.quiet", { type: "button", onclick: () => { if (confirm("Put this ticket away? Without its number you cannot use it again.")) { ticketCode = null; memory.set("ticket", null); opened.clear(); ticketPage(); } } }, "Put this ticket away on this computer")));
  timer = setTimeout(async function watch() {
    const now = await ask("api/ticket", { ticket: ticketCode || "-" }).catch(() => null);
    if (location.hash !== "#/ticket") return;
    if (now && (now.arriving !== ticket.arriving || now.paid !== ticket.paid)) ticketPage(); else timer = setTimeout(watch, 3000);
  }, 2000);
}

// ---------- how it works

function aboutPage() {
  show("How it works", h("h1", "How it works"),
    h("h2", "What is read"), h("p", "Nearly every American company with shares on a stock exchange must file a yearly report, called Form 10-K. It says in words what the company does, what could go wrong, who sues it and how the year went. This register reads those parts. It leaves out tables, titles, the accounts and their notes. A year here is the year in which a report was filed, so the report of 2009 mostly tells about 2008."),
    h("h2", "How a sentence is followed"), h("p", "A sentence that stands word for word in the next report goes on living. New figures do not end it. If it is not there, the most similar sentence of the new report is looked for: when most of the words are the same, rare ones counting more, it was reworded. A sentence is called gone only when most of its words, in their order, are not found anywhere in the next report, notes included."),
    h("p", "This is done by a program and it errs. It can miss a sentence that was completely rewritten and call it gone and new. It can join two that only sound alike. A page break or a table can cut one in half. Before you rely on something, follow the link to the original."),
    h("h2", "What it does not say"), h("p", "Why a sentence went. A lawyer may have tidied up, the business may have been sold, a rule may have changed, a danger may be over. A missing sentence is a question, not an answer. Nothing here is advice to buy or sell anything."),
    h("p", "This register accuses nobody. The people who made it have no training in law or finance, a program did the comparing, and it may be wrong about any sentence. Only the original reports count, and nobody here is liable for what you do because of this page."),
    h("h2", "Sources"), h("ul.plain", h("li", "The reports: filed by the companies with the US Securities and Exchange Commission, which makes them public. Every sentence links to its original there."), h("li", "Their text: ", h("a", { href: "https://huggingface.co/datasets/alea-institute/kl3m-data-edgar-10-k", rel: "noreferrer" }, "KL3M Data, SEC EDGAR Form 10-K Filings, version 1.2"), ", by the ALEA Institute, licence CC BY 4.0, with reports up to September 2026. Changed here: cut into sentences and compared."), h("li", "Type: Newsreader and Archivo Narrow, SIL Open Font License.")),
    h("h2", "Has this been done before?"), h("p", "Professionals have tools that compare a report with the one of the year before, and scholars showed that such changes matter (Cohen, Malloy and Nguyen, “Lazy Prices”, 2020). What we have not found elsewhere is the whole life of each sentence over thirty years, and the same question put to all companies at once."),
    h("h2", "What this register can see"), h("p", "The word you look for and the company you open reach its computer, as on any website. It does not write them down. Your list of companies stays in this browser."));
}

// ---------- which page

let keep = null;
async function route() {
  const [name = "", ...rest] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent), y = keep;
  keep = null;
  if (name === "main") return;
  if (name === "c" && rest[1] === "s") await sentencePage(rest[0], rest[2]);
  else if (name === "c") await companyPage(rest[0], rest[1], rest[2]);
  else if (name === "word" && rest[0]) await wordPage(rest.join("/"));
  else await (({ companies: companiesPage, could: couldPage, ticket: ticketPage, about: aboutPage })[name] || homePage)();
  document.querySelectorAll("header nav a").forEach((link) => link.getAttribute("href") === "#/" + name ? link.setAttribute("aria-current", "page") : link.removeAttribute("aria-current"));
  scrollTo(0, y ?? 0);
}
addEventListener("hashchange", route);
route();
