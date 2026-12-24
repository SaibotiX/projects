// Draws walking maps: the measured line, the soft ground on it, flags, and red dots once readers gave them.

const NS = "http://www.w3.org/2000/svg";
const INK = "#17301f", BLUE = "#2c6fa8", RED = "#d2321e";
const el = (tag, attributes, parent) => {
  const node = document.createElementNS(NS, tag);
  for (const key in attributes) node.setAttribute(key, attributes[key]);
  parent.append(node);
  return node;
};
const say = (text, attributes, parent) => { el("text", attributes, parent).textContent = text; };

/** The signs for the seven kinds of ground, drawn around (x, y) in blue. */
const SIGN = {
  marsh: (x, y) => `M${x - 9} ${y}h18M${x - 4} ${y}v-8M${x} ${y}v-12M${x + 4} ${y}v-8`,
  thicket: (x, y) => `M${x} ${y}v-5M${x - 6} ${y - 5}h12l-6 -9zM${x + 10} ${y}v-3M${x + 6} ${y - 3}h8l-4 -6z`,
  fog: (x, y) => `M${x - 11} ${y}q5 -5 11 0t11 0M${x - 7} ${y - 7}q5 -5 11 0t8 0`,
  valley: (x, y) => `M${x - 10} ${y - 11}l8 11h4l8 -11`,
  heath: (x, y) => `M${x - 5} ${y}l-3 -7M${x - 5} ${y}v-9M${x - 5} ${y}l3 -7M${x + 7} ${y}l-2 -5M${x + 7} ${y}l2 -5`,
  mud: (x, y) => `M${x - 9} ${y - 4}a9 4 0 1 0 18 0a9 4 0 1 0 -18 0M${x - 3} ${y - 4}h6`,
  scree: (x, y) => `M${x - 9} ${y}l4 -7l4 7zM${x + 1} ${y}l3 -5l3 5zM${x - 2} ${y - 7}l3 -5l3 5z`,
  measured: (x, y) => `M${x - 7} ${y}h14M${x - 7} ${y - 5}h9`,
};
export const signPath = (ground) => SIGN[ground](12, 15);

/** The height of the line at a place, 0 to 1. */
export function heightAt(line, share) {
  const at = Math.max(0, Math.min(1, share)) * (line.length - 1), low = Math.floor(at), rest = at - low;
  return line[low] + rest * ((line[low + 1] ?? line[low]) - line[low]);
}

/**
 * map: {title, total, height, lines, stretches, hills}; what: {
 *   at      the reader's place in words, or null
 *   layer   "height" or one of map.lines
 *   state   what readers say, from the server, or null
 *   until   share of the book that is unfolded (1 = all of it)
 *   small   no names, no numbers
 *   only    show only this kind of ground }
 */
export function drawMap(svg, map, what = {}) {
  const { at = null, layer = "height", state = null, until = 1, small = false, only = null } = what;
  svg.replaceChildren();
  const W = svg.clientWidth || 1100, H = svg.clientHeight || 370, edge = small ? 6 : 20;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const roomy = !small && W > 700;
  const top = small ? 24 : roomy ? 118 : 74, bottom = small ? H - 26 : H - (roomy ? 84 : 66);
  const line = layer === "height" ? map.height : map.lines[layer], most = layer === "height" ? 1 : Math.max(...line);
  const X = (place) => edge + (place / map.total) * (W - 2 * edge), Y = (place) => bottom - (heightAt(line, place / map.total) / most) * (bottom - top);
  const step = map.total / Math.max(60, Math.min(map.height.length * 2, W / 3)), end = map.total * until;
  const path = (from, to, down = 0) => {
    const points = [];
    for (let place = from; place < to; place += step) points.push(`${X(place).toFixed(1)} ${(Y(place) + down).toFixed(1)}`);
    points.push(`${X(to).toFixed(1)} ${(Y(to) + down).toFixed(1)}`);
    return "M" + points.join("L");
  };
  for (let k = 0; k < (small ? 2 : 5); k++) el("path", { d: path(0, end, 18 + k * 24 + k * k * 3), fill: "none", stroke: "#a9c08a", "stroke-width": 1.5 }, svg);
  el("path", { d: path(0, end), fill: "none", stroke: INK, "stroke-width": small ? 2.5 : 4, "stroke-linejoin": "round" }, svg);

  const tags = [];
  map.stretches.forEach((s, i) => {
    if (s.from >= end || (only && s.ground !== only)) return;
    const from = X(s.from), to = X(Math.min(s.to, end)), seen = state?.stage === "readers" ? state.stretches[s.id] : null;
    const pale = seen?.verdict === "walked across";
    const group = el("g", pale ? { opacity: 0.4 } : {}, svg);
    el("path", { d: path(s.from, Math.min(s.to, end), 1), fill: "none", stroke: BLUE, "stroke-width": small ? 7 : 13, "stroke-dasharray": pale ? "3 9" : "3 4" }, group);
    const gap = small ? 26 : 21, many = Math.max(1, Math.floor((to - from) / gap));
    for (let n = 0; n < (small ? many : Math.max(3, many * 2)); n++) {
      const x = small || many > 1 ? from + ((n % many) + 0.5) * ((to - from) / many) + (n >= many ? gap / 2 : 0) : (from + to) / 2 + (n - 1) * 8;
      const y = Y(((x - edge) / (W - 2 * edge)) * map.total) + (small ? 20 : 25 + (n >= many || many === 1 ? (n % 3) * 17 : 0));
      if (y < H - 3) el("path", { d: SIGN[s.ground](x, y), fill: "none", stroke: BLUE, "stroke-width": small ? 1.3 : 2 }, group);
    }
    if (!small) tags.push({ x: (from + to) / 2, low: Math.min(Y(s.from), Y((s.from + s.to) / 2), Y(Math.min(s.to, end))), text: s.name, n: i + 1, seen, pale });
  });
  for (const [i, f] of (state?.found || []).entries()) {
    const from = (f.from / 1000) * map.total, to = ((f.to + 1) / 1000) * map.total;
    el("path", { d: path(from, to, 1), fill: "none", stroke: RED, "stroke-width": 13, "stroke-dasharray": "3 6" }, svg);
    tags.push({ x: X((from + to) / 2), low: Y((from + to) / 2), text: "found by readers", n: "?", seen: { came: f.came, turned: f.turned }, found: i });
  }
  for (const h of map.hills || []) {
    if (h.at >= end || only) continue;
    const x = X(h.at), y = Y(h.at), size = small ? 0.55 : 1;
    el("path", { d: `M${x} ${y - 4}v${-34 * size}h${24 * size}l${-6 * size} ${8 * size}l${6 * size} ${8 * size}h${-24 * size}`, fill: "#ffd200", stroke: INK, "stroke-width": small ? 1.4 : 2.5 }, svg);
    if (roomy) tags.push({ x, low: y - 34, text: h.name, hill: true });
  }
  if (!small) label(svg, tags, W, roomy && until === 1);
  if (until < 1) {
    el("rect", { x: X(end), y: 0, width: W - X(end), height: H, fill: "#fff", opacity: 0.75 }, svg);
    el("path", { d: `M${X(end)} 0V${H}`, stroke: INK, "stroke-width": 2, "stroke-dasharray": "8 6" }, svg);
  }
  if (at != null) {
    el("path", { d: `M${X(at)} ${H}V${Y(at) + 6}`, stroke: RED, "stroke-width": 2, "stroke-dasharray": "5 4" }, svg);
    el("circle", { cx: X(at), cy: Y(at), r: small ? 5 : 10, fill: "#fff", stroke: RED, "stroke-width": small ? 3 : 6 }, svg);
  }
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Walking map of ${map.title}. Soft ground: ${map.stretches.map((s) => `${s.name}, from ${Math.round((100 * s.from) / map.total)} to ${Math.round((100 * s.to) / map.total)} percent`).join("; ") || "none"}.`);
  return { place: (x) => Math.max(0, Math.min(map.total - 1, ((x - edge) / (W - 2 * edge)) * map.total)) };
}

/** Numbers at every soft stretch; names above them as far as they fit without touching. */
function label(svg, tags, W, roomy) {
  const rows = [[], [], [], []];
  for (const tag of tags.filter((t) => !t.hill).concat(tags.filter((t) => t.hill))) {
    const counted = tag.seen && tag.seen.came >= 20 ? Math.round((100 * tag.seen.turned) / tag.seen.came) : null;
    if (roomy) {
      const width = tag.text.length * 7.7 + 10, x = Math.max(width / 2 + 4, Math.min(W - width / 2 - 4, tag.x));
      const row = rows.findIndex((taken, r) => 16 + r * 19 < tag.low - (tag.hill ? 6 : 40) && taken.every(([from, to]) => x + width / 2 < from || x - width / 2 > to));
      if (row >= 0) {
        rows[row].push([x - width / 2, x + width / 2]);
        const y = 18 + row * 19;
        el("path", { d: `M${tag.x} ${y + 5}V${tag.low - (tag.hill ? 2 : 22)}`, stroke: INK, "stroke-width": 1, opacity: 0.35 }, svg);
        say(tag.text, { x, y, "text-anchor": "middle", style: tag.hill ? "" : "font-weight:700", opacity: tag.pale ? 0.55 : 1 }, svg);
      } else if (tag.hill) continue;
    }
    if (tag.hill) continue;
    if (counted !== null) {
      const r = 10 + counted * 0.5;
      el("circle", { cx: tag.x, cy: tag.low - 16 - r, r, fill: RED }, svg);
      say(counted, { x: tag.x, y: tag.low - 11 - r, "text-anchor": "middle", style: "fill:#fff;font-weight:700" }, svg);
    } else {
      el("rect", { x: tag.x - 10, y: tag.low - 38, width: 20, height: 20, fill: tag.found >= 0 ? RED : BLUE }, svg);
      say(tag.n, { x: tag.x, y: tag.low - 23, "text-anchor": "middle", style: "fill:#fff;font-weight:700;font-size:14px" }, svg);
    }
  }
}
