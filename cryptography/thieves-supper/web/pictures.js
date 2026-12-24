// Everything drawn: the candle, the purse, and the marks that hands leave.

import { bytes, eveningContext } from "./hand.js";

const FIRST = ("quiet amber torn crooked silver hollow velvet broken early salty northern paper golden sleepy copper narrow "
  + "winter gentle rusty hidden plain bitter foreign lucky marble dusty scarlet patient wooden idle humble distant").split(" ");
const SECOND = ("heron spoon ladder thimble fox lantern walnut anchor button sparrow kettle feather bridge pepper violin harbour "
  + "candle beetle orchard mirror whistle barrel ribbon pigeon hammer lemon chimney basket needle otter saddle turnip").split(" ");
const pair = (a, b) => `${FIRST[a & 31]} ${SECOND[b & 31]}`;

export const markName = mark => { const b = bytes(mark); return pair(b[0], b[1]); };
export function tableWords(table) {
  const b = eveningContext(table.code, table.stake, table.seats);
  return [0, 2, 4].map(i => pair(b[i], b[i + 1])).join(", ");
}

/** A print of the hand: loops whose shape follows the bytes of the mark. */
export function markPicture(mark) {
  const b = bytes(mark), n = i => b[i % 32] / 255, loops = [];
  const lean = (n(2) - 0.5) * 1.6, cx = 30 + (n(3) - 0.5) * 12, cy = 40 + (n(4) - 0.5) * 18;
  for (let ring = 1; ring <= 7; ring++) {
    const points = [], pull = ring / 7;
    for (let step = 0; step <= 40; step++) {
      const a = step / 40 * 2 * Math.PI;
      const wave = 1 + (1 - pull) * 0.45 * Math.sin(2 * a + 6 * n(5)) + 0.13 * n(6) * Math.sin(3 * a + 6 * n(7) + ring * n(8)) + 0.05 * Math.sin(5 * a + 6 * n(9));
      const x = cx + (30 - cx) * pull + (ring * 3.6) * wave * Math.cos(a) + lean * ring * Math.sin(a) * (1 - pull);
      const y = cy + (38 - cy) * pull + (ring * 4.9) * wave * Math.sin(a);
      points.push(`${x.toFixed(1)} ${y.toFixed(1)}`);
    }
    const dash = 18 + 60 * n(10 + ring);
    loops.push(`<path d="M${points.join("L")}" stroke-dasharray="${dash.toFixed(0)} ${(2 + 6 * n(18 + ring)).toFixed(1)}"/>`);
  }
  return `<svg class="mark" viewBox="0 0 60 76" role="img" aria-label="mark ${markName(mark)}"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round">${loops.join("")}</g></svg>`;
}

export const candle = lit => `<svg viewBox="0 0 60 120" aria-hidden="true">
  <path d="M22 46h16v52H22z" fill="#f3e8cf"/><path d="M22 46h5v52h-5z" fill="#fff8e6"/><path d="M34 46c0 9 4 8 4 20V46z" fill="#d9c9a4"/>
  <path d="M30 46v-8" stroke="#3a2a1c" stroke-width="2"/>
  ${lit ? '<path class="flame" d="M30 8c7 11 9 17 7 23-1 5-4 7-7 7s-6-2-7-7c-2-6 1-12 7-23z" fill="#f4b740"/><path class="flame" d="M30 20c3 6 4 9 3 12s-2 4-3 4-3-1-3-4 0-6 3-12z" fill="#fff3c4"/>' : ""}
  <path d="M10 98h40l-6 10H16z" fill="#b98a35"/><path d="M10 98h40l-1.5 3h-37z" fill="#e0b965"/></svg>`;

export const purse = `<svg viewBox="0 0 100 100" aria-hidden="true">
  <path d="M34 14c6 5 10 4 16 1 6 3 10 4 16-1l-8 20H42z" fill="#a33345"/>
  <path d="M41 34h18c22 14 31 31 27 45-3 10-15 14-36 14s-33-4-36-14c-4-14 5-31 27-45z" fill="#7c1f2f"/>
  <path d="M41 36c-16 12-24 27-20 40 2 6 8 10 16 12-9-14-7-34 4-52z" fill="#97303f"/>
  <path d="M37 34h26" stroke="#d9ae55" stroke-width="5" stroke-linecap="round"/>
  <path d="M61 35c8 5 9 11 6 17M64 34c9 1 14 6 14 12" stroke="#d9ae55" stroke-width="2.5" fill="none" stroke-linecap="round"/></svg>`;

export const fist = '<svg viewBox="0 0 24 16" aria-hidden="true"><path d="M1 3h7l3-2c2 0 2 1 1 2h9c2 0 2 3 0 3h-7c1 1 1 2 0 2.5.6 1 .3 2-.6 2.3.3 1-.2 2-1.3 2.2H6L1 12z" fill="currentColor"/></svg>';
