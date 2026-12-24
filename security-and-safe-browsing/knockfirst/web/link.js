// Takes a web address apart the way a browser does and says which part names the owner.
// No page and no network in here.

// The Public Suffix List (publicsuffix.org) knows under which endings names are given out: one can
// have a name under "uk", but also under "co.uk". The part after "PRIVATE" holds companies that
// give out names under their own, such as github.io.
export function readSuffixes(text) {
  const rules = new Map();
  let kind = 'public';
  for (const line of text.split('\n')) {
    if (line.includes('BEGIN PRIVATE')) kind = 'private';
    const rule = line.trim().split(/\s/)[0];
    if (rule && !rule.startsWith('//')) rules.set(rule, kind);
  }
  return rules;
}

// How many labels at the end are the ending, by the algorithm of the list.
function ending(labels, rules) {
  let best = { size: 1, kind: 'public' };
  for (let size = 1; size <= labels.length; size++) {
    const tail = labels.slice(-size), except = rules.get('!' + tail.join('.'));
    if (except) return { size: size - 1, kind: except };
    const kind = rules.get(tail.join('.')) ?? rules.get(['*', ...tail.slice(1)].join('.'));
    if (kind) best = { size, kind };
  }
  return best;
}

export function fromPunycode(label) { // RFC 3492
  if (!label.startsWith('xn--')) return label;
  const input = label.slice(4), cut = input.lastIndexOf('-');
  const out = cut > 0 ? [...input.slice(0, cut)] : [];
  let n = 128, i = 0, bias = 72;
  for (let at = cut + 1; at < input.length;) {
    const before = i;
    for (let w = 1, k = 36; ; k += 36) {
      const c = input.charCodeAt(at++), digit = c >= 97 ? c - 97 : c - 22;
      if (!(digit >= 0 && digit < 36)) return label;
      i += digit * w;
      const t = Math.min(26, Math.max(1, k - bias));
      if (digit < t) break;
      w *= 36 - t;
    }
    const size = out.length + 1;
    let delta = Math.floor((i - before) / (before === 0 ? 700 : 2)), k = 0;
    for (delta += Math.floor(delta / size); delta > 455; k += 36) delta = Math.floor(delta / 35);
    bias = k + Math.floor(36 * delta / (delta + 38));
    n += Math.floor(i / size);
    i %= size;
    if (n > 0x10ffff) return label;
    out.splice(i++, 0, String.fromCodePoint(n));
  }
  return out.join('');
}

const SCRIPTS = ['Cyrillic', 'Greek', 'Armenian', 'Cherokee', 'Georgian', 'Hebrew', 'Arabic', 'Thai'];
const script = c => /\p{Script=Latin}/u.test(c) ? 'Latin'
  : SCRIPTS.find(s => new RegExp('\\p{Script=' + s + '}', 'u').test(c));
// Cyrillic, Greek and Armenian letters that look like Latin ones (a selection from Unicode TR 39).
const TWINS = { а: 'a', е: 'e', о: 'o', р: 'p', с: 'c', у: 'y', х: 'x', і: 'i', ј: 'j', ѕ: 's', ԁ: 'd',
  һ: 'h', ӏ: 'l', ԛ: 'q', ԝ: 'w', ѵ: 'v', ո: 'n', ս: 'u', օ: 'o', ο: 'o', ν: 'v', α: 'a', ι: 'i' };

// Letters that only pretend: from another alphabet than the rest of the word, or a whole word in
// letters that all look Latin. A word written honestly in Cyrillic or Greek has none.
export function impostors(label) {
  const letters = [...label].map((char, at) => ({ char, at, script: script(char) })).filter(l => l.script);
  const latin = letters.some(l => l.script === 'Latin');
  const foreign = letters.filter(l => l.script !== 'Latin');
  const all = foreign.length > 0 && foreign.every(l => TWINS[l.char]);
  return latin || all ? foreign.map(l => ({ ...l, like: TWINS[l.char] })) : [];
}

// Houses that only send visitors on, and houses in which anybody may rent a room.
const FORWARDS = ['bit.ly', 't.co', 'tinyurl.com', 'is.gd', 'ow.ly', 'buff.ly', 'lnkd.in', 'rb.gy',
  'cutt.ly', 'forms.gle', 'goo.gl'];
const LODGERS = ['docs.google.com', 'sites.google.com', 'drive.google.com', 'forms.office.com',
  'www.dropbox.com', 'www.notion.so', 'medium.com', 't.me'];

const seen = text => { try { return decodeURIComponent(text); } catch { return text; } };
const cut = text => [...text].length > 22 ? [...text].slice(0, 21).join('') + '…' : text;

// At most three pieces, the last one holding the rest.
const pieces = (text, shape) => {
  const all = text.match(shape) ?? [];
  return (all.length > 3 ? [all[0], all[1], all.slice(2).join('')] : all).map(cut);
};

export function readLink(given, rules = new Map()) {
  let text = given.trim();
  if (!/^[a-z][a-z0-9+.-]*:/i.test(text) || /^[^/@]*:\d/.test(text)) text = 'https://' + text;
  let url;
  try { url = new URL(text); } catch { return null; }
  if (!/^https?:$/.test(url.protocol) || !url.hostname) return null;

  const number = /^[\d.]+$|^\[/.test(url.hostname);
  const labels = number ? [url.hostname] : url.hostname.replace(/\.$/, '').split('.').map(fromPunycode);
  const end = number ? { size: 0, kind: 'public' } : ending(labels, rules);
  const first = Math.max(0, labels.length - end.size - 1);
  const own = labels.slice(first);

  const user = url.username && seen(url.username + (url.password && ':' + url.password)) + '@';
  const rest = seen(url.pathname + url.search + url.hash).replace(/^\/$/, '');
  const fronts = [
    ...pieces(user, /[^.]+\.?|\./g).map(t => ({ text: t, kind: 'call' })),
    ...labels.map((label, i) => ({
      text: label + (i < labels.length - 1 ? '.' : url.port && ':' + url.port),
      kind: i < first ? 'sign' : 'house',
      crooked: i < first ? [] : impostors(label).map(l => l.at),
    })),
    ...pieces(rest, /[/?#&]?[^/?#&.]+\.?|[/?#&.]/g).map(t => ({ text: t, kind: 'room' })),
  ];

  const inner = seen(url.search + ' ' + url.pathname + ' ' + url.hash).match(/https?:\/\/[^\s&"'<>]+/i)?.[0];
  return {
    start: url.protocol + '//',
    fronts,
    house: own.join('.'),
    wire: number ? url.hostname : url.hostname.split('.').slice(first).join('.'), // as computers write it
    number,
    crooked: own.flatMap(impostors),
    landlord: end.kind === 'private' && labels.length > end.size ? labels.slice(-end.size).join('.') : null,
    forwards: FORWARDS.includes(own.join('.')),
    lodgers: LODGERS.includes(url.hostname),
    inside: inner && readLink(inner, rules) ? inner : null,
  };
}

// All web addresses in a pasted message. Where the message says one thing and links to another,
// what counts is where it links to.
export function findLinks(text, hrefs, rules) {
  const found = hrefs.filter(h => /^https?:/i.test(h));
  const whole = text.trim();
  if (!found.length && whole && !/\s/.test(whole)) found.push(whole);
  else if (!found.length) {
    for (const word of whole.split(/\s+/)) {
      const bare = word.replace(/^[<("'“„«[]+|[>)"'”“».,;:!?\]]+$/g, '');
      const at = bare.search(/https?:\/\//i);
      if (at >= 0) found.push(bare.slice(at));
      else if (/^[^\s/@:]+\.[\p{L}\p{N}-]{2,}([/?#:]|$)/u.test(bare)) {
        const link = readLink(bare, rules);
        if (link && !link.number && rules.has(link.house.split('.').at(-1))) found.push(bare);
      }
    }
  }
  return [...new Set(found)].filter(l => /\.|^\[|^localhost$/.test(readLink(l, rules)?.house ?? ''));
}
