// How a sign looks: a drawing of the user's own, a built-in sign, or a printed character.
const BASE = ['M8 2V14', 'M3 8H13', 'M3 3L13 13', 'M8 3a5 5 0 1 0 .01 0', 'M3 11a5 6 0 0 1 10 0', 'M4 3V13H12', 'M8 3L13 13H3Z', 'M4 4H12V12H4Z', 'M3 3L13 13M13 3L3 13', 'M2 9q3 -7 6 0t6 0', 'M3 4H12L4 12H13', 'M11 3a5 5 0 1 0 0 10'];
const MARK = ['', 'M5 .4h6', 'M4 15.8h8', 'M14.8 2.6a1.3 1.3 0 1 0 .01 0', 'M.6 5v6', 'M5 .4h6M4 15.8h8']; // outside the sign, so that no two look alike
export const BUILT_IN = BASE.length * MARK.length;
const builtIn = i => { const b = BASE[i % 12], m = MARK[Math.floor(i / 12) % 6]; return b + m; };

export function drawing(strokes) { return strokes.map(s => s.length === 1 ? `M${s[0]}v.1` : 'M' + s.join('L')).join(''); }
export function face(f) { // f: {ch} | {n} | {d}
  if (f.ch) { const s = document.createElement('span'); s.className = 'ch'; s.textContent = f.ch; return s; }
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('aria-hidden', 'true'); p.setAttribute('d', f.d ? drawing(f.d) : builtIn(f.n)); svg.append(p); return svg;
}
export function pad(canvas, strokes, changed) { // a small drawing field; strokes are lists of "x y" on a 16 by 16 square
  const g = canvas.getContext('2d'), k = canvas.width / 16; let cur = null;
  const show = () => { g.clearRect(0, 0, canvas.width, canvas.height); g.strokeStyle = '#1d2b5e'; g.lineWidth = k * 1.3; g.lineCap = g.lineJoin = 'round'; g.stroke(new Path2D((() => { const m = strokes.map(s => (s.length === 1 ? [s[0], s[0].replace(/ (.*)/, (_, y) => ' ' + (+y + .1))] : s).map((p, i) => (i ? 'L' : 'M') + p.split(' ').map(v => v * k).join(' ')).join('')).join(''); return m; })())); };
  const at = e => { const r = canvas.getBoundingClientRect(); const c = v => Math.max(0, Math.min(16, Math.round(v * 2) / 2)); return c((e.clientX - r.left) / r.width * 16) + ' ' + c((e.clientY - r.top) / r.height * 16); };
  canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); cur = [at(e)]; strokes.push(cur); show(); };
  canvas.onpointermove = e => { if (!cur) return; const p = at(e); if (p !== cur.at(-1) && cur.length < 60) { cur.push(p); show(); } };
  canvas.onpointerup = canvas.onpointercancel = () => { if (cur) { cur = null; changed(); } };
  show(); return show;
}
