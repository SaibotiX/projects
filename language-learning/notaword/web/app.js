import { poems as worked, translators } from "./poems.js";
import { signs, more } from "./data.js";
import { readOld, broughtAlong, allSigns, dictionary, known, share, nextPoem, empty, checked, pack, unpack, epub } from "./core.js";

const all = [...worked, ...more];
const byId = id => all.find(p => p.id === id);
const KEY = "notaword";
const main = document.getElementById("main");
const dropped = "(left out)";

// ---------- what the reader has done; it lives only in this browser ----------
let state = load();
function load() {
  try { return cleaned(JSON.parse(localStorage.getItem(KEY))); } catch { return cleaned(null); }
}
function cleaned(raw) {
  const out = { name: typeof raw?.name === "string" ? raw.name.slice(0, 40) : "", poems: {}, friends: {} };
  for (const poem of all) {
    const mine = checked(raw?.poems?.[poem.id], poem);
    if (mine) out.poems[poem.id] = { ...mine, done: !!raw.poems[poem.id].done, at: Number(raw.poems[poem.id].at) || 0 };
    const friend = checked(raw?.friends?.[poem.id], poem);
    if (friend) out.friends[poem.id] = { ...friend, name: String(raw.friends[poem.id].name || "").slice(0, 40) };
  }
  return out;
}
let warned = false;
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)); }
  catch { if (!warned) say("This browser does not let the page keep anything. Your work is lost when you close it."); warned = true; }
}
const mineOf = poem => state.poems[poem.id] || empty(poem);
function touch(poem) { return state.poems[poem.id] ||= { ...empty(poem), done: false, at: Date.now() }; }

// ---------- small helpers ----------
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(9)) if (kid != null && kid !== false) el.append(kid);
  return el;
}
let sayTimer;
function say(text) {
  const box = document.getElementById("say");
  box.textContent = text; box.className = "on";
  clearTimeout(sayTimer); sayTimer = setTimeout(() => { box.className = ""; box.textContent = ""; }, 6000);
}
const zh = (text, cls) => h("span", { lang: "zh-Hant", class: "zh " + (cls || "") }, text);
const plural = (n, one, many) => n + " " + (n === 1 ? one : many);
function download(name, data, type) {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const a = h("a", { href: url, download: name }); document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

// ---------- the rubbing: a poem as it stands on the stone, columns from right to left ----------
function rubbing(poem, met, big) {
  return h("div", { class: "rubbing" + (big ? " big" : "") + (poem.lines[0].length > 5 ? " seven" : ""), "aria-hidden": "true" },
    poem.lines.map(line => h("div", { class: "column", lang: "zh-Hant" }, [...line].map(s => h("i", { class: met[s] ? "met" : "" }, s)))));
}

// ---------- one line at the desk: signs, meanings, open questions, the reader's line ----------
function lineBlock(poem, number, open, changed, onward) {
  const size = poem.lines[0].length, first = number * size, row = [...poem.lines[number]];
  const box = h("section", { class: "line", "aria-label": "Line " + (number + 1) });
  let active = open;

  const draw = focus => {
    const mine = mineOf(poem), met = dictionary(state, all);
    const strip = h("div", { class: "strip" + (size > 5 ? " seven" : "") }, row.map((sign, i) => {
      const word = mine.words[first + i];
      const before = word == null && met[sign] ? met[sign].at(-1).word : null;
      return h("button", { type: "button", class: "sign" + (active === i ? " active" : ""), "aria-expanded": String(active === i), "data-i": i,
        "aria-label": "Sign " + (i + 1) + ", " + signs[sign].p + (word != null ? ", your word: " + (word || dropped) : ""),
        onclick: () => { active = active === i ? -1 : i; draw('[data-i="' + i + '"]'); } },
        zh(sign), h("small", {}, signs[sign].p),
        h("b", { class: word == null ? (before ? "before" : "open") : word ? "" : "gone" }, word == null ? before || "?" : word || "left out"));
    }));
    const kids = [strip];
    if (active >= 0) kids.push(tray(row[active], active, mine, met));
    const filled = row.every((_, i) => mine.words[first + i] != null);
    if (filled || mine.lines[number]) kids.push(...writing(mine));
    box.replaceChildren(...kids);
    if (focus) box.querySelector(focus)?.focus();
  };

  const choose = (i, word) => {
    const mine = touch(poem);
    mine.words[first + i] = word; save();
    const next = row.findIndex((_, k) => mine.words[first + k] == null);
    active = next;
    draw(next >= 0 ? '[data-i="' + next + '"]' : 'textarea');
    changed?.();
  };

  const tray = (sign, i, mine, met) => {
    const info = signs[sign], now = mine.words[first + i], old = met[sign]?.at(-1).word;
    const own = h("input", { type: "text", maxlength: 60, "aria-label": "A word of your own", placeholder: "a word of your own", value: now && !info.s.includes(now) ? now : null });
    const earlier = (met[sign] || []).filter(m => m.poem !== poem.id);
    const pairs = Object.entries(poem.pairs || {}).filter(([p]) => p.includes(sign) && poem.lines[number].includes(p));
    return h("div", { class: "tray" },
      h("div", { class: "senses", role: "group", "aria-label": "Meanings" },
        (old && !now && !info.s.includes(old) ? [old, ...info.s] : info.s).map(s => h("button", { type: "button", class: now === s ? "on" : "", onclick: () => choose(i, s) }, s)),
        h("form", { onsubmit: e => { e.preventDefault(); const v = own.value.trim(); if (v) choose(i, v); else own.focus(); } }, own, h("button", { class: "quiet" }, "Use it")),
        h("button", { type: "button", class: "quiet", onclick: () => choose(i, "") }, "Leave this sign out")),
      info.n && h("p", {}, info.n),
      pairs.map(([p, sense]) => h("p", {}, zh(p), " together, in today's dictionary: ", sense)),
      info.u && h("p", { class: "faint" }, "Meanings from a general dictionary of signs, old and new uses mixed."),
      earlier.length > 0 && h("p", { class: "mine" }, "You have met it before: ", [...new Set(earlier.map(m => "“" + (m.word || "left out") + "” in " + byId(m.poem).means))].slice(-3).join("; ") + "."));
  };

  const writing = mine => {
    const asks = (poem.asks || []).map((a, k) => ({ ...a, k })).filter(a => a.line === number + 1);
    const area = h("textarea", { rows: 2, maxlength: 300, id: "l" + poem.id + number, placeholder: "Now say it in English, your way", oninput: e => { touch(poem).lines[number] = e.target.value.replace(/\n/g, " "); save(); changed?.(); } });
    area.value = mine.lines[number];
    const put = word => {
      const gap = area.value && !/\s$/.test(area.value) ? " " : "";
      area.value += gap + (area.value ? word : word.charAt(0).toUpperCase() + word.slice(1));
      touch(poem).lines[number] = area.value; save(); changed?.();
    };
    return [
      asks.length > 0 && h("div", { class: "asks" }, asks.map(a => h("fieldset", {}, h("legend", {}, a.ask), h("p", {}, a.why),
        h("div", { class: "options" }, a.options.map((o, n) => h("label", {}, h("input", { type: "radio", name: poem.id + a.k, checked: mine.asks[a.k] === n, onchange: () => { const m = touch(poem); for (let j = 0; j < a.k; j++) m.asks[j] ??= null; m.asks[a.k] = n; save(); changed?.(); } }), h("span", {}, o))))))),
      h("div", { class: "write" },
        h("label", { for: "l" + poem.id + number }, "Your line " + (number + 1)),
        h("div", { class: "crib" }, row.map((_, i) => mine.words[first + i]).filter(Boolean).map(w => h("button", { type: "button", title: "Put it into the line", onclick: () => put(w) }, w))),
        area,
        onward && h("button", { type: "button", class: "button plain", onclick: () => onward(number) }, number < 3 ? "Next line" : "To the end"))
    ].filter(Boolean);
  };
  box.openNext = () => {
    const next = row.findIndex((_, k) => mineOf(poem).words[first + k] == null);
    active = next; draw(next >= 0 ? '[data-i="' + next + '"]' : "textarea");
    box.scrollIntoView({ block: "start" });
  };
  draw();
  return box;
}

// ---------- pages ----------
function home() {
  const met = dictionary(state, all), started = Object.keys(state.poems).length > 0;
  if (started) return poemsPage();
  const poem = worked[0];
  const go = h("div", { class: "after" });
  const changed = () => {
    if (mineOf(poem).words.slice(0, 5).every(w => w != null)) go.replaceChildren(h("a", { class: "button", href: "#/p/night" }, "Go on to the other three lines"));
  };
  return h("div", { class: "home" },
    h("h1", {}, "You don't know a word of Chinese. Translate this."),
    h("p", { class: "lead" }, "It is the first line of one of the best-loved poems in China, about 1,300 years old. Touch a sign and choose what it should mean. No machine will tell you what the poem says: you decide, and afterwards you see what the old translators made of it."),
    lineBlock(poem, 0, 0, changed), go,
    h("blockquote", {}, h("p", {}, "Let me state at the outset that I know no Chinese."), h("footer", {}, "Amy Lowell, first sentence of her book of Chinese translations, 1921. A friend gave her the meaning of every sign. You are about to get the same.")),
    h("h2", {}, "Then there are 82 more"),
    h("p", {}, "Here they are, black as an ink rubbing from a stone. A sign turns white once you have given it a word, in any poem. The same signs come back again and again: mountain, moon, alone, return."),
    shelf(worked.slice(0, 8), met), h("p", {}, h("a", { href: "#/poems" }, "See all the poems")));
}

function shelf(list, met) {
  return h("ul", { class: "shelf" }, list.map(p => {
    const k = known(p, met), mine = state.poems[p.id];
    return h("li", {}, h("a", { href: "#/p/" + p.id },
      rubbing(p, met),
      h("strong", {}, p.means), h("span", {}, p.poet),
      mine?.done ? h("span", { class: "mine" }, mine.lines[0] || "Done") : h("span", { class: "faint" }, k.known ? k.known + " of " + k.of + " signs met" : k.of + " signs")));
  }));
}

function poemsPage() {
  const met = dictionary(state, all), next = nextPoem(state, worked, more, met);
  const sorted = [...more].sort((a, b) => share(b, met) - share(a, met));
  const half = all.length && state.poems[next?.id];
  return h("div", {},
    h("h1", {}, "Poems"),
    next ? h("div", { class: "next" }, rubbing(next, met, true), h("div", {},
      h("h2", {}, half ? "Go on where you were" : "Next: " + next.means),
      h("p", {}, half ? next.means + ", by " + next.poet + "." : "By " + next.poet + ". You have met " + known(next, met).known + " of its " + known(next, met).of + " signs."),
      h("a", { class: "button", href: "#/p/" + next.id }, half ? "Go on" : "Begin"))) : h("p", {}, "You have translated every poem here."),
    h("h2", {}, "Sixteen poems with old translations"),
    h("p", {}, "They are in an order in which many signs come back. When you have finished one, the drawer opens and shows how one to four translators of a century ago solved it."),
    shelf(worked, met),
    h("h2", {}, "Sixty-seven more, on your own"),
    h("p", {}, "The poem you know the most signs of comes first. There are no old translations here and no questions, only the signs and a dictionary."),
    shelf(sorted, met));
}

function desk(id) {
  const poem = byId(id);
  if (!poem) return lost();
  const friend = state.friends[id], met = dictionary(state, all), k = known(poem, met);
  const drawer = h("div", { class: "drawer" });
  const finish = h("div", { class: "finish" });
  let opened = !!state.poems[id]?.done;

  const onward = n => n < 3 ? page.querySelectorAll(".line")[n + 1].openNext() : (finish.querySelector("button") || drawer.querySelector("h2")).focus();
  const redraw = () => {
    const mine = mineOf(poem);
    const lacking = mine.lines.map((l, i) => l.trim() ? 0 : i + 1).filter(Boolean);
    drawer.replaceChildren(...(opened ? result(poem, mine.done ? friend : null) : []));
    if (mine.done) { finish.replaceChildren(); return; }
    finish.replaceChildren(
      h("button", { type: "button", class: "button", onclick: () => {
        if (lacking.length) {
          say("Still to write: line " + lacking.join(", ") + "."); 
          const target = document.getElementById("l" + id + (lacking[0] - 1)) || document.querySelectorAll(".line")[lacking[0] - 1].querySelector("button");
          target.focus(); return;
        }
        const m = touch(poem); m.done = true; m.at = Date.now(); save(); opened = true; redraw();
        drawer.scrollIntoView({ block: "start" }); drawer.querySelector("h2")?.focus({ preventScroll: true });
      } }, poem.old && !opened ? "Finished: open the drawer" : "Finished"),
      h("p", { class: "faint" }, lacking.length ? "Lines still to write: " + lacking.join(", ") + "." : "All four lines are there.",
        poem.old && !opened && [" ", h("button", { type: "button", class: "link", onclick: () => { opened = true; redraw(); drawer.scrollIntoView({ block: "start" }); } }, "Open it without finishing")]));
  };
  const firstOpen = [0, 1, 2, 3].find(n => allSigns(poem).slice(n * poem.lines[0].length, (n + 1) * poem.lines[0].length).some((_, i) => mineOf(poem).words[n * poem.lines[0].length + i] == null));
  const page = h("article", { class: "desk" },
    h("div", { class: "title" }, rubbing(poem, met, true), h("div", {},
      h("h1", {}, poem.means),
      h("p", { class: "poet" }, zh(poem.title), " by ", poem.poet, poem.lived ? ", " + poem.lived : ""),
      poem.scene && h("p", { class: "lead" }, poem.scene),
      h("p", { class: "faint" }, k.known ? "You have met " + k.known + " of its " + k.of + " signs; they are white on the stone, and your last word for each stands ready below." : "On the stone it reads from top to bottom, the right column first. Below it runs like English."),
      friend && !opened && h("p", { class: "note" }, (friend.name || "A friend") + " has translated this poem and sent you their version. It stays shut until yours is finished."))),
    [0, 1, 2, 3].map(n => lineBlock(poem, n, n === firstOpen ? [...poem.lines[n]].findIndex((_, i) => mineOf(poem).words[n * poem.lines[0].length + i] == null) : -1, redraw, onward)),
    finish, drawer);
  redraw();
  return page;
}

function result(poem, friend) {
  const mine = mineOf(poem), size = poem.lines[0].length, met = dictionary(state, all);
  const old = Object.entries(poem.old || {}).map(([key, text]) => ({ key, who: translators[key], ...readOld(text, 4 * size) }));
  const brought = mine.lines.map((l, n) => broughtAlong(l, [...poem.lines[n]].flatMap((s, i) => [mine.words[n * size + i] || "", ...signs[s].s])));
  const next = nextPoem(state, worked, more, met);
  const parts = [
    h("h2", { tabindex: "-1" }, old.length ? "The drawer is open" : "Your translation"),
    h("div", { class: "versions" },
      h("figure", { class: "yours" }, h("figcaption", {}, h("strong", {}, "You")), h("p", { class: "verse" }, mine.lines.map(l => [l || "…", h("br")])),
        brought.flat().length > 0 && h("p", { class: "faint" }, "Words you brought along, as far as a program can tell: " + [...new Set(brought.flat())].join(", ") + ".")),
      friend && h("figure", { class: "yours" }, h("figcaption", {}, h("strong", {}, friend.name || "Your friend")), h("p", { class: "verse" }, friend.lines.map(l => [l, h("br")]))),
      old.map(o => h("figure", {}, h("figcaption", {}, h("strong", {}, o.who.name), " " + o.who.year),
        h("p", { class: "verse" }, o.pieces.map(p => p.text.split("\n").map((t, i) => [i ? h("br") : null, p.added ? h("mark", {}, t) : t]))),
        h("p", { class: "faint" }, o.added.length ? "Marked: " + plural(o.added.length, "word that stands", "words that stand") + " in no sign. " : "", o.missing.length ? ["Left out: ", o.missing.map((n, i) => [i ? " " : "", zh(allSigns(poem)[n - 1]), " " + signs[allSigns(poem)[n - 1]].s[0] + (i < o.missing.length - 1 ? "," : ".")])] : "Nothing left out."),
        h("p", { class: "faint" }, o.who.about, " From “" + o.who.book + "”."))))];
  if (poem.asks) parts.push(h("h3", {}, "What the poem leaves open"), h("div", { class: "answers" }, poem.asks.map((a, k) => h("div", {}, h("h4", {}, a.ask),
    h("p", { class: "mine" }, "You: ", mine.asks[k] == null ? "not answered" : a.options[mine.asks[k]]),
    friend && h("p", { class: "mine" }, (friend.name || "Your friend") + ": ", a.options[friend.asks[k]] || "not answered"),
    Object.entries(a.old).map(([key, [n, quote]]) => h("p", {}, translators[key].name + ": " + a.options[n], n === mine.asks[k] ? h("em", { class: "same" }, "as you") : null, h("q", {}, quote)))))));
  if (old.length || friend) parts.push(h("h3", {}, "Sign by sign"), h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Sign by sign" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Sign"), h("th", {}, "You"), friend && h("th", {}, friend.name || "Your friend"), old.map(o => h("th", {}, o.who.name.split(" ").at(-1))))),
    h("tbody", {}, allSigns(poem).map((s, i) => h("tr", { class: i % size === 0 && i ? "newline" : "" }, h("th", { scope: "row" }, zh(s), h("small", {}, signs[s].p)),
      h("td", { class: "mine" }, mine.words[i] ?? "", mine.words[i] === "" ? h("span", { class: "faint" }, "left out") : null), friend && h("td", { class: "mine" }, friend.words[i] || "–"),
      old.map(o => h("td", {}, o.bySign[i + 1] || h("span", { class: "faint" }, "left out")))))))));
  if (mine.done) parts.push(h("div", { class: "send" }, h("h3", {}, "Send it to someone"),
    h("p", {}, "They get the Chinese first and your version only when theirs is finished. Your version travels inside the link; whoever has the link can read it."),
    h("form", { onsubmit: async e => {
      e.preventDefault(); state.name = e.target.elements.who.value.trim().slice(0, 40); save();
      const link = location.href.split("#")[0] + "#/from/" + pack(poem.id, state.name, mine);
      const field = h("input", { type: "text", readonly: true, value: link, "aria-label": "The link" });
      e.target.nextElementSibling.replaceChildren(field); field.select();
      try { await navigator.clipboard.writeText(link); say("The link is copied."); } catch { say("Copy the link from the field."); }
    } }, h("label", {}, "Your name, if you like ", h("input", { type: "text", name: "who", maxlength: 40, value: state.name || null, autocomplete: "off" })), h("button", { class: "button" }, "Make the link")), h("div", { class: "link-out" })));
  parts.push(h("p", { class: "after" }, next && next.id !== poem.id && h("a", { class: "button", href: "#/p/" + next.id }, "Next: " + next.means), " ", h("a", { href: "#/book" }, "See your book")));
  return parts;
}

function signsPage() {
  const met = dictionary(state, all), list = Object.keys(met).sort((a, b) => met[b].length - met[a].length || signs[a].p.localeCompare(signs[b].p));
  if (!list.length) return h("div", {}, h("h1", {}, "My dictionary"), h("p", { class: "lead" }, "Every sign you give a word to is kept here, with your word and not a scholar's."), h("a", { class: "button", href: "#/p/night" }, "Start with the first poem"));
  let hidden = false;
  const grid = h("ul", { class: "words" });
  const draw = () => grid.replaceChildren(...list.map(s => {
    const mine = [...new Set(met[s].map(m => m.word).filter(Boolean))];
    const word = h("span", { class: "mine" }, mine.join(", ") || "left out");
    return h("li", {}, h("details", {}, h("summary", {}, zh(s), h("small", {}, signs[s].p), hidden ? null : word),
      hidden && h("p", {}, word), h("p", {}, met[s].map((m, i) => [i ? "; " : "", m.word ? "“" + m.word + "” in " : "left out in ", h("a", { href: "#/p/" + m.poem }, byId(m.poem).means)]), "."), signs[s].n && h("p", { class: "faint" }, signs[s].n)));
  }));
  draw();
  return h("div", {}, h("h1", {}, "My dictionary"),
    h("p", { class: "lead" }, plural(list.length, "sign", "signs") + ", explained in your words. The ones you have met most often come first."),
    h("p", {}, h("button", { type: "button", class: "button plain", "aria-pressed": "false", onclick: e => { hidden = !hidden; e.target.setAttribute("aria-pressed", String(hidden)); e.target.textContent = hidden ? "Show my words again" : "Hide my words and test myself"; draw(); } }, "Hide my words and test myself")),
    grid);
}

function bookPage() {
  const done = all.filter(p => state.poems[p.id]?.done), met = dictionary(state, all);
  const title = "Not a Word of Chinese";
  const file = h("input", { type: "file", accept: "application/json,.json", id: "load", onchange: async e => {
    try {
      const fresh = cleaned(JSON.parse(await e.target.files[0].text()));
      if (!Object.keys(fresh.poems).length) throw 0;
      if (Object.keys(state.poems).length && !confirm("Replace what is in this browser with the file?")) return;
      state = fresh; save(); render(); say("Loaded.");
    } catch { say("This file holds no poems from this page. Choose the file that “Save a copy” made."); }
  } });
  return h("div", { class: "book" }, h("h1", {}, "My book"),
    done.length ? h("p", { class: "lead" }, plural(done.length, "poem", "poems") + " translated by you.") : h("p", { class: "lead" }, "Each poem you finish becomes a page here. Then you can print the book or read it on an e-reader."),
    done.length ? h("p", { class: "tools" },
      h("button", { type: "button", class: "button", onclick: () => {
        const data = epub({ name: state.name, title, poems: done.map(p => ({ ...p, mine: state.poems[p.id] })), signs: Object.keys(met).map(s => ({ sign: s, pinyin: signs[s].p, words: [...new Set(met[s].map(m => m.word).filter(Boolean))] })).filter(s => s.words.length) }, new Date());
        download("not-a-word-of-chinese.epub", data, "application/epub+zip"); say("Saved as an EPUB file for your e-reader.");
      } }, "Take it to an e-reader"), " ", h("button", { type: "button", class: "button plain", onclick: () => print() }, "Print it")) : h("a", { class: "button", href: "#/p/" + (nextPoem(state, worked, more, met)?.id || "night") }, "Translate a poem"),
    done.map(p => h("section", { class: "leaf" }, rubbing(p, Object.fromEntries(allSigns(p).map(s => [s, 1])), true), h("div", {}, h("h2", {}, p.means), h("p", { class: "poet" }, p.poet),
      h("p", { class: "verse mine" }, state.poems[p.id].lines.map(l => [l, h("br")])), h("p", { class: "noprint" }, h("a", { href: "#/p/" + p.id }, "Open at the desk"))))),
    h("div", { class: "noprint keep" }, h("h2", {}, "Keep it safe"), h("p", {}, "Your poems are stored in this browser and nowhere else. If you clear its data they are gone, so save a copy now and then."),
      h("p", { class: "tools" }, h("button", { type: "button", class: "button plain", onclick: () => download("not-a-word-of-chinese.json", JSON.stringify(state), "application/json") }, "Save a copy"), " ", h("label", { class: "button plain", for: "load" }, "Load a copy"), file)));
}

function aboutPage() {
  return h("div", { class: "about" }, h("h1", {}, "About"),
    h("p", { class: "lead" }, "Poets have long translated from languages they could not read, with a crib: a list of what each word means. This page gives you the crib, and nothing that does the work for you."),
    h("h2", {}, "How it goes"),
    h("ol", {}, h("li", {}, "Give every sign a word. Classical Chinese has no endings, no “the”, no past tense, and seldom says “I”."), h("li", {}, "Answer what the Chinese leaves open. There is no right answer: the old translators disagree."), h("li", {}, "Write the line. A line that says less than the crib is allowed."), h("li", {}, "Open the drawer and compare.")),
    h("h2", {}, "How far to trust it"),
    h("p", {}, "The meanings of the 201 signs in the sixteen worked poems were chosen for these poems. The meanings in the other poems come mostly from a general dictionary and are sometimes too modern. The sounds are those of today's Mandarin; a Tang poet would not have recognised them, and rhymes have been lost on the way."),
    h("p", {}, "Which English word belongs to which sign was decided by hand, by the AI that made this page. No scholar has checked it. Small words that English cannot do without are not counted as added; “I” is, because the Chinese does not have it."),
    h("h2", {}, "Who sees what you write"),
    h("p", {}, "Nobody. It stays in your browser. The page sends nothing away and loads nothing from other sites. A link you send to a friend carries your version inside itself, after the # sign, which browsers do not send to the server."),
    h("h2", {}, "Sources"),
    h("ul", {}, Object.values(translators).map(t => h("li", {}, t.name + ", “" + t.book + "”, " + t.year + ".")),
      h("li", {}, "The poems: mostly from “Three Hundred Tang Poems”, 1763, in the text of the chinese-poetry project (MIT licence), corrected by hand."),
      h("li", {}, "Meanings and sounds: Unihan database, © Unicode, Inc. (Unicode licence). Pairs of signs: CC-CEDICT by MDBG and its contributors, licence CC BY-SA 4.0, shortened."),
      h("li", {}, "Typefaces: LXGW WenKai TC, Alegreya and Alegreya Sans, SIL Open Font Licence.")),
    h("p", {}, "The translators named above all died more than 70 years ago, so their work is free to use in most countries."));
}

function fromFriend(code) {
  const got = unpack(code, all);
  if (!got) return h("div", {}, h("h1", {}, "This link is damaged"), h("p", { class: "lead" }, "Part of it was probably lost on the way. Ask your friend to send it once more, in one piece."), h("a", { class: "button", href: "#/" }, "Look around instead"));
  state.friends[got.poem.id] = { ...got.version, name: got.name }; save();
  location.replace("#/p/" + got.poem.id);
  return h("p", {}, "Opening the poem.");
}
const lost = () => h("div", {}, h("h1", {}, "There is no such page"), h("a", { class: "button", href: "#/poems" }, "See all the poems"));

let firstRender = true;
function render() {
  const [, page = "", rest = ""] = (location.hash || "#/").split("/");
  document.getElementById("say").className = "";
  const view = { "": home, poems: poemsPage, p: () => desk(rest), signs: signsPage, book: bookPage, about: aboutPage, from: () => fromFriend(rest) }[page] || lost;
  main.replaceChildren(view());
  for (const a of document.querySelectorAll(".top nav a")) if (a.getAttribute("href") === "#/" + page) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  document.title = (main.querySelector("h1")?.textContent || "") + (page ? " · Not a Word of Chinese" : "");
  if (!firstRender) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
  firstRender = false;
}
addEventListener("hashchange", () => { if (location.hash !== "#main") render(); });
addEventListener("storage", e => { if (e.key === KEY) { state = load(); } });
render();
