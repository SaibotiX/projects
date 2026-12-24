import { GAMES, ownGame } from './games.js';

// Everything a family has written down lives in this browser, under one key, and nowhere else.
const KEY = 'forreal';
export const COLOURS = ['#b3372f', '#2b5fa8', '#3c7a3a', '#8a4fa0', '#b06a10', '#2a7f86', '#8c4a3a', '#5a5f66'];
const empty = () => ({ v: 1, players: [], own: [], guesses: {}, records: [], line: {} });

const text = (x, max) => typeof x === 'string' && x.trim().length > 0 && x.length <= max;
const number = x => typeof x === 'number' && Number.isFinite(x);
const plain = x => x && typeof x === 'object' && !Array.isArray(x);
const ID = /^[a-z0-9-]{1,24}$/;

// Files and links come from outside: whatever is not exactly as expected makes the whole of it invalid.
export function check(d) {
  const fail = () => { throw new Error('This is not a file from For Real, or it is damaged.'); };
  if (!plain(d) || d.v !== 1 || ![d.players, d.own, d.records].every(Array.isArray) || !plain(d.guesses) || !plain(d.line)) fail();
  if (d.players.length > 50 || d.records.length > 20000 || d.own.length > 100) fail();
  for (const p of d.players) if (!plain(p) || !ID.test(p.id) || !text(p.name, 20) || !COLOURS.includes(p.colour)) fail();
  for (const g of d.own) {
    if (!plain(g) || !ID.test(g.id) || !text(g.name, 40)) fail();
    if (g.points ? !(number(g.typical) && g.typical > 0) : !(Array.isArray(g.steps) && g.steps.length && g.steps.every(s => text(s, 60)))) fail();
  }
  const people = new Set(d.players.map(p => p.id)), games = new Map([...GAMES, ...d.own.map(ownGame)].map(g => [g.id, g]));
  for (const r of d.records) {
    const g = plain(r) && games.get(r.game);
    if (!g || !ID.test(r.id) || !number(r.at) || !Array.isArray(r.players) || r.players.length < 2) fail();
    for (const p of r.players) if (!plain(p) || !people.has(p.id) || !number(p.step) || !number(p.advised) || p.step < 0
      || (g.points ? !number(p.score) : !Number.isInteger(p.step) || p.step >= g.value.length)) fail();
    if (!g.points && !(Array.isArray(r.won) && r.won.length && r.won.every(w => r.players.some(p => p.id === w)))) fail();
  }
  for (const by of Object.values(d.guesses)) if (!plain(by) || !Object.values(by).every(x => ['best', 'even', 'sometimes', 'never'].includes(x))) fail();
  return d;
}

export let data = empty();
export function load() {
  const saved = localStorage.getItem(KEY);
  if (saved) data = check(JSON.parse(saved));
}
export function save() { localStorage.setItem(KEY, JSON.stringify(data)); }
export function clear() { localStorage.removeItem(KEY); data = empty(); }

export const newId = () => crypto.getRandomValues(new Uint32Array(2)).reduce((s, x) => s + x.toString(36), '');
export const allGames = (d = data) => [...GAMES, ...d.own.map(ownGame)];
export const recordsOf = (d, gameId) => d.records.filter(r => r.game === gameId).sort((a, b) => a.at - b.at);
export const player = (d, id) => d.players.find(p => p.id === id);

// Puts the games of another copy into this one: nothing here is lost, and nothing counts twice.
export function merge(other) {
  check(other);
  const byId = (mine, theirs) => [...mine, ...theirs.filter(t => !mine.some(m => m.id === t.id))];
  const added = other.records.filter(r => !data.records.some(m => m.id === r.id)).length;
  data = { v: 1, players: byId(data.players, other.players), own: byId(data.own, other.own),
    records: byId(data.records, other.records), line: { ...other.line, ...data.line },
    guesses: Object.fromEntries([...new Set([...Object.keys(other.guesses), ...Object.keys(data.guesses)])]
      .map(g => [g, { ...other.guesses[g], ...data.guesses[g] }])) };
  save();
  return added;
}

const bytes = async stream => new Uint8Array(await new Response(stream).arrayBuffer());
const LIMIT = 8_000_000;
export async function toLink() {
  const packed = await bytes(new Blob([JSON.stringify(data)]).stream().pipeThrough(new CompressionStream('deflate')));
  const code = btoa(Array.from(packed, b => String.fromCharCode(b)).join(''));
  return location.origin + location.pathname + '#take=' + code.replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');
}
export async function fromLink(code) {
  const raw = Uint8Array.from(atob(code.replaceAll('-', '+').replaceAll('_', '/')), c => c.charCodeAt(0));
  const reader = new Blob([raw]).stream().pipeThrough(new DecompressionStream('deflate')).getReader();
  const parts = [];
  for (let size = 0; ;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > LIMIT) throw new Error('This link is too large.');
    parts.push(value);
  }
  return check(JSON.parse(await new Blob(parts).text()));
}
