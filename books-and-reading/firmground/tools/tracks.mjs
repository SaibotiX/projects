// How often each chapter was opened at Wikisource: the one open record of where people stop that we
// know of. Data: Wikimedia page views (CC0), people only, no known robots.
//   node tools/tracks.mjs <folder of texts> [slug ...]    adds to library/tracks.json; takes hours
// It asks for one page every three seconds and waits longer when told to.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { numeral, readBook } from "./texts.mjs";

const PAUSE = 3000, MOST = 24;
const AGENT = "chapter-views/1.0 (generic script, slow)";
const FROM = "2018010100", TO = "2026120100";
const here = (path) => new URL("../library/" + path, import.meta.url);
const [, , folder, ...only] = process.argv;
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

async function ask(url) {
  for (let tries = 0; tries < 8; tries++) {
    await wait(PAUSE);
    let answer;
    try { answer = await fetch(url, { headers: { "User-Agent": AGENT } }); } catch { await wait(30000); continue; }
    if (answer.status === 404) return null;
    if (answer.ok) return answer.json();
    await wait(Math.max(1000 * Number(answer.headers.get("retry-after") || 0), 30000 * (tries + 1)));
  }
  throw new Error("refused again and again: " + url);
}

async function pages(work) {
  const titles = [];
  for (let next = ""; next !== null; ) {
    const page = await ask(`https://en.wikisource.org/w/api.php?action=query&format=json&list=allpages&apfilterredir=nonredirects&aplimit=500&apprefix=${encodeURIComponent(work + "/")}${next && "&apcontinue=" + encodeURIComponent(next)}`);
    titles.push(...page.query.allpages.map((entry) => entry.title));
    next = page.continue?.apcontinue ?? null;
  }
  return titles;
}

/** Where a page stands in its book: every step of its name as a number. */
function order(title) {
  return title.split("/").slice(1).map((step) => {
    const last = step.split(" ").at(-1);
    if (/^(introduction|prelude|dedicatory epistle)$/i.test(step)) return /ded/i.test(step) ? 0.5 : 0;
    if (/^second epilogue/i.test(step)) return 1001;
    if (/epilogue|finale/i.test(step)) return 1000;
    return numeral(last) || NaN;
  });
}

const all = existsSync(here("tracks.json")) ? JSON.parse(readFileSync(here("tracks.json"))) : {};
for (const entry of JSON.parse(readFileSync(here("books.json")))) {
  if (!entry.wikisource || all[entry.slug] || (only.length && !only.includes(entry.slug))) continue;
  const mine = readBook(entry, folder).chapters;
  const titles = await pages(entry.wikisource);
  let match;
  if (entry.slug === "walden") {
    const bare = (text) => text.toLowerCase().replace(/[^a-z]/g, "");
    match = mine.map((chapter, c) => [c, titles.find((title) => bare(title.split("/")[1]) === bare(chapter.label))]).filter((pair) => pair[1]);
  } else {
    const chapters = titles.filter((title) => /\/(Chapter [^/]+|Introduction|Dedicatory Epistle|Epilogue)$/.test(title) && order(title).every((n) => !Number.isNaN(n)));
    chapters.sort((a, b) => { const x = order(a), y = order(b); for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] ?? 0) !== (y[i] ?? 0)) return (x[i] ?? 0) - (y[i] ?? 0); return 0; });
    const plain = mine.map((chapter, c) => ({ c, chapter })).filter(({ chapter }) => /^(Chapter|Episode|Introduction$|Dedicatory|Epilogue)/.test(chapter.label));
    if (chapters.length !== plain.length) { console.log(`${entry.slug}: ${chapters.length} pages for ${plain.length} chapters, left out`); continue; }
    match = chapters.map((title, i) => [plain[i].c, title]);
  }
  const step = Math.max(1, (match.length - 11) / (MOST - 11));
  const chosen = new Set([...Array(8).keys(), ...[1, 2, 3].map((k) => match.length - k)]);
  for (let i = 8; i < match.length; i += step) chosen.add(Math.floor(i));
  const seen = [];
  for (const i of [...chosen].filter((n) => n >= 0 && n < match.length).sort((a, b) => a - b)) {
    const views = await ask(`https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikisource/all-access/user/${encodeURIComponent(match[i][1].replace(/ /g, "_"))}/monthly/${FROM}/${TO}`);
    if (views) seen.push([match[i][0], new Map(views.items.map((item) => [item.timestamp.slice(0, 6), item.views]))]);
  }
  // Pages of one book were made at different times; count only from the month in which all existed.
  const since = seen.map(([, months]) => [...months.keys()].sort()[0]).sort().at(-1);
  all[entry.slug] = { work: entry.wikisource, since, until: TO.slice(0, 6), chapters: seen.map(([c, months]) => [c, [...months].reduce((sum, [month, n]) => sum + (month >= since ? n : 0), 0)]) };
  writeFileSync(here("tracks.json"), JSON.stringify(all));
  console.log(`${entry.slug}: ${seen.length} chapters since ${since}: ${all[entry.slug].chapters.slice(0, 6).map((pair) => pair[1])} ... ${all[entry.slug].chapters.slice(-3).map((pair) => pair[1])}`);
}
