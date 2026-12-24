// What can be folded: kept pages that come with the program, any page from the Archive, one's own pictures.
// A deck is {kind, ask, hint, times, paint(box, i), link(i)?, near(i)?}. paint puts version i into the box; it
// resolves false if that version can never be shown, and throws an Error with a sentence for people if not now.
import {find, beside, moment, cameraDate, nameDate, long} from './model.js';

const make = (tag, cls, ...kids) => { const e = document.createElement(tag); e.className = cls; e.append(...kids); return e; };

/** A page as a sheet of paper: its address, and its words from line `from` on, the found line marked. */
function sheet(box, page, lines, from, hit) {
  const body = make('div', 'words', ...lines.map((l, i) => make('p', i === hit ? 'hit' : '', i === hit ? make('mark', '', l) : l)));
  if (lines.length > 12) { body.tabIndex = 0; body.setAttribute('role', 'region'); body.setAttribute('aria-label', 'The saved page'); }
  box.replaceChildren(make('div', 'sheet', make('div', 'url', page), body));
  const p = body.children[from]; if (p) body.scrollTop = p.offsetTop - body.firstChild.offsetTop;
}
const archived = (page, stamps) => i => `https://web.archive.org/web/${stamps[i]}/http://${page}`;

/** The pages in riddles.json were fetched from the Archive once; each version is [14 digits, number of its text]. */
export async function riddles() {
  const all = await (await fetch('riddles.json')).json();
  return all.map(r => { const stamps = r.versions.map(v => v[0]); return {kind: 'riddle', ask: r.ask, after: r.after,
    hint: `A real page. The Internet Archive kept it; ${stamps.length} of its versions lie here.`, times: stamps.map(moment), link: archived(r.page, stamps),
    paint: (box, i) => { const lines = r.texts[r.versions[i][1]], hit = find(lines, r.words); sheet(box, r.page, lines, 0, hit?.exact ? hit.at : -1); return true; }}; });
}

async function api(path) {
  let r; try { r = await fetch(path); } catch { throw new Error('The program behind this page has stopped. Start it again.'); }
  const got = await r.json(); if (r.ok) return got;
  const e = new Error(got.trouble); e.lost = got.lost; throw e;
}

export async function webPage(typed, words, since, until) {
  const {page, times: stamps} = await api('api/versions?' + new URLSearchParams({page: typed, from: since, to: until}));
  const times = stamps.map(moment), kept = new Map(); let guide = null;
  const load = i => { if (!kept.has(i)) { const p = api('api/page?' + new URLSearchParams({page, at: stamps[i]})).catch(e => { kept.delete(i); throw e; }); kept.set(i, p); } return kept.get(i); };
  const deck = {kind: 'web', times, link: archived(page, stamps), slow: i => !kept.has(i), hits: {},
    async paint(box, i) {
      let got; try { got = await load(i); } catch (e) { if (e.lost) return false; throw e; }
      // the Archive sometimes hands out a neighbour instead; a page of another day would put a wrong mark on the strip
      if (Math.abs(moment(got.at) - times[i]) > 864e5 || !got.lines.length) return false;
      const hit = words ? find(got.lines, words) : null; if (hit) guide ??= {lines: got.lines, at: hit.at};
      deck.hits[i] = !!hit?.exact;
      sheet(box, page, got.lines, hit ? Math.max(0, hit.at - 1) : guide ? beside(got.lines, guide.lines, guide.at) : 0, hit ? hit.at : -1);
      return true;
    },
    /** Called once both ends are known: what is asked follows from where the words stand. */
    settle(lo, hi) {
      const a = deck.hits[lo], b = deck.hits[hi], n = `${times.length.toLocaleString('en')} saved versions. `;
      deck.ask = !words || a === b ? 'Has it changed?' : a ? 'Are the words gone?' : 'Are the words there?';
      deck.hint = n + (words && a === b ? (a ? 'The words stand in the oldest and in the newest one.' : 'The words stand neither in the oldest nor in the newest one.') + ' If they came and went in between, set the years.' : '');
    }};
  return deck;
}

/** One's own pictures. told: gets a sentence while the dates are read. */
export async function pictures(list, told) {
  const files = [...list].filter(f => f.type.startsWith('image/') || /\.(jpe?g|png|webp|heic|heif|avif|gif)$/i.test(f.name)), all = [];
  if (files.length < 3) throw new Error('Choose at least three pictures: one before, one after, one in between.');
  for (let i = 0; i < files.length; i += 24) {
    told(`Reading the dates: ${i} of ${files.length}`);
    all.push(...await Promise.all(files.slice(i, i + 24).map(async file => {
      const t = cameraDate(await file.slice(0, 262144).arrayBuffer()) ?? nameDate(file.name); if (t !== null) return {file, t};
      const d = new Date(file.lastModified); return {file, guess: true, t: Date.UTC(d.getFullYear(), d.getMonth(), d.getDate(), d.getHours(), d.getMinutes(), d.getSeconds())}; })));
  }
  all.sort((a, b) => a.t - b.t);
  const open = async (f, alt) => { const img = new Image(), u = URL.createObjectURL(f); img.src = u; img.alt = alt; try { await img.decode(); return img; } catch { return null; } finally { URL.revokeObjectURL(u); } };
  while (all.length && !await open(all[0].file)) all.shift();
  while (all.length && !await open(all.at(-1).file)) all.pop();
  if (all.length < 3) throw new Error('This browser cannot open these pictures. HEIC files from an iPhone open in Safari, or save them as JPEG first.');
  const times = all.map(x => x.t), guessed = all.filter(x => x.guess).length;
  return {kind: 'own', times, ask: 'Has it happened yet?',
    hint: `${all.length.toLocaleString('en')} pictures. ` + (guessed ? `${guessed} carry no date of their own; for them it is the date of the file, which may be the day it was copied.` : 'Left it must not have happened yet, right it must have.'),
    near: i => times.map((t, k) => k).filter(k => Math.abs(times[k] - times[i]) < 36e5),
    async paint(box, i) { const img = await open(all[i].file, 'Your picture of ' + long(times[i])); if (img) box.replaceChildren(img); return !!img; }};
}
