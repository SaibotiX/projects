// Arithmetic only. Rows are arrays; `columns` in all.json.gz names their fields.
export const CATS = ["cash","overnight","treasury","bundles","towns","bonds","trading","house","flats","shops",
  "sites","farm","business","cards","cars","people","otherloans","repossessed","own","rest"];
export const LATE = ["house","sites","flats","shops","farm","business","cards","cars","people"];

export function toObject(columns, row) {
  return Object.fromEntries(columns.map((c, i) => [c, row[i]]));
}

// Shares that add up to `whole`, rounded by largest remainders.
export function hundred(parts, whole = 100) {
  const sum = parts.reduce((a, b) => a + b, 0);
  if (sum <= 0) return parts.map(() => 0);
  const exact = parts.map(p => p / sum * whole), out = exact.map(Math.floor);
  const order = exact.map((e, i) => i).sort((a, b) => (exact[b] - out[b]) - (exact[a] - out[a]) || a - b);
  let missing = whole - out.reduce((a, b) => a + b, 0);
  for (const i of order) { if (missing-- <= 0) break; out[i]++; }
  return out;
}

// The town of one report: how many of the hundred are where, and how many of those are dark.
export function town(row) {
  const counts = hundred(CATS.map(c => row[c]));
  const n = Object.fromEntries(CATS.map((c, i) => [c, counts[i]]));
  const late = LATE.map(c => row["late_" + c] || 0), total = Math.round(late.reduce((a, b) => a + b, 0) / 100);
  const share = hundred(late, total);
  const dark = Object.fromEntries(CATS.map(c => [c, 0]));
  LATE.forEach((c, i) => { dark[c] = Math.min(share[i], n[c]); });
  return { n, dark, small: CATS.filter(c => n[c] === 0 && row[c] > 0) };
}

// Which of several spans the k-th of n falls into, if they are spread as the report says.
export function pick(weights, k, n) {
  const sum = weights.reduce((a, b) => a + b, 0);
  if (!sum) return -1;
  let mark = (k + 0.5) / n * sum;
  for (let i = 0; i < weights.length; i++) { mark -= weights[i]; if (mark < 0) return i; }
  return weights.length - 1;
}

// A queue of a hundred, each with one hundredth of all deposits. Paid first from cash, then from what was
// lent for a night, then from bonds: those already counted at today's price, then those that are not.
export function queue({ deposits, cash, overnight, securities, held = 0, heldPrice = null, equity }) {
  const each = deposits / 100, hidden = heldPrice === null ? null : held - heldPrice;
  const open = Math.max(0, securities - held), locked = heldPrice === null ? held : heldPrice;
  const ends = [cash, cash + overnight, cash + overnight + open, cash + overnight + open + locked]
    .map(x => each > 0 ? Math.floor(Math.min(100, x / each) + 1e-9) : 100);
  const at = place => {
    const stage = ends.findIndex(e => place <= e);
    const sold = Math.max(0, Math.min(locked, place * each - (cash + overnight + open)));
    const loss = hidden === null ? null : locked ? hidden * sold / locked : 0;
    return { stage: stage < 0 ? 4 : stage, loss, ownersLeft: loss === null ? null : equity - loss };
  };
  let broke = null;
  if (hidden !== null && hidden > equity) for (let p = 1; p <= 100; p++) if (at(p).ownersLeft < 0) { broke = p; break; }
  return { ends, hidden, at, broke };
}

// What is known about bonds meant to be kept. Before 1994 reports do not set them apart, and until 2011
// savings banks did not name their price, so sums over all banks of those years would show a false loss.
export function heldBonds(r, everybody) {
  if (r.date < 19940000) return { held: r.SC, heldPrice: r.SC ? null : 0 };
  const known = everybody ? r.date > 20120000 : r.SCHF > 0 || r.SCHA === 0;
  return { held: r.SCHA, heldPrice: known ? r.SCHF : null };
}

// Where each hundred cents went that came in.
export function dollar({ interest, fees, toDepositors, toLenders, staff, running, badLoans, profit }) {
  const income = interest + fees;
  if (income <= 0) return null;
  const tax = income - toDepositors - toLenders - staff - running - badLoans - profit;
  const cents = x => x / income * 100;
  return { income, parts: { toDepositors: cents(toDepositors), toLenders: cents(toLenders), staff: cents(staff),
    running: cents(running), badLoans: cents(badLoans), tax: cents(tax), profit: cents(profit) } };
}

// accounts: {bank, name, amount, owners}. One bank counts once, whatever is printed on the card.
export function cover(accounts, limit, jointApart) {
  const groups = new Map();
  for (const a of accounts) {
    if (!(a.amount > 0)) continue;
    const joint = jointApart && a.owners > 1, key = a.bank + (joint ? "+" : "");
    const g = groups.get(key) || { bank: a.bank, joint, names: new Set(), mine: 0 };
    g.names.add(a.name); g.mine += a.amount / a.owners; groups.set(key, g);
  }
  return [...groups.values()].map(g => ({ ...g, names: [...g.names], covered: Math.min(g.mine, limit), open: Math.max(0, g.mine - limit) }));
}

export function fold(s) {
  return s.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/&/g, " and ")
    .replace(/[^a-z0-9. ]+/g, "").replace(/\s+/g, " ").trim();
}

// entries: {keys: [folded text], size, status}. Living banks first, whole beginnings before middles, then size.
export function search(entries, text, limit = 12) {
  const q = fold(text);
  if (q.length < 2) return [];
  const words = q.split(" "), hits = [];
  for (const e of entries) {
    let best = 9;
    for (let i = 0; i < e.keys.length; i++) {
      const k = e.keys[i];
      if (!words.every(w => k.includes(w))) continue;
      best = Math.min(best, (k === q ? 0 : k.startsWith(q) ? 1 : (" " + k).includes(" " + q) ? 2 : 4) + (i ? 0.5 : 0));
    }
    if (best < 9) hits.push([best + (e.status ? 1.6 : 0), e]);
  }
  return hits.sort((a, b) => a[0] - b[0] || b[1].size - a[1].size).slice(0, limit).map(h => h[1]);
}

const SMALL = new Set(["of","and","the","for","in","at"]);
const LOUD = new Set(["FSB","F.S.B.","NA","N.A.","USA","SSB","FA","F.A.","NT","SB","UMB","BMO","HSBC","TD","PNC","BB","II","III","US","U.S.","NB"]);
export function title(name) {
  if (/[a-z]/.test(name)) return name;
  return name.split(" ").map((w, i) => LOUD.has(w.replace(/,$/, "")) ? w : i && SMALL.has(w.toLowerCase()) ? w.toLowerCase()
    : w.toLowerCase().replace(/(^|[-&'(.])([a-z])/g, (m, a, b) => a === "'" ? m : a + b.toUpperCase())).join(" ");
}
