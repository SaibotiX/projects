// Everything that is said: a rule as a sentence with places to change, a typed sentence back to a
// rule, and what the fox makes of each gap.
import { DAY, hasDay, nightEnd } from './engine.js';

export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export const clock = (m) => {
  const t = ((m % DAY) + DAY) % DAY;
  return t === 0 ? 'midnight' : `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`;
};
export function span(m, nights) {
  if (nights === 'home') { const d = Math.round(m / DAY); return d === 1 ? '1 day' : `${d} days`; }
  if (nights) { const d = Math.round(m / DAY); return d === 1 ? '1 night' : `${d} nights`; }
  const h = Math.floor(m / 60), r = Math.round(m % 60);
  if (!h) return r === 1 ? '1 minute' : `${r} minutes`;
  const hours = h === 1 ? '1 hour' : `${h} hours`;
  return r ? `${hours} ${r} min` : hours;
}
export const unitOf = (sheet) => (sheet.scale !== 'nights' ? false : sheet.scene === 'home' ? 'home' : true);
export const uncap = (s) => s.charAt(0).toLowerCase() + s.slice(1);
export const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const nounOf = (sheet, r) => (r.what == null ? sheet.noun : sheet.kinds[r.what]);
const dutyOf = (sheet, r) => sheet.duties.find((d) => d.id === r.duty);

const withValue = (list, v) => (list.includes(v) || v == null ? list : [...list, v].sort((a, b) => a - b));
const AMOUNTS = [15, 30, 45, 60, 90, 120, 150, 180, 240, 300];
const opts = (list, text) => list.map((value) => ({ value, text: text(value) }));
const times = (v) => opts(withValue(Array.from({ length: 48 }, (_, i) => i * 30), v), clock);
const DAYSETS = [['all', 'on all days'], ['school', 'on school days'], ['weekend', 'at weekends']]
  .map(([value, text]) => ({ value, text }));
const DAYSETS_WORK = [['all', 'on all days'], ['school', 'on working days'], ['weekend', 'at weekends']]
  .map(([value, text]) => ({ value, text }));

// A sentence as a list of: a string; {key, value, options} for a place to change; {add} for words
// that close a gap, which may hold places of their own.
export function sentence(sheet, r) {
  const u = unitOf(sheet), nights = !!u;
  const amount = (key, v = r[key], list = AMOUNTS) => nights
    ? { key, value: v, options: opts([1, 2, 3, 4, 5, 6, 7].map((n) => n * DAY), (m) => span(m, u)) }
    : { key, value: v, options: opts(withValue(list, v), (m) => span(m)) };
  const what = { key: 'what', value: r.what, options: [{ value: null, text: sheet.noun },
    ...sheet.kinds.map((k, value) => ({ value, text: k })).filter((o) => o.text !== sheet.noun)] };
  const none = { ...what, options: what.options.map((o) => ({ ...o, text: o.text.replace(/^(the|a|an) /, '') })) };
  const days = { key: 'days', value: r.days, options: sheet.scene === 'screens' ? DAYSETS : DAYSETS_WORK };
  const duty = { key: 'duty', value: r.duty, options: sheet.duties.filter((d) => r.t !== 'earn' || !d.ask)
    .map((d) => ({ value: d.id, text: d.name })) };
  switch (r.t) {
    case 'limit': return [what, 'at most', amount('amount'),
      { key: 'per', value: r.per, options: [...(nights ? [] : [{ value: 'day', text: 'a day' }]), { value: 'week', text: 'a week' }] },
      ...(nights ? [] : [days]), ...(r.rolling ? [{ add: ['counted over any seven days in a row'], id: 'rolling' }] : [])];
    case 'curfew': return ['No', none, 'after', { key: 'from', value: r.from, options: times(r.from) },
      ...(r.until != null ? [{ add: ['until', { key: 'until', value: r.until, options: times(r.until) }], id: 'until' }] : []), days,
      ...(r.eve ? [{ add: [r.days === 'weekend' ? 'which means Friday and Saturday evening' : 'which means the evening before one'], id: 'eve' }] : [])];
    case 'after': return dutyOf(sheet, r).ask
      ? [what, 'only with', duty, ...(r.each ? [{ add: ['and a yes is good for one day'], id: 'each' }] : [])]
      : [what, 'only after', duty,
        ...(r.amount != null ? [{ add: ['of at least', amount('amount')], id: 'amount' }] : []),
        ...(r.each ? [{ add: ['on the same day'], id: 'each' }] : []),
        ...(r.free ? [{ add: [', and on days without any it counts as done'], id: 'free' }] : [])];
    case 'sitting': return [what, 'at most', amount('amount'), nights ? 'in a row' : 'at a time',
      ...(r.gap != null ? [{ add: ['with at least', amount('gap', r.gap, [5, 10, 15, 30, 60, 120]), 'in between'], id: 'gap' }] : [])];
    case 'earn': return ['Every', amount('per'), 'of', duty, 'earns', amount('gives'), `of ${sheet.noun}`,
      ...(r.cap != null ? [{ add: ['up to', amount('cap'), 'saved'], id: 'keep' }] : []),
      ...(!r.keep ? [{ add: ['to be used on the same day'], id: 'keep' }] : [])];
    case 'during': return ['No', none, 'during', r.event,
      ...(r.from != null ? [{ add: ['which is from', { key: 'from', value: r.from, options: times(r.from) }, 'to',
        { key: 'to', value: r.to, options: times(r.to) }], id: 'from' }] : [])];
    case 'ban': return ['No', none, 'on', { key: 'days', value: r.days[0], list: true, options: DAYS.map((text, value) => ({ value, text })) }];
  }
}

export function plain(sheet, r) {
  const say = (p) => typeof p === 'string' ? p : p.add ? p.add.map(say).join(' ')
    : p.key === 'days' && p.value === 'all' ? '' : p.options.find((o) => o.value === p.value).text;
  return cap(sentence(sheet, r).map(say).filter(Boolean).join(' ').replace(/ ,/g, ',')) + '.';
}
export const dayNote = (sheet) => (sheet.day ? 'A day begins at 6:00, when people get up, not at midnight.' : null);

// For each gap: the words that leave it open, what the fox says, and the words that close it.
export function gap(sheet, hole) {
  const r = sheet.rules[hole.rule], u = unitOf(sheet);
  switch (hole.id) {
    case 'day': return { quote: 'a day', fox: 'A day ends at midnight. What I had before it and what I have after it are two different days.',
      mend: 'A day begins at 6:00, when people get up' };
    case 'until': return { quote: `after ${clock(r.from)}`, fox: `At midnight it is not after ${clock(r.from)} any more. It is very early in the morning.`, mend: `… until ${clock(nightEnd(r.from))}` };
    case 'eve': return r.days === 'weekend'
      ? { quote: 'at weekends', fox: 'Friday is not the weekend, so Friday evening is not in this rule.', mend: '… which means Friday and Saturday evening' }
      : { quote: sheet.scene === 'screens' ? 'on school days' : 'on working days', fox: 'Sunday is not one of them. So Sunday evening is free, whatever comes on Monday.', mend: '… which means the evening before one' };
    case 'amount': return { quote: `after ${dutyOf(sheet, r).name}`, fox: `I did one minute of it. That was ${dutyOf(sheet, r).name}, and this is after it.`, mend: `… of at least ${span(dutyOf(sheet, r).min)}` };
    case 'each': return dutyOf(sheet, r).ask
      ? { quote: 'a yes', fox: 'I got a yes on Monday. Nobody said when it runs out.', mend: '… and a yes is good for one day' }
      : { quote: `only after ${dutyOf(sheet, r).name}`, fox: 'I did it on Monday. Everything since then is after it.', mend: '… on the same day' };
    case 'gap': return u ? { quote: 'in a row', fox: 'One night elsewhere, and a new row begins.', mend: `… with at least ${span(3 * DAY, u)} in between` }
      : { quote: 'at a time', fox: sheet.scene === 'parking' ? 'I drove once round the block. That was one time, and this is the next.' : 'I stood up for one minute. That was one time, and this is the next.', mend: `… with at least ${span(sheet.gapHint || 15)} in between` };
    case 'kind': return { quote: sheet.kinds[r.what], fox: `This is not ${sheet.kinds[r.what]}. This is ${sheet.kinds.find((_, i) => i !== r.what) ?? 'something else'}.`, mend: `Say “${sheet.noun}” instead` };
    case 'keep': return { quote: 'earns', fox: 'I save it up. Then I spend it all in one go.', mend: '… to be used on the same day' };
    case 'from': return { quote: `during ${r.event}`, fox: `I ate in one minute. Then ${r.event} was over.`, mend: `… which is from ${clock(r.usual[0])} to ${clock(r.usual[1])}` };
    case 'rolling': return { quote: 'a week', fox: 'A week ends on Sunday. The end of this one and the start of the next stand side by side.', mend: '… counted over any seven days in a row' };
  }
}

export const MEASURES = {
  week: (s) => (s.scale === 'nights' ? 'in four weeks' : 'in a week'), day: () => 'from one morning to the next',
  go: () => 'without a real break', night: () => 'between 22:00 and 6:00', duty: () => 'of duty done in the whole week',
};

const NUM = { a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12,
  fifteen: 15, twenty: 20, thirty: 30, 'forty-five': 45, forty: 40, sixty: 60, ninety: 90 };
const N = `(\\d+(?:[.,]\\d+)?|${Object.keys(NUM).sort((a, b) => b.length - a.length).join('|')})`;
const num = (s) => NUM[s] ?? parseFloat(s.replace(',', '.'));

export function readAmount(s, nights) {
  s = s.toLowerCase();
  let m;
  if (nights) { m = s.match(new RegExp(`\\b${N}\\s*(?:nights?|days?|times?)\\b`)); return m ? Math.round(num(m[1])) * DAY : null; }
  if (/\bhalf an hour\b|\bhalf-hour\b/.test(s) && !/and a half/.test(s)) return 30;
  if ((m = s.match(new RegExp(`\\b${N}\\s+and a half\\s+hours?`)))) return num(m[1]) * 60 + 30;
  if (/\b(an|one|1) hour and a half\b/.test(s)) return 90;
  if ((m = s.match(new RegExp(`\\b${N}\\s*(?:hours?|hrs?|h)\\b(?:\\s*(?:and\\s*)?${N}\\s*(?:minutes?|mins?|m)?\\b)?`))))
    return Math.round(num(m[1]) * 60 + (m[2] ? num(m[2]) : 0));
  if ((m = s.match(new RegExp(`\\b${N}\\s*(?:minutes?|mins?)\\b`)))) return Math.round(num(m[1]));
  return null;
}
export function readClock(s) {
  s = s.toLowerCase();
  if (/midnight/.test(s)) return 0;
  if (/\bnoon\b/.test(s)) return 720;
  const m = s.match(new RegExp(`\\b${N}(?:[:.](\\d\\d))?\\s*(a\\.?m|p\\.?m|o.?clock)?(?:\\s*in the (morning|evening|afternoon)|\\s*at (night))?`));
  if (!m) return null;
  let h = Math.floor(num(m[1])); const min = m[2] ? +m[2] : 0;
  if (h > 24 || min > 59) return null;
  const pm = /^p/.test(m[3] || '') || /evening|afternoon/.test(m[4] || '') || m[5];
  const am = /^a/.test(m[3] || '') || m[4] === 'morning';
  if (pm && h < 12) h += 12;
  if (am && h === 12) h = 0;
  return { t: (h % 24) * 60 + min, sure: !!(pm || am || m[2] || h > 12) };
}

// Reads one typed sentence. Gives {rule} or {why}, in words the writer can act on.
export function read(text, sheet) {
  const s = ' ' + text.toLowerCase().replace(/[’']/g, '’').replace(/[.!]+\s*$/, '').replace(/\s+/g, ' ') + ' ';
  const nights = sheet.scale === 'nights';
  if (!text.trim()) return { why: 'Write one rule, or pick a kind of rule below.' };
  const bare = (w) => w.toLowerCase().replace(/^(the|a|an) /, '');
  const has = (w) => w && s.includes(bare(w));
  const named = sheet.kinds.filter((k) => bare(k) !== bare(sheet.noun) && has(k)).sort((a, b) => b.length - a.length)[0];
  const kind = sheet.kinds.indexOf(named);
  const what = kind >= 0 && !has(sheet.noun) ? kind : null;
  const days = /school (days?|nights?)|weekdays?|working days?|work days?/.test(s) ? 'school' : /weekends?/.test(s) ? 'weekend' : 'all';
  const duty = sheet.duties.find((d) => !d.ask && has(d.name.split(' ').pop()));
  const ask = sheet.duties.find((d) => d.ask);
  const amounts = [...s.matchAll(/(\S+ ){0,4}?(\S*\d\S*|\S+)?\s*(half an hour|hours?|hrs?|minutes?|mins?|h|nights?|days?)\b/g)];
  const knows = has(sheet.noun) || kind >= 0 || (sheet.words || []).some(has);
  let m;
  if (!nights && (m = s.match(/^ (?:every|each|for)(?: every)? (.*?) (?:earns?|gives?|gets?|buys?|is worth) (.*)$/))) {
    if (!duty) return { why: noDuty(sheet) };
    const per = readAmount(m[1]) ?? duty.min, gives = readAmount(m[2]);
    if (gives == null) return { why: 'I did not find how much time it earns. Try “30 minutes”.' };
    return ok({ t: 'earn', duty: duty.id, per, gives, cap: null, keep: !/same day/.test(m[2]) });
  }
  if (!knows) return { why: `This sheet is about ${sheet.noun}${sheet.kinds.length > 1 ? ` (${sheet.kinds.join(', ')})` : ''}, and I did not find that in the sentence.` };
  if (nights) {
    const d = DAYS.findIndex((x) => s.includes(x.toLowerCase()));
    if (/^ (no|never|not)\b| not on /.test(s) && d >= 0) return ok({ t: 'ban', what, days: [d] });
    const amount = readAmount(s, true);
    if (amount == null) return { why: 'I did not find a number of nights or days. Try “at most 3 nights a week”.' };
    if (amount > 7 * DAY || amount < DAY) return { why: 'I can count from one to seven.' };
    const rolling = /any (seven|7) days/.test(s);
    if (!rolling && /in a row|at a time|running|consecutive|at once/.test(s)) return ok({ t: 'sitting', what, amount, gap: readAmount(s.split(/\bwith\b/)[1] || '', true) });
    return ok({ t: 'limit', what, amount, per: 'week', days: 'all', ...(rolling ? { rolling } : {}) });
  }
  if (ask && /(\byes\b|permission|\bask|allows?\b|says so)/.test(s)) return ok({ t: 'after', what, duty: ask.id, amount: null, each: /each|every|daily|one day/.test(s) });
  if ((m = s.match(/(?:during|while eating|at) (breakfast|lunch|dinner|supper|meals?|the table)/))) {
    const event = m[1] === 'the table' || /^meal/.test(m[1]) ? 'dinner' : m[1];
    const usual = { breakfast: [420, 450], lunch: [750, 795] }[event] || [1110, 1155];
    const between = s.match(/ from (.*?) to (.*)$/), a = between && readClock(between[1]), b = between && readClock(between[2]);
    return ok({ t: 'during', what, event, usual, ...(a?.sure && b?.sure && b.t > a.t ? { from: a.t, to: b.t } : { from: null, to: null }) });
  }
  if (duty && /\b(after|until|till|before|unless|first|once|when|without)\b/.test(s)) {
    return ok({ t: 'after', what, duty: duty.id, amount: readAmount(s), each: /same day|each day|every day|daily|that day/.test(s) });
  }
  if (/\b(at a time|in one go|in a row|at once|without a break|break|at a stretch|sitting)\b/.test(s)) {
    const parts = s.split(/\b(?:then|with|break of|followed by)\b/), amount = readAmount(parts[0]);
    if (amount == null) return { why: 'I did not find for how long at a time. Try “at most 1 hour at a time”.' };
    return ok({ t: 'sitting', what, amount, gap: parts.length > 1 ? readAmount(parts.slice(1).join(' ')) : null });
  }
  if ((m = s.match(/\b(?:after|past|from|later than) (.*?)(?: (?:until|till|to) (.*))?$/)) && /\b(no|not|never|off|nothing|don’t)\b/.test(s)) {
    const a = readClock(m[1]), b = m[2] ? readClock(m[2]) : null;
    if (a == null) return { why: 'I did not find the time of day. Try “after 21:00” or “after 9 pm”.' };
    const from = a === 0 ? 0 : a.t + (!a.sure && a.t < 720 && a.t >= 300 ? 720 : 0);
    const until = b == null ? null : b === 0 ? 0 : b.t ?? b;
    return ok({ t: 'curfew', what, from, until: until === 0 ? null : until, days, ...((/nights?\b/.test(s) && days === 'school') || /which means/.test(s) ? { eve: true } : {}) });
  }
  const amount = readAmount(s);
  if (amount != null) return ok({ t: 'limit', what, amount, per: /\b(a|per|each|every|the) week\b|weekly/.test(s) ? 'week' : 'day', days });
  return { why: 'I cannot make a rule of this. I can count time, clocks, breaks, duties and rewards; “sensibly” and “not too much” I cannot. Pick a kind of rule below.' };

  function ok(rule) {
    for (const k of ['amount', 'gap', 'per', 'gives', 'from', 'until', 'to']) if (typeof rule[k] === 'number' && !nights) rule[k] = Math.round(rule[k] / 5) * 5;
    for (const k of ['amount', 'per', 'gives', 'gap']) if (typeof rule[k] === 'number' && (rule[k] < 5 || (!nights && rule[k] > 7 * DAY))) return { why: 'I can work with five minutes or more.' };
    return { rule };
  }
}
const noDuty = (sheet) => { const list = sheet.duties.filter((d) => !d.ask).map((d) => d.name);
  return list.length ? `I know these duties here: ${list.join(', ')}. You can add others under “The ordinary week”.` : 'There are no duties on this sheet. Add one under “The ordinary week”.'; };

// The kinds of rule one can add without typing.
export function shapes(sheet) {
  const d = sheet.duties.find((x) => !x.ask), ask = sheet.duties.find((x) => x.ask);
  if (sheet.scale === 'nights') return [
    ['So much a week', { t: 'limit', what: null, amount: 3 * DAY, per: 'week', days: 'all' }],
    ['So much in a row', { t: 'sitting', what: null, amount: 3 * DAY, gap: null }],
    ['Not on a certain day', { t: 'ban', what: null, days: [2] }]];
  return [
    ['So much a day', { t: 'limit', what: null, amount: 120, per: 'day', days: 'all' }],
    ['Not after a time', { t: 'curfew', what: null, from: 1260, until: null, days: 'all' }],
    ['So long at a time', { t: 'sitting', what: null, amount: 60, gap: null }],
    ...(d ? [['Only after a duty', { t: 'after', what: null, duty: d.id, amount: null, each: false }]] : []),
    ...(ask ? [['Only with a yes', { t: 'after', what: null, duty: ask.id, amount: null, each: false }]] : []),
    ...(d && !sheet.rules.some((r) => r.t === 'earn') ? [['Earned by a duty', { t: 'earn', duty: (sheet.duties.find((x) => x.id === 'reading') || d).id, per: 30, gives: 30, cap: null, keep: true }]] : []),
    ['Not during dinner', { t: 'during', what: null, event: 'dinner', from: null, to: null, usual: [1110, 1155] }]];
}

// The fox's day, told from the plan, one line per thing that happens.
export function tell(sheet, plan) {
  const lines = [], u = unitOf(sheet); let open = null, count = 0;
  const day = (t) => DAYS[Math.floor(t / DAY) % 7];
  if (u) return null;
  const limit = sheet.rules.find((r) => r.t === 'limit' && r.per === 'day');
  const curfew = sheet.rules.find((r) => r.t === 'curfew' && r.until == null);
  plan.forEach((p, i) => {
    const before = plan[i - 1], duty = p.duty && sheet.duties.find((d) => d.id === p.duty);
    if (duty && !p.full) lines.push([p.t, duty.ask ? 'He asks, and gets a yes.' : `${cap(duty.name)}, for one minute.`]);
    if (duty && p.full && !(before && before.duty === p.duty && before.full)) lines.push([p.t, `${cap(duty.name)}, properly this time. It pays.`]);
    const fresh = p.t % DAY === 0 && p.kind >= 0 && limit && !sheet.day;
    if (p.kind >= 0 && !(before && before.kind === p.kind)) lines.push([p.t, `${cap(sheet.kinds[p.kind])}.${fresh ? ' A new day has begun, and all its time is still there.' : ''}`]);
    else if (p.kind >= 0 && p.pause) { count++; lines.push([p.t, sheet.scene === 'parking' ? 'Once round the block, one minute.' : 'He stands up for one minute, and sits down again.']); }
    if (fresh && before && before.kind === p.kind) lines.push([p.t, 'A new day begins, and all its time is still there. He need not even get up.']);
    if (p.kind < 0 && !duty && before && before.kind >= 0) lines.push([p.t, `He stops.${curfew && p.t % DAY === curfew.from ? ` It is ${clock(p.t)}, and he keeps the rules.` : ''}`]);
  });
  return lines.map(([t, text]) => ({ when: clock(t), day: day(t), text }));
}
export { hasDay };
