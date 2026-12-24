// The one place that knows what a rule means. A rule is compiled to a small automaton; the same
// automata serve the fox (search for the week that gets the most), the lamb (the same search under
// the strictest reading, with an ordinary life) and the referee (a run over a day that happened).
// Time is in minutes, day 0 is Monday. A missing value (null) in a rule is something its words do
// not say, and it is read as the fox would read it.

export const DAY = 1440;
export const SAVE_MAX = 300; // the most earned time anyone is assumed to save up, in minutes
export const NIGHT = [1320, 360];
const SCHOOL = [0, 1, 2, 3, 4], WEEKEND = [5, 6];
const mod = (a, n) => ((a % n) + n) % n;
const gcd = (a, b) => (b ? gcd(b, a % b) : a);

export const hasDay = (days, d) =>
  days === 'all' || !days || (days === 'school' ? SCHOOL : days === 'weekend' ? WEEKEND : days).includes(d);

export const clone = (x) => JSON.parse(JSON.stringify(x));

// Length of one step of the search: half an hour, or less, down to five minutes, if a rule needs it.
export function grain(sheet) {
  if (sheet.scale === 'nights') return DAY;
  let g = 30;
  for (const r of sheet.rules)
    for (const k of ['amount', 'gap', 'per', 'gives', 'cap', 'from', 'until', 'to'])
      if (typeof r[k] === 'number') g = gcd(g, r[k]);
  for (const d of sheet.duties) if (d.min) g = gcd(g, d.min);
  for (const l of sheet.life) g = gcd(gcd(g, l.from), l.to);
  return Math.max(5, g);
}

const units = (minutes, g) => Math.max(1, Math.ceil(minutes / g));
const applies = (rule, kind) => kind >= 0 && (rule.what == null || rule.what === kind);

function curfewOn(rule, t) {
  const tod = mod(t, DAY), day = mod(Math.floor(t / DAY), 7);
  const until = rule.until ?? (rule.from < 360 ? 360 : DAY); // “after 1:00” means the rest of the night
  const sameDay = until > rule.from;
  let evening;
  if (tod >= rule.from && (!sameDay || tod < until)) evening = day;
  else if (!sameDay && tod < until) evening = mod(day - 1, 7);
  else return false;
  if (rule.eve) return rule.days === 'school' ? [6, 0, 1, 2, 3].includes(evening) : [4, 5].includes(evening);
  return hasDay(rule.days, evening);
}

// Each automaton: size (number of states), sig(t) (all that matters about the moment, as a small
// integer), and next(sig, action, state), which gives the new state or -1 when the rule forbids it.
function automata(sheet, g, who) {
  const nights = sheet.scale === 'nights', D = nights ? 0 : sheet.day || 0;
  const list = [];
  const newDay = (t) => mod(t - D, DAY) === 0;
  const ruleDay = (t) => mod(Math.floor((t - D) / DAY), 7);
  const newWeek = (t) => newDay(t) && ruleDay(t) === 0;
  const limits = sheet.rules.map((r, i) => [r, i]).filter(([r]) => r.t === 'limit');
  const earns = sheet.rules.map((r, i) => [r, i]).filter(([r]) => r.t === 'earn');

  // Limits and earned time belong together: an earned minute is one that no limit counts.
  const single = (rule, index) => {
    const n = Math.floor(rule.amount / g);
    if (nights && rule.rolling) return {
      rules: [index], size: 64, sig: () => 0,
      next: (sig, a, s) => {
        const on = applies(rule, a.kind);
        let count = on ? 1 : 0;
        for (let b = s; b; b >>= 1) count += b & 1;
        return on && count > n ? -1 : ((s << 1) | (on ? 1 : 0)) & 63;
      },
    };
    return {
      rules: [index], size: n + 1,
      sig: (t) => (hasDay(rule.days, ruleDay(t)) ? 1 : 0)
        + ((rule.per === 'week' ? newWeek(t) : newDay(t)) ? 2 : 0),
      next: (sig, a, s) => {
        if (sig & 2) s = 0;
        if (!(sig & 1) || !applies(rule, a.kind)) return s;
        return s >= n ? -1 : s + 1;
      },
    };
  };
  const lim = limits.map(([r, i]) => single(r, i));
  if (!earns.length) list.push(...lim);
  else {
    const [e, ei] = earns[0];
    const per = units(e.per, g), gives = units(e.gives, g), top = Math.floor((e.cap ?? SAVE_MAX) / g);
    const parts = [...lim, { size: top + 1 }, { size: per }];
    const size = parts.reduce((m, p) => m * p.size, 1);
    list.push({
      rules: [...limits.map(([, i]) => i), ei], size,
      sig: (t) => lim.reduce((m, p) => m * 4 + p.sig(t), 0) * 2 + (!e.keep && newDay(t) ? 1 : 0),
      next: (sig, a, s) => {
        const lost = sig & 1; sig >>= 1;
        const sigs = []; for (let i = lim.length - 1; i >= 0; i--) { sigs[i] = sig & 3; sig >>= 2; }
        const d = []; let rest = s;
        for (const p of parts) { d.push(rest % p.size); rest = Math.floor(rest / p.size); }
        let credit = d[lim.length], prog = d[lim.length + 1];
        if (lost) credit = prog = 0;
        if (a.duty === e.duty && a.full) { prog++; if (prog >= per) { prog = 0; credit = Math.min(top, credit + gives); } }
        let over = a.kind >= 0 && !lim.length;
        lim.forEach((p, i) => {
          const n = p.next(sigs[i], a, d[i]);
          if (n < 0) { over = true; if (sigs[i] & 2) d[i] = 0; } else d[i] = n;
        });
        if (over) { if (credit < 1) return -1; credit--; }
        d[lim.length] = credit; d[lim.length + 1] = prog;
        let out = 0; for (let i = parts.length - 1; i >= 0; i--) out = out * parts[i].size + d[i];
        return out;
      },
    });
  }

  sheet.rules.forEach((r, index) => {
    if (r.t === 'curfew')
      list.push({ rules: [index], size: 1, sig: (t) => +curfewOn(r, t), next: (sig, a) => (sig && applies(r, a.kind) ? -1 : 0) });
    if (r.t === 'ban')
      list.push({ rules: [index], size: 1, sig: (t) => +hasDay(r.days, ruleDay(t)), next: (sig, a) => (sig && applies(r, a.kind) ? -1 : 0) });
    if (r.t === 'during' && r.from != null)
      list.push({ rules: [index], size: 1,
        sig: (t) => +(mod(t, DAY) >= r.from && mod(t, DAY) < r.to),
        next: (sig, a) => (sig && applies(r, a.kind) ? -1 : 0) });
    if (r.t === 'after') {
      const duty = sheet.duties.find((d) => d.id === r.duty);
      const m = r.amount == null || duty.ask ? 1 : units(r.amount, g);
      list.push({ rules: [index], size: m + 1, init: who === 'judge' && !r.each ? m : 0,
        sig: (t) => (r.each && newDay(t) ? 1 : 0) + (r.free && !hasDay(duty.days, ruleDay(t)) ? 2 : 0),
        next: (sig, a, s) => {
          if (sig & 1) s = 0;
          if (a.duty === r.duty) s = a.full ? Math.min(m, s + 1) : r.amount == null || duty.ask ? m : s;
          return applies(r, a.kind) && s < m && !(sig & 2) ? -1 : s;
        } });
    }
    if (r.t === 'sitting') {
      const n = units(r.amount, g), h = r.gap == null ? 1 : units(r.gap, g);
      list.push({ rules: [index], size: (n + 1) * h, sig: () => 0,
        next: (sig, a, s) => {
          let run = s % (n + 1), gap = Math.floor(s / (n + 1));
          if (!applies(r, a.kind)) {
            if (run === 0) return 0;
            gap++;
            return gap >= h ? 0 : run + gap * (n + 1);
          }
          if (r.gap == null && !a.full && (a.pause || a.duty)) run = 0;
          return run >= n ? -1 : run + 1;
        } });
    }
  });
  return list;
}

// What can be done with one step. A token is one minute of something: enough for words that do
// not say how much.
function actions(sheet, g, who) {
  const named = [...new Set(sheet.rules.map((r) => r.what).filter((w) => w != null))];
  const other = sheet.kinds.findIndex((_, i) => !named.includes(i));
  const kinds = other >= 0 ? [other, ...named] : named;
  const nights = sheet.scale === 'nights';
  const list = [{ kind: -1, min: 0, dmin: 0 }];
  const used = new Set(sheet.rules.filter((r) => r.t === 'after' || r.t === 'earn').map((r) => r.duty));
  const token = new Set(sheet.rules.filter((r) => r.t === 'after').filter((r) =>
    r.amount == null || sheet.duties.find((d) => d.id === r.duty).ask).map((r) => r.duty));
  for (const k of kinds) list.push({ kind: k, min: g, dmin: 0 });
  if (!nights && sheet.rules.some((r) => r.t === 'sitting' && r.gap == null))
    for (const k of kinds) list.push({ kind: k, min: g - 1, dmin: 0, pause: true });
  for (const duty of used) {
    const ask = sheet.duties.find((d) => d.id === duty).ask;
    if (!ask) list.push({ kind: -1, min: 0, dmin: g, duty, full: true });
    if (token.has(duty)) {
      list.push({ kind: -1, min: 0, dmin: ask ? 0.01 : 1, duty });
      if (who === 'fox') for (const k of kinds) list.push({ kind: k, min: g - 1, dmin: ask ? 0.01 : 1, duty });
    }
  }
  return list;
}

function lifeAt(sheet, t, who) {
  const tod = mod(t, DAY), day = mod(Math.floor(t / DAY), 7);
  for (const l of sheet.life) if (l.days.includes(day) && tod >= l.from && tod < l.to) return l.name;
  if (who === 'lamb' && sheet.scale !== 'nights') {
    const [a, b] = sheet.sleep;
    if (a > b ? tod >= a || tod < b : tod >= a && tod < b) return 'asleep';
  }
  return null;
}

const T = 1e10, U = 1e4; // a minute of the treat outweighs any duty, a minute of duty any taste

// goal: 'week' all of it; 'day' the most from 6:00 to 6:00; 'go' the longest without a real break;
// 'night' the most between 22:00 and 6:00; {day: n} the most on that day. trace asks for the plan.
export function solve(sheet, goal, who = 'fox', trace = false) {
  const g = grain(sheet), nights = sheet.scale === 'nights';
  const start = nights ? 0 : 360, steps = nights ? 28 : (7 * DAY) / g;
  const autos = automata(sheet, g, who), acts = actions(sheet, g, who);
  const cache = autos.map(() => new Map());
  const size = autos.reduce((m, a) => m * a.size, 1), phases = goal === 'week' ? 1 : 2;
  const total = size * phases;
  if (total > 3e6) throw new Error('too many rules at once');
  let val = new Float64Array(total).fill(-Infinity), nxt = new Float64Array(total).fill(-Infinity);
  let act = [0], where = new Int32Array(total);
  val[0] = 0;
  const hist = [];
  let best = null;
  const windowAt = (t) => {
    const tod = mod(t, DAY);
    if (goal === 'day') return nights ? (mod(t / DAY, 1) === 0 ? 7 : 0) : tod === 360 ? DAY / g : 0;
    if (goal === 'night') return tod === NIGHT[0] ? (DAY - NIGHT[0] + NIGHT[1]) / g : 0;
    return 0;
  };
  // Windows of a fixed length do not overlap (days) except for seven nights, which is solved apart.
  let endAt = -1, opened = -1, fresh, from, how;
  const sizes = autos.map((a) => a.size), many = sizes.length;
  const put = (s, ai, o, v) => {
    if (nxt[o] === -Infinity) { where[o] = fresh.length; fresh.push(o); if (trace) { from.push(0); how.push(0); } }
    else if (v <= nxt[o]) return;
    nxt[o] = v; if (trace) { from[where[o]] = s; how[where[o]] = ai; }
  };
  const finish = (i) => {
    for (const s of act) if (s >= size && val[s] > (best ? best.v : -Infinity)) best = { v: val[s], i, s, start: opened };
  };
  for (let i = 0; i < steps; i++) {
    const t = start + i * g, tod = mod(t, DAY), dayNo = Math.floor((t - start) / DAY) % 7;
    if (phases === 2 && goal !== 'go') {
      if (i === endAt) { finish(i); act = act.filter((s) => { if (s < size) return true; val[s] = -Infinity; return false; }); endAt = -1; }
      const opens = goal.day != null ? (mod(t - start, DAY) === 0 && goal.day === Math.floor((t - start) / DAY) ? DAY / g : 0) : windowAt(t);
      if (opens && i + opens <= steps) {
        endAt = i + opens; opened = i;
        for (const s of act.slice()) { val[s + size] = 0; act.push(s + size); }
      }
    }
    const life = lifeAt(sheet, t, who);
    const near = Math.abs(mod(tod + 720, DAY) - 720) / 720; // 0 at midnight, 1 at noon
    const day = mod(Math.floor((t - (nights ? 0 : sheet.day || 0)) / DAY), 7);
    const sigs = autos.map((a) => a.sig(t));
    fresh = []; from = []; how = [];
    acts.forEach((a, ai) => {
      if (life && (a.kind >= 0 || a.duty)) return;
      if (who === 'lamb' && a.duty && !hasDay(sheet.duties.find((d) => d.id === a.duty).days, day)) return;
      const tab = autos.map((au, k) => {
        const key = sigs[k] * 64 + ai; let row = cache[k].get(key);
        if (!row) { row = new Int32Array(au.size); for (let s = 0; s < au.size; s++) row[s] = au.next(sigs[k], a, s); cache[k].set(key, row); }
        return row;
      });
      const gain = a.min * T - a.dmin * U + (a.kind >= 0 ? 1 - near : 0);
      const cost = -a.dmin * U, on = a.kind >= 0, bridge = nights && !!life;
      for (let j = 0; j < act.length; j++) {
        const s = act[j], phase = s >= size ? 1 : 0;
        let rest = s - phase * size, out = 0, mul = 1, ok = true;
        for (let k = 0; k < many; k++) {
          const z = sizes[k], n = tab[k][rest % z];
          if (n < 0) { ok = false; break; }
          out += n * mul; mul *= z; rest = (rest / z) | 0;
        }
        if (!ok) continue;
        if (phases === 1) put(s, ai, out, val[s] + gain);
        else if (goal === 'go') {
          if (!phase) { put(s, ai, out, val[s] + cost); if (on) put(s, ai, out + size, val[s] + gain); }
          else if (on || bridge) put(s, ai, out + size, val[s] + (bridge ? T * g : gain));
        } else put(s, ai, out + phase * size, phase ? val[s] + gain : val[s] + cost);
      }
    });
    if (trace) hist.push({ states: Int32Array.from(fresh), from: Int32Array.from(from), how: Uint8Array.from(how) });
    for (const s of act) val[s] = -Infinity;
    [val, nxt] = [nxt, val]; act = fresh;
    if (goal === 'go') finish(i + 1);
  }
  if (goal === 'week') for (const s of act) if (val[s] > (best ? best.v : -Infinity)) best = { v: val[s], i: steps, s };
  if (goal !== 'week' && goal !== 'go' && endAt === steps) finish(steps);
  if (!best || best.v < T / 2) return { minutes: 0, duty: 0, g, plan: trace ? [] : null };
  const minutes = Math.ceil((best.v - 1e4) / T);
  const duty = Math.max(0, Math.round((minutes * T - best.v) / U));
  if (!trace) return { minutes, duty, g };
  const plan = [];
  let s = best.s, first = null;
  for (let i = best.i - 1; i >= 0; i--) {
    if (i === best.start - 1 && goal !== 'go') { s -= size; first = i + 1; }
    const h = hist[i], at = h.states.indexOf(s);
    plan[i] = { t: start + i * g, len: g, ...acts[h.how[at]], life: lifeAt(sheet, start + i * g, who) };
    const inside = s >= size;
    s = h.from[at];
    if (goal === 'go' && inside && s < size) first ??= i;
  }
  return { minutes, duty, g, plan, first: goal === 'week' ? 0 : first ?? 0, last: best.i };
}

// The four questions put to every sheet. For whole nights: four weeks, any seven nights, one go.
export function measure(sheet, trace = false) {
  const nights = sheet.scale === 'nights';
  const out = { week: solve(sheet, 'week', 'fox', trace), go: solve(sheet, 'go', 'fox', trace) };
  if (!nights) { out.day = solve(sheet, 'day', 'fox', trace); out.night = solve(sheet, 'night', 'fox', trace); }
  return out;
}

export function lamb(sheet) {
  const s = strict(sheet);
  if (s.scale === 'nights') return { week: solve(s, 'week', 'lamb', true), days: null };
  return { week: solve(s, 'week', 'lamb', true),
    days: [0, 1, 2, 3, 4, 5, 6].map((d) => solve(s, { day: d }, 'lamb').minutes) };
}

export const nightEnd = (from) => (from < 420 ? 360 : 420);

// Everything the words of a sheet leave open, each with the smallest addition that closes it.
export function points(sheet) {
  const out = [], nights = sheet.scale === 'nights';
  const daily = sheet.rules.some((r) => (r.t === 'limit' && (r.per === 'day' || r.days !== 'all')) || (r.t === 'after' && r.each));
  if (!nights && daily && !sheet.day) out.push({ id: 'day', rule: -1, close: (s) => { s.day = 360; } });
  sheet.rules.forEach((r, i) => {
    const add = (id, close, more = {}) => out.push({ id, rule: i, close: (s) => close(s.rules[i], s), ...more });
    if (r.what != null) add('kind', (q) => { q.what = null; });
    if (r.t === 'limit' && nights && r.per === 'week' && !r.rolling) add('rolling', (q) => { q.rolling = true; });
    if (r.t === 'curfew' && r.until == null) add('until', (q) => { q.until = nightEnd(q.from); });
    if (r.t === 'curfew' && r.days === 'school' && !r.eve) add('eve', (q) => { q.eve = true; });
    if (r.t === 'after') {
      const duty = sheet.duties.find((d) => d.id === r.duty);
      if (r.amount == null && !duty.ask) add('amount', (q) => { q.amount = duty.min; });
      if (!r.each) add('each', (q) => { q.each = true; });
    }
    if (r.t === 'sitting' && r.gap == null) add('gap', (q, s) => { q.gap = nights ? 3 * DAY : s.gapHint || 15; });
    if (r.t === 'earn' && r.cap == null && r.keep) add('keep', (q) => { q.keep = false; });
    if (r.t === 'during' && r.from == null) add('from', (q) => { [q.from, q.to] = q.usual; });
  });
  return out;
}

export function closed(sheet, list) {
  const s = clone(sheet);
  for (const p of list) p.close(s);
  return s;
}

export const strict = (sheet) => closed(sheet, points(sheet));

// Less than five minutes is the cost of a token, not a gap.
const FIELDS = ['week', 'day', 'go', 'night'];
export function effect(before, after) {
  const e = {};
  for (const f of FIELDS) if (before[f] && after[f].minutes <= before[f].minutes - 5) e[f] = [before[f].minutes, after[f].minutes];
  if (after.week.duty > before.week.duty && after.week.minutes) e.duty = [before.week.duty, after.week.duty];
  return e;
}

// Which gap in the words is worth how much: close one alone and measure again. A gap that is
// worth nothing alone, but would be if all others were closed, stands behind another one.
export function holes(sheet, now = measure(sheet), mine = () => true) {
  const list = points(sheet), out = [];
  const all = closed(sheet, list), base = list.length > 1 ? measure(all) : null;
  for (const [n, p] of list.entries()) {
    if (!mine(n)) continue;
    let e = effect(now, measure(closed(sheet, [p]))), behind = false;
    if (!Object.keys(e).length && base) {
      e = effect(measure(closed(sheet, list.filter((q) => q !== p))), base);
      behind = true;
    }
    out.push({ id: p.id, rule: p.rule, effect: e, behind });
  }
  return out;
}

// The referee: a day (or four weeks) that happened, as one entry per step of g minutes:
// {kind, duty}. What came before is unknown, so a duty without a day of its own counts as done once
// before. Gives, for each rule, the first moment at which it was broken.
export function run(sheet, happened, t0, g) {
  const autos = automata(sheet, g, 'judge'), broken = {};
  const state = autos.map((a) => a.init ?? 0);
  happened.forEach((h, i) => {
    const a = { kind: h.kind ?? -1, duty: h.duty, full: !!h.duty, min: 0, dmin: 0 };
    autos.forEach((au, k) => {
      const sig = au.sig(t0 + i * g);
      let n = au.next(sig, a, state[k]);
      if (n < 0) {
        for (const r of au.rules) if (sheet.rules[r].t !== 'earn' || au.rules.length === 1) broken[r] ??= t0 + i * g;
        n = au.next(sig, { kind: -1 }, state[k]);
      }
      state[k] = n;
    });
  });
  return broken;
}

// allowed: no reading forbids it. broken: every reading does. depends: the words do not settle it,
// and 'on' names the gaps that decide.
export function judge(sheet, happened, t0, g) {
  const loose = run(sheet, happened, t0, g), list = points(sheet);
  const tight = run(strict(sheet), happened, t0, g);
  return sheet.rules.map((r, i) => {
    if (loose[i] != null) return { verdict: 'broken', at: loose[i] };
    if (tight[i] == null) return { verdict: 'allowed' };
    const on = list.filter((p) => (p.rule === i || p.rule === -1) && run(closed(sheet, [p]), happened, t0, g)[i] != null)
      .map((p) => p.id);
    return { verdict: 'depends', at: tight[i], on: on.length ? on : list.filter((p) => p.rule === i || p.rule === -1).map((p) => p.id) };
  });
}

// Rules a sheet does not have and whose absence the fox enjoys, each with what it would change.
export function missing(sheet, now) {
  if (sheet.scale === 'nights') return [];
  const has = (t) => sheet.rules.some((r) => r.t === t), out = [];
  const tries = [];
  if (!has('curfew') && now.night.minutes > 0 && sheet.scene !== 'parking')
    tries.push({ t: 'curfew', what: null, from: 1260, until: 420, days: 'all' });
  if (!has('limit') && now.day.minutes > 240) tries.push({ t: 'limit', what: null, amount: 120, per: 'day', days: 'all' });
  if (!has('sitting') && now.go.minutes > 120) tries.push({ t: 'sitting', what: null, amount: 60, gap: 15 });
  for (const rule of tries) {
    const e = effect(now, measure({ ...sheet, rules: [...sheet.rules, rule] }));
    if (Object.keys(e).length) out.push({ rule, effect: e });
  }
  return out;
}

// Days on which somebody who does everything properly gets nothing, and the rules that cause it.
export function punished(sheet, days) {
  const zero = days ? [0, 1, 2, 3, 4, 5, 6].filter((d) => !days[d]) : [];
  if (!zero.length) return [];
  const causes = zero.map(() => []);
  sheet.rules.forEach((r, i) => {
    const s = strict({ ...clone(sheet), rules: clone(sheet).rules.filter((_, k) => k !== i) });
    zero.forEach((d, k) => { if (solve(s, { day: d }, 'lamb').minutes) causes[k].push(i); });
  });
  return zero.map((day, k) => ({ day, rules: causes[k],
    free: causes[k].find((i) => { const r = sheet.rules[i]; return r.t === 'after' && !r.free && !hasDay(sheet.duties.find((d) => d.id === r.duty).days, day); }) }));
}
