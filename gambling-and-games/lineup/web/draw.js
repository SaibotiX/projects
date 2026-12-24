// Draws one picture of a sheet as SVG. Everything drawn is a number or a 0/1 string, never a stranger's text.

const CELL = 10;
const grid = (body, w, h, label) => `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${label}">${body}</svg>`;
const rect = (cls, x, y, w, h) => `<rect class="${cls}" x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${w.toFixed(2)}" height="${h.toFixed(2)}"/>`;

/** Where day i lies. Long records with a week in them run sideways, a week to a column. */
function places(n, cols) {
  const rows = Math.ceil(n / cols), sideways = cols === 7 && rows > 4;
  const at = (i) => (sideways ? [Math.floor(i / cols), i % cols] : [i % cols, Math.floor(i / cols)]);
  return { at, w: (sideways ? rows : cols) * CELL, h: (sideways ? cols : rows) * CELL };
}

function squares(on, cols, below) {
  const { at, w, h } = places(on.length, cols);
  let body = "";
  for (let i = 0; i < on.length; i++) {
    const [x, y] = at(i).map((k) => k * CELL);
    if (!below) body += rect(on[i] === "1" ? "on" : "off", x + .6, y + .6, CELL - 1.2, CELL - 1.2);
    else {
      body += rect(below[i] === "1" ? "first" : "off", x + .6, y + .6, CELL - 1.2, CELL - 1.2);
      if (on[i] === "1") body += `<circle class="on" cx="${x + CELL / 2}" cy="${y + CELL / 2}" r="2.7"/>`;
    }
  }
  return [body, w, h];
}

const DRAW = {
  days: (p, s) => squares(p, s.cols),
  row: (p) => squares(p, 10),
  pair: (p, s) => squares(p[1], s.cols, p[0]),
  groups(p) {
    const w = 120, h = 100;
    let body = "";
    p.forEach((side, k) => {
      const x = 35 + 50 * k;
      const middle = side.reduce((a, b) => a + b, 0) / side.length;
      body += `<line class="middle" x1="${x - 17}" x2="${x + 17}" y1="${94 - 88 * middle}" y2="${94 - 88 * middle}"/>`;
      side.forEach((v, i) => { body += `<circle class="dot" cx="${x + ((i * 7) % 5 - 2) * 4}" cy="${(94 - 88 * v).toFixed(1)}" r="2.6"/>`; });
    });
    return [body, w, h];
  },
  tally(p) {
    const w = 120, h = 80, step = w / p.length, level = p.reduce((a, b) => a + b, 0) / p.length;
    const bars = p.map((v, i) => rect("on", i * step + step * .12, h - 74 * v, step * .76, 74 * v)).join("");
    return [`${bars}<line class="level" x1="0" x2="${w}" y1="${h - 74 * level}" y2="${h - 74 * level}"/>`, w, h];
  },
  line(p, s) {
    const w = 150, h = 80, x = (i) => 3 + (w - 6) * i / (p.length - 1), y = (v) => h - 4 - (h - 8) * v;
    if (s.bars) {
      const mid = p.reduce((a, b) => a + b, 0) / p.length;
      return [`<path class="thin" d="${p.map((v, i) => `M${x(i).toFixed(1)} ${y(mid).toFixed(1)}V${y(v).toFixed(1)}`).join("")}"/>`, w, h];
    }
    const path = p.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
    const dots = p.length > 60 ? "" : p.map((v, i) => `<circle class="on" cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="1.7"/>`).join("");
    return [`<path class="path" d="${path}"/>${dots}`, w, h];
  },
};

export const draw = (sheet, i) => grid(...DRAW[sheet.kind](sheet.pics[i], sheet), `Picture ${i + 1}`);
