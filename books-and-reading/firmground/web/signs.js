// What a map says at a place, in plain words. Used by the pages, by the e-books and by the tests.

export const GROUND = {
  marsh: { name: "Marsh", what: "facts, lists and lectures" },
  thicket: { name: "Thicket", what: "too many names at once" },
  fog: { name: "Fog", what: "ideas and argument" },
  valley: { name: "Side valley", what: "another story, about other people" },
  heath: { name: "Heath", what: "wide description" },
  mud: { name: "Mud", what: "slow going, little happens" },
  scree: { name: "Scree", what: "language that slips underfoot" },
};
export const PAGE = 345; // words on an ordinary printed page

export const plural = (n, one, many = one + "s") => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;
/** Words as pages of the reader's own edition, at least one. */
export const pages = (count, perPage = PAGE) => Math.max(1, Math.round(count / perPage));

/** The advice at a place: {kind, stretch, head, lines, left}. */
export function advice(map, at, perPage = PAGE) {
  const stretch = map.stretches.find((s) => at >= s.from && at < s.to);
  if (stretch) {
    const left = pages(stretch.to - at, perPage), end = stretch.to >= map.total;
    const head = stretch.to - at < perPage * 0.6 ? (end ? "This is the last page." : "You are at the edge. The next page carries.")
      : end ? `Soft ground until the end: ${plural(left, "page")}.`
        : `Soft ground. ${plural(left, "more page", "more pages")}, then it carries.`;
    const lead = { on: "Go on. It is worth the wet boots.", around: "There is a way around, and you lose little by taking it.", stop: "You may stop here with a good conscience." }[stretch.advice];
    return { kind: "soft", stretch, head, lead, left };
  }
  const next = [...map.stretches.map((s) => ({ at: s.from, soft: true })), ...map.hills.map((h) => ({ at: h.at, soft: false }))]
    .filter((spot) => spot.at > at).sort((a, b) => a.at - b.at)[0];
  const hill = map.hills.findLast((h) => at >= h.at && at < h.at + 6 * PAGE);
  if (hill) return { kind: "hill", hill, head: `You are on a hill: ${hill.name.replace(/^The /, "the ")}.`, lead: hill.text };
  if (!next) return { kind: "firm", head: "Firm ground until the end.", lead: "Nothing soft is drawn between here and the last page." };
  const away = plural(pages(next.at - at, perPage), "page");
  return { kind: "firm", head: "Firm ground here.", lead: next.soft
    ? `Enjoy it. In ${away} it gets soft, and now you know that it will, and that it ends.`
    : `In ${away} comes a hill that is worth the walk.` };
}

/** What a map rests on, in one line. state is the answer of /api/readers. */
export function rests(state) {
  const people = plural(state.given, "reader");
  if (state.stage === "none") return "Drawn by hand from the text. No reader has shared a step yet.";
  if (state.stage === "few") return `Drawn by hand from the text. ${people} so far: too few to change it.`;
  return `Drawn by hand from the text, and corrected by ${plural(state.readers, "reader")} in ${plural(state.weeks, "week")}.`;
}

/** What readers say about one stretch; empty while they are too few to say anything. */
export function fromReaders(state, id) {
  const seen = state.stretches[id];
  if (!seen || state.stage !== "readers" || seen.came < 20) return [];
  const lines = [`Of ${seen.came} readers who came this far, ${seen.turned} turned back here.`];
  if (seen.verdict === "borne out") lines.push("That is clearly more than elsewhere in this book: readers bear out the drawing.");
  if (seen.verdict === "walked across") lines.push("That is no more than elsewhere: readers walk across it.");
  if (seen.verdict === "open") lines.push("Whether that is more than elsewhere cannot be told yet.");
  const said = seen.words.glad + seen.words["so-so"] + seen.words.sorry;
  if (said >= 10) lines.push(`Of ${said} who went on and said how it was, ${seen.words.glad} were glad they did.`);
  return lines;
}

/** The signposts of a map for an e-book. */
export function posts(map) {
  const where = (at) => { const c = map.chapters.findLast((chapter) => chapter.at <= at); return [c.label, c.title && `“${c.title}”`].filter(Boolean).join(", "); };
  return map.stretches.map((s) => ({
    at: s.from, to: s.to,
    title: `${GROUND[s.ground].name}: ${s.name}`,
    lines: [s.text, `About ${plural(pages(s.to - s.from), "page")}. What you miss by going around it: ${s.miss}`, `${s.detour.title}. ${s.detour.text}`],
    toText: `Go around: on to ${where(s.to)}`, again: "Firm Ground: from here on it carries again.",
  }));
}
