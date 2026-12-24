// Draws the street. Every window is one of the hundred. Sizes are in pixels at scale 1.
const W = 15, H = 19, GX = 8, GY = 9, PAD = 11;

const LOOK = { // columns for n windows, roof, wall colour
  cash: [5, "bank", "#6d6a86"], overnight: [3, "flat", "#4b5679"], treasury: [5, "dome", "#8a8aa6"], bundles: [2, "terrace", "#6b4d63"],
  towns: [3, "clock", "#7a5b52"], bonds: [4, "gable", "#5a5f86"], trading: [4, "mast", "#3f5877"], house: [2, "home", "#8c5148"],
  flats: [4, "flat", "#75564b"], shops: [4, "awning", "#4c6b70"], sites: [3, "crane", "#7d6a4a"], farm: [3, "barn", "#8a3f3a"],
  business: [5, "saw", "#5b5550"], cards: [4, "sign", "#6a4478"], cars: [3, "garage", "#51606a"], people: [3, "gable", "#77604b"],
  otherloans: [4, "mast", "#4a4f6d"], repossessed: [2, "home", "#4d4a4c"], own: [3, "flat", "#6d6a86"], rest: [4, "shed", "#4f5a58"],
};
const SPLIT = { house: 4, bundles: 4, repossessed: 4 };

function snow(d) { return '<path d="' + d + '" fill="none" stroke="#eaf1fb" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'; }
function wall(x, y, w, h, c) { return '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" fill="' + c + '"/>'; }
function shape(d, c) { return '<path d="' + d + '" fill="' + c + '"/>'; }

const ROOF = { // each returns [height above the wall, drawing with the wall's top at y = 0]
  home: (w, c) => [30, shape("M-5 0 L" + w / 2 + " -26 L" + (w + 5) + " 0Z", "#3b2a35") + wall(w - 15, -26, 7, 16, "#3b2a35") + snow("M-5 -1 L" + w / 2 + " -27 L" + (w + 5) + " -1")],
  terrace: (w, c) => [20, shape("M-2 0 L" + w / 2 + " -15 L" + (w + 2) + " 0Z", "#35263a") + snow("M-2 -1 L" + w / 2 + " -16 L" + (w + 2) + " -1")],
  gable: (w, c) => [32, shape("M-5 0 L" + w / 2 + " -28 L" + (w + 5) + " 0Z", "#33324d") + snow("M-5 -1 L" + w / 2 + " -29 L" + (w + 5) + " -1")],
  flat: (w, c) => [12, wall(-3, -7, w + 6, 7, "#2f3046") + snow("M-2 -8 H" + (w + 2))],
  shed: (w, c) => [18, shape("M-3 0 L-3 -6 L" + (w + 3) + " -14 V0Z", "#2f3b3a") + snow("M-3 -8 L" + (w + 3) + " -15")],
  bank: (w, c) => [40, shape("M-7 -8 L" + w / 2 + " -34 L" + (w + 7) + " -8Z", "#514e6b") + wall(-7, -8, w + 14, 8, "#7d7a98") + '<circle cx="' + w / 2 + '" cy="-17" r="5" fill="#ffd277"/>' + snow("M-7 -9 L" + w / 2 + " -36 L" + (w + 7) + " -9")],
  dome: (w, c) => [54, wall(w / 2 - 17, -14, 34, 14, "#77779a") + shape("M" + (w / 2 - 19) + " -14 A19 21 0 0 1 " + (w / 2 + 19) + " -14Z", "#a3a3c0") + wall(w / 2 - 1, -50, 2, 16, "#dfe6f5") + wall(-4, -5, w + 8, 5, "#a3a3c0") + snow("M" + (w / 2 - 15) + " -25 A18 18 0 0 1 " + (w / 2 + 13) + " -28")],
  clock: (w, c) => [58, wall(w / 2 - 10, -40, 20, 40, "#6a4c45") + shape("M" + (w / 2 - 13) + " -40 L" + w / 2 + " -56 L" + (w / 2 + 13) + " -40Z", "#33283a") + '<circle cx="' + w / 2 + '" cy="-27" r="6.5" fill="#fff2cf"/><path d="M' + w / 2 + ' -27 V-31.5 M' + w / 2 + ' -27 H' + (w / 2 + 3.5) + '" stroke="#222" stroke-width="1.4"/>' + snow("M-1 -2 H" + (w / 2 - 12) + " M" + (w / 2 + 12) + " -2 H" + (w + 1)) + snow("M" + (w / 2 - 12) + " -42 L" + w / 2 + " -57 L" + (w / 2 + 12) + " -42")],
  mast: (w, c) => [36, wall(w / 2 - 1, -32, 2, 32, "#8fa3c4") + '<circle cx="' + w / 2 + '" cy="-32" r="2.5" fill="#ff7a66"/>' + wall(8, -8, w - 16, 8, "#2c3a55") + snow("M-1 -1 H8 M" + (w - 8) + " -1 H" + (w + 1) + " M9 -9 H" + (w - 9))],
  awning: (w, c) => [12, wall(-3, -7, w + 6, 7, "#33484c") + snow("M-2 -8 H" + (w + 2))],
  crane: (w, c) => [74, wall(8, -62, 4, 62, "#d9a441") + wall(-4, -62, w + 14, 4, "#d9a441") + '<path d="M10 -70 L-4 -61 M10 -70 L' + (w + 8) + ' -61 M10 -70 V-60 M' + (w - 2) + ' -58 V-34" stroke="#d9a441" stroke-width="1.6" fill="none"/>' + wall(w - 7, -34, 10, 6, "#9c8a63") + snow("M-3 -64 H" + (w + 9)) + snow("M14 -1 H" + w)],
  barn: (w, c) => [40, shape("M-4 0 L4 -18 L" + w / 2 + " -31 L" + (w - 4) + " -18 L" + (w + 4) + " 0Z", "#4a2428") + snow("M-4 -1 L4 -19 L" + w / 2 + " -32 L" + (w - 4) + " -19 L" + (w + 4) + " -1")],
  saw: (w, c) => { let d = "", s = ""; const n = Math.max(2, Math.round(w / 34)), k = w / n; for (let i = 0; i < n; i++) { d += "M" + i * k + " 0 V-17 L" + (i + 1) * k + " 0Z "; s += "M" + (i * k + 1) + " -18 L" + ((i + 1) * k - 2) + " -2 "; }
    return [60, wall(w - 17, -50, 10, 50, "#463f3c") + '<g class="smoke"><circle cx="' + (w - 11) + '" cy="-56" r="5"/><circle cx="' + (w - 3) + '" cy="-63" r="7"/><circle cx="' + (w + 9) + '" cy="-69" r="8"/></g>' + shape(d, "#3f3a3a") + snow(s)]; },
  sign: (w, c) => [36, wall(4, -26, w - 8, 18, "#2a1c36") + '<rect x="4" y="-26" width="' + (w - 8) + '" height="18" fill="none" stroke="#ff9ec7" stroke-width="2"/><rect x="10" y="-21" width="' + Math.max(8, w - 20) + '" height="3" fill="#ff9ec7"/><rect x="10" y="-14" width="9" height="3" fill="#ffd277"/>' + wall(-3, -6, w + 6, 6, "#3a2646") + snow("M5 -28 H" + (w - 5))],
  garage: (w, c) => [16, shape("M-4 0 L6 -11 H" + (w - 6) + " L" + (w + 4) + " 0Z", "#2e373e") + snow("M-4 -1 L6 -12 H" + (w - 6) + " L" + (w + 4) + " -1")],
};

function foot(cat, w, y, h) {
  const door = (x, c = "#231a24") => wall(x, y, 13, h, c) + '<circle cx="' + (x + 10) + '" cy="' + (y + h / 2) + '" r="1.2" fill="#ffd277"/>';
  if (cat === "awning") { let s = ""; for (let x = 0; x < w; x += 10) s += wall(x, y - 3, Math.min(10, w - x), 8, (x / 10) % 2 ? "#e9e2d2" : "#c4574f"); return wall(5, y + 5, w - 10, h - 5, "#ffe3a3") + s; }
  if (cat === "bank" || cat === "dome") { let s = wall(-5, y + h - 4, w + 10, 4, "#a3a3c0"); for (let x = 4; x < w - 4; x += 15) s += wall(x, y - 2, 5, h - 2, "#b9b9d2"); return door(w / 2 - 6.5, "#1d1a2c") + s; }
  if (cat === "barn") return wall(w / 2 - 12, y - 2, 24, h + 2, "#5e2529") + '<path d="M' + (w / 2 - 12) + " " + (y - 2) + " l24 " + (h + 2) + " m0 -" + (h + 2) + " l-24 " + (h + 2) + '" stroke="#e8d9cf" stroke-width="1.5"/>';
  if (cat === "garage") return wall(6, y + 2, w - 12, h - 2, "#7a8993") + '<path d="M6 ' + (y + 7) + " H" + (w - 6) + " M6 " + (y + 12) + " H" + (w - 6) + '" stroke="#51606a" stroke-width="1.5"/>';
  if (cat === "crane") return '<path d="M0 ' + y + " H" + w + " M0 " + (y + h) + " L" + w + " " + y + '" stroke="#c9a865" stroke-width="1.5"/>';
  return door(w > 60 ? w / 2 - 6.5 : 7);
}

function block(cat, ids, dark) {
  const [most, roof, colour] = LOOK[cat], n = ids.length;
  const cols = Math.min(n, SPLIT[cat] ? 2 : n <= 4 ? Math.min(2, most) : n <= 9 ? Math.min(3, most) : n > 30 ? most + 2 : most), rows = Math.ceil(n / cols);
  const w = Math.max(cols * W + (cols - 1) * GX + PAD * 2, 44), h = rows * (H + GY) + PAD + 20;
  const [top, drawing] = ROOF[roof](w, colour), left = (w - cols * W - (cols - 1) * GX) / 2;
  let s = '<svg class="block" width="' + (w + 22) + '" height="' + (h + top + 2) + '" viewBox="-11 ' + -(top + 2) + " " + (w + 22) + " " + (h + top + 2) + '" aria-hidden="true">';
  s += wall(0, 0, w, h, colour) + '<rect x="' + (w - 9) + '" y="0" width="9" height="' + h + '" fill="#000" opacity=".14"/>' + drawing + foot(roof, w, h - 20, 20);
  ids.forEach((id, i) => {
    const x = left + (i % cols) * (W + GX), y = PAD + Math.floor(i / cols) * (H + GY), off = dark.has(id);
    s += '<g class="win' + (off ? " off" : "") + '" data-i="' + id + '"><rect class="hit" x="' + (x - GX / 2) + '" y="' + (y - GY / 2) + '" width="' + (W + GX) + '" height="' + (H + GY) + '"/>'
      + '<rect class="glass" x="' + x + '" y="' + y + '" width="' + W + '" height="' + H + '" rx="1"/><path class="bar" d="M' + (x + W / 2) + " " + y + "v" + H + "M" + x + " " + (y + H / 2) + "h" + W + '"/></g>';
  });
  return s + "</svg>";
}

// places: [{cat, ids, dark:Set, name, note}] in street order
export function street(places) {
  return places.map(p => {
    const size = SPLIT[p.cat] || p.ids.length, parts = [];
    for (let i = 0; i < p.ids.length; i += size) parts.push(block(p.cat, p.ids.slice(i, i + size), p.dark));
    return '<figure class="place" data-cat="' + p.cat + '"><div class="blocks">' + parts.join("") + '</div><figcaption><b>' + p.ids.length + "</b> " + p.name + (p.note ? '<small>' + p.note + "</small>" : "") + "</figcaption></figure>";
  }).join("");
}

const COATS = ["#8c5148", "#4c6b70", "#6a4478", "#7d6a4a", "#51606a", "#8a3f3a", "#5a5f86"];
export function person(i, covered) {
  const c = COATS[(i * 5) % 7], y = (i * 3) % 4;
  return '<svg viewBox="0 0 26 46" aria-hidden="true">' + (covered ? '<path d="M2 14 A11 11 0 0 1 24 14Z" fill="#ffd277"/><path d="M13 12 V24" stroke="#ffd277" stroke-width="1.5"/>' : "")
    + '<circle cx="13" cy="' + (17 + y / 2) + '" r="4.6" fill="#e6c3a5"/><path d="M8.4 ' + (16 + y / 2) + " a4.7 4.7 0 0 1 9.2 0z" + '" fill="#2b2436"/><path d="M6 42 L8 24 Q13 19.5 18 24 L20 42Z" fill="' + c + '"/><path d="M10 42v3M16 42v3" stroke="#1b1624" stroke-width="3"/></svg>';
}
