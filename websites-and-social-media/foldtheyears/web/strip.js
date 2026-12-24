// Draws the paper strip. What is animated is the fold itself: one half turns about the crease and goes behind.
import {parts} from './model.js';

const INK = '#1d2433', PAPER = '#fffaf0', BACK = '#6f9fc0', RED = '#d9381e', SINCE = '#f3b9a5';
const FAR = 1500, TILT = .12, TALL = 66;

/** view: a, b the stretch shown over the full width; lo, hi the paper that is left; m the crease;
 *  side and turn the half that moves and its angle; layers; open: {creases, from, to} once unfolded; probe. */
export function draw(canvas, view, times) {
  const box = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1, W = box.width, H = box.height;
  if (canvas.width !== Math.round(W * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
  const g = canvas.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  const pad = 4, top = H - TALL - 6, mid = top + TALL / 2, per = (W - 2 * pad) / (view.b - view.a);
  const X = i => pad + (i - view.a) * per, {lo, hi, m, side, turn, open} = view;
  const quad = (pts, fill, edge = 2.5) => { g.beginPath(); pts.forEach(([x, y], k) => k ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); g.fillStyle = fill; g.fill(); g.strokeStyle = INK; g.lineWidth = edge; g.lineJoin = 'round'; g.stroke(); };
  let from = lo, to = hi;
  if (turn > 0 && m !== null) {
    const end = side === 'left' ? lo : hi, len = Math.abs(X(end) - X(m)), dir = side === 'left' ? -1 : 1;
    if (side === 'left') from = m; else to = m;
    const at = (u, y) => { const z = u * len * Math.sin(turn), k = FAR / (FAR + z), x = X(m) + dir * u * len * Math.cos(turn);
      return [W / 2 + (x - W / 2) * k, mid + (y - mid) * k - z * TILT]; };
    quad([at(0, top), at(1, top), at(1, top + TALL), at(0, top + TALL)], turn < Math.PI / 2 ? PAPER : BACK);
    if (turn < Math.PI / 2) { g.strokeStyle = INK; g.lineWidth = 1; g.globalAlpha = .45; g.beginPath();
      for (const t of ticks(times, side === 'left' ? lo : m, side === 'left' ? m : hi, per).lines) { const u = Math.abs(X(t.i) - X(m)) / len, p = at(u, top), q = at(u, top + (t.big ? TALL : 14)); g.moveTo(...p); g.lineTo(...q); }
      g.stroke(); g.globalAlpha = 1; }
  }
  const x0 = X(from), x1 = X(to);
  for (let k = Math.min(view.layers, 12); k > 0; k--) quad([[x0, top - k * 3], [x1, top - k * 3], [x1, top + 4], [x0, top + 4]], k % 2 ? BACK : PAPER, 1);
  quad([[x0, top], [x1, top], [x1, top + TALL], [x0, top + TALL]], PAPER);
  if (open) { g.fillStyle = SINCE; g.fillRect(X(open.to), top + 1.5, x1 - X(open.to) - 1.5, TALL - 3); }
  const {lines, words} = ticks(times, from, to, per);
  g.strokeStyle = INK; g.lineWidth = 1; g.beginPath();
  for (const t of lines) { g.moveTo(X(t.i), top); g.lineTo(X(t.i), top + (t.big ? TALL : 14)); } g.stroke();
  g.fillStyle = INK; g.textBaseline = 'middle';
  for (const w of words) { g.font = (w.big ? '700 17px ' : '14px ') + 'Helvetica Neue,Nimbus Sans,Arial,sans-serif'; const x = Math.max(X(w.i), x0) + 7, wide = g.measureText(w.text).width;
    if (x + wide < Math.min(X(w.end), x1) - 2) g.fillText(w.text, x, top + (w.big ? 46 : 25)); }
  if (open) {
    g.strokeStyle = INK; g.lineWidth = 1.5; g.setLineDash([4, 4]); g.beginPath();
    for (const c of open.creases) { g.moveTo(X(c), top - 9); g.lineTo(X(c), top + TALL); } g.stroke(); g.setLineDash([]);
    const a = X(open.from), b = X(open.to); g.fillStyle = RED; g.fillRect((a + b) / 2 - Math.max(5, b - a) / 2, top - 24, Math.max(5, b - a), TALL + 27);
    if (view.probe !== null) { const x = X(view.probe); g.beginPath(); g.moveTo(x, top - 3); g.lineTo(x - 9, top - 19); g.lineTo(x + 9, top - 19); g.fillStyle = INK; g.fill(); }
  } else if (m !== null && view.show > 0) {
    g.globalAlpha = view.show; g.strokeStyle = RED; g.lineWidth = 3; g.setLineDash([7, 5]); g.beginPath(); g.moveTo(X(m), top + TALL); g.lineTo(X(m), top - 28); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
  }
}

/** Years, months and days between two pictures, as fine as there is room for. */
function ticks(times, from, to, per) {
  const key = {y: t => parts(t).y, m: t => parts(t).y * 12 + parts(t).m, d: t => Math.floor(t / 864e5)};
  const runs = kind => { const out = []; let was = null; for (let i = Math.ceil(from); i <= to; i++) { const k = key[kind](times[i]); if (k !== was) { if (out.length) out.at(-1).end = i - .5; out.push({i: out.length ? i - .5 : i, end: to, t: times[i]}); was = k; } } return out; };
  const span = (to - from) * per, lines = [], words = [], years = runs('y'), months = runs('m');
  const roomy = months.length < span / 7, days = (to - from) < 70 ? runs('d') : [];
  for (const y of years) { if (y.i > from) lines.push({i: y.i, big: true}); }
  if (roomy) for (const m of months) if (m.i > from) lines.push({i: m.i});
  const fine = days.length && days.length < span / 45;
  if (fine) for (const d of days) { if (d.i > from) lines.push({i: d.i}); words.push({...d, text: String(parts(d.t).d)}); }
  else if (months.length < span / 25) for (const m of months) words.push({...m, text: parts(m.t).month.slice(0, 3)});
  for (const w of fine ? months : years) words.push({...w, big: true, text: fine ? `${parts(w.t).month} ${parts(w.t).y}` : String(parts(w.t).y)});
  return {lines, words};
}
