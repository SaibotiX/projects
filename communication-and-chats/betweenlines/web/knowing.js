// Who knows what. Pure functions over the lines one member holds; nothing here talks to the server or the page.
//
// An entry is {id, at, by, t, ...}: by is a seat number, t one of
//   say    {text, news|null, only, to}   a line; only: those told later do not get it
//   news   {name, colour, words, tell, to, also}   to: seats told at the start, also: names of people outside the house
//   told   {news, who, past}   who: a seat number, or the name of somebody outside
//   open   {news}   everybody in the house may know
//   unsent {of, who}   a line was taken back before these seats fetched it

export function derive(entries) {
  const news = new Map(), lines = [], notes = [], missed = new Map();
  const sorted = [...entries].sort((a, b) => a.at - b.at || (a.id < b.id ? -1 : 1));
  for (const e of sorted) if (e.t === "news") {
    const knows = new Map([[e.by, { at: e.at, by: e.by, past: true }]]);
    for (const who of [...e.to, ...e.also]) if (!knows.has(who)) knows.set(who, { at: e.at, by: e.by, past: true });
    news.set(e.id, { id: e.id, at: e.at, keeper: e.by, name: e.name, colour: e.colour, words: e.words, tell: e.tell, knows, open: false });
  }
  for (const e of sorted) {
    const about = e.news ? news.get(e.news) : null;
    if (e.news && !about) continue; // its news has not arrived here yet
    if (e.t === "told" && !about.knows.has(e.who)) about.knows.set(e.who, { at: e.at, by: e.by, past: e.past });
    if (e.t === "open") about.open = true;
    if (e.t === "unsent") missed.set(e.of, new Set(e.who));
    if (e.t === "say") lines.push(e);
    if (e.t === "news") notes.push({ ...e, news: e.id });
    if (e.t === "told" || e.t === "open") notes.push(e);
  }
  return { news, lines, notes, missed };
}

export const EVERYBODY = "everybody"; // the view in which only what the whole house sees is left

export function knows(piece, who) {
  return piece.open || piece.knows.has(who);
}

// Does `who` see this line? Judged by what the viewer holds, so it can miss what the viewer was not told.
export function sees(world, line, who) {
  if (world.missed.get(line.id)?.has(who)) return false;
  if (!line.news) return true;
  const piece = world.news.get(line.news);
  if (piece.open) return !line.only || line.to.includes(who);
  if (who === EVERYBODY || !piece.knows.has(who)) return false;
  return line.by === who || line.to.includes(who) || (!line.only && piece.knows.get(who).past);
}

export function through(world, who) {
  const news = new Map([...world.news].filter(([, piece]) => (who === EVERYBODY ? piece.open : knows(piece, who))));
  return {
    news, missed: world.missed,
    lines: world.lines.filter((line) => sees(world, line, who)),
    notes: world.notes.filter((note) => news.has(note.news) && (note.t !== "told" || who !== EVERYBODY)),
  };
}

// What can be said when these people sit together?
export function table(world, present) {
  const free = [], closed = [];
  for (const piece of world.news.values()) {
    const without = present.filter((who) => !knows(piece, who));
    (without.length ? closed : free).push({ piece, without });
  }
  const alone = new Map(); // who: the news that person alone stands in the way of
  for (const { piece, without } of closed) if (without.length === 1) alone.set(without[0], [...(alone.get(without[0]) ?? []), piece]);
  return { free, closed, alone };
}

const split = (text) => text.toLowerCase().normalize("NFC").match(/[\p{L}\p{N}]+/gu) ?? [];

// Words that were used about a piece of news more than once and never in front of everybody.
function learned(world, piece) {
  const open = new Set(world.lines.filter((l) => !l.news).flatMap((l) => split(l.text)));
  const count = new Map();
  for (const line of world.lines) if (line.news === piece.id)
    for (const word of new Set(split(line.text))) if (word.length > 4 && !open.has(word)) count.set(word, (count.get(word) ?? 0) + 1);
  return new Set([...count].filter(([, n]) => n > 1).map(([word]) => word));
}

// Which news would this draft give away, to whom, and by which word?
export function slips(world, text, current, readers, names = []) {
  const said = split(text), people = new Set(names.flatMap(split)), found = [];
  if (!said.length) return found;
  for (const piece of world.news.values()) {
    if (piece.id === current || piece.open) continue;
    const without = readers.filter((who) => !knows(piece, who));
    if (!without.length) continue;
    const given = [...split(piece.words), ...split(piece.name).filter((w) => w.length > 3)].filter((w) => !people.has(w));
    const more = learned(world, piece);
    const word = said.find((s) => !people.has(s) && (more.has(s) || given.some((g) => s === g || (g.length > 3 && s.startsWith(g)))));
    if (word) found.push({ piece, word, without });
  }
  return found;
}
