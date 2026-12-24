// Finds sums of money in English prose, in pounds, shillings and pence or in dollars and cents.
// Used when the library is built and, in the browser, for a book the reader brings.
// It leaves out what it cannot be sure of: a vague sum is no sum.

const UNITS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
const TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split(" ");
const SCALE = { dozen: 12, score: 20, hundred: 100, thousand: 1000, million: 1e6 };
const WORD = ["an", "a", "half", "couple(?:\\s+of)?", ...UNITS.slice().reverse(), ...TENS, ...Object.keys(SCALE)].join("|");
const DIGITS = "\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?|\\d+(?:\\.\\d+)?";
const TOKEN = "(?:" + DIGITS + "|(?:" + WORD + ")(?![a-z]))";
const NUMBER = TOKEN + "(?:(?:\\s+and\\s+|-and-|\\s+|-)" + TOKEN + ")*";
const AMOUNT = "(?:(" + NUMBER + ")(?:\\s+(?:or|to)\\s+(?:perhaps\\s+)?|\\s?[–—]\\s?)(" + NUMBER + ")|(" + NUMBER + "))";

// The value of a number in words or digits, or null when the words do not make one number.
export function readNumber(text) {
  const words = text.toLowerCase().replace(/,(?=\d{3})/g, "").split(/[\s-]+/).filter((word) => word && word !== "of");
  if (["half", "half a", "half an"].includes(words.join(" "))) return 0.5;
  let total = 0, part = 0, times = 1, last = "", and = false;
  for (let i = 0; i < words.length; i++) {
    const word = words[i], joined = and;
    and = word === "and" || (and && word === "a");
    if (word === "and") continue;
    if (word === "a" || word === "an") {
      if (last && words[i + 1] !== "half" && last !== "half") return null;
      if (i === words.length - 1) { if (last) return null; part = 1; last = "unit"; }
    } else if (word === "half") {
      if (!last && SCALE[words[i + 1] === "a" ? words[i + 2] : words[i + 1]]) { times = 0.5; last = "half"; }
      else if (joined && last && i === words.length - 1) part += 0.5;
      else return null;
    } else if (SCALE[word]) {
      const scale = SCALE[word];
      if (scale >= 1000) { total += (part || 1) * times * scale; part = 0; }
      else if (part >= 100) return null;
      else part = (part || 1) * times * scale;
      times = 1;
      last = "scale";
    } else if (word === "couple") {
      if (last) return null;
      part = 2;
      last = "unit";
    } else if (/^\d/.test(word)) {
      if (last) return null;
      part = Number(word);
      last = "digits";
    } else if (UNITS.includes(word)) {
      const unit = UNITS.indexOf(word) + 1;
      if (!["", "scale", "tens"].includes(last) || (last === "tens" && unit > 9)) return null;
      part += unit;
      last = "unit";
    } else {
      if (!["", "scale", "unit"].includes(last) || (last === "unit" && !(joined && part % 100 < 10))) return null;
      part += (TENS.indexOf(word) + 2) * 10;
      last = "tens";
    }
  }
  return last ? total + part : null;
}

// "two or three hundred" is 200 to 300, "four or five thousand" 4,000 to 5,000.
function readRange(low, high) {
  const top = readNumber(high);
  let bottom = readNumber(low);
  if (top === null) return null;
  if (bottom === null) return { value: top };
  if (top < 10 && bottom >= 100 && bottom % 100 === 0) return { value: (bottom * (1 + top)) / 2, low: bottom, high: bottom * top };
  for (const scale of [1e6, 1000, 100]) {
    if (bottom < scale && top >= scale && top % scale === 0 && bottom * scale < top) { bottom *= scale; break; }
  }
  if (bottom >= top || bottom < top / 20) return { value: top };
  return { value: (bottom + top) / 2, low: bottom, high: top };
}

const POUND = 240, SHILLING = 12;
const COIN = {
  pound: POUND, quid: POUND, sovereign: POUND, guinea: 252, crown: 60, shilling: SHILLING, bob: SHILLING,
  penny: 1, pence: 1, pennies: 1, halfpenny: 0.5, farthing: 0.25, "half-crown": 30, "half-sovereign": 120,
  "half-guinea": 126,
};
const PENCE = { two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, eighteen: 18 };
const PENCEWORD = "(two|three|four|five|six|seven|eight|nine|ten|eleven|eighteen)-?pence";
const PER = /^,?\s*(?:sterling,?\s+)?(?:(?:a|per|each|every|by the)[\s-]+(year|annum|twelvemonth|month|week|day|night|hour|quarter(?!\s+of))\b|(yearly|annually|weekly|monthly|daily)\b)/i;
const PERIOD = {
  year: "year", annum: "year", twelvemonth: "year", yearly: "year", annually: "year", month: "month", monthly: "month",
  week: "week", weekly: "week", day: "day", daily: "day", night: "day", hour: "hour", quarter: "quarter",
};

const START = "(?<![\\w£$.,-])", END = "(?!\\w)";
const at = (source) => new RegExp(source, "gi");
const plain = (text) => Number(text.replace(/,/g, ""));
const pence = (word) => PENCE[word.toLowerCase()];

function amount(m, unit, before = "") {
  const between = !m[2] && /\bbetween\s+$/i.test(before) && /^(.+?)\s+and\s+(.+)$/i.exec(m[3]);
  const read = m[2] ? readRange(m[1], m[2]) : between ? readRange(between[1], between[2]) : { value: readNumber(m[3]) };
  if (!read || read.value === null) return null;
  return read.low ? { value: read.value * unit, low: read.low * unit, high: read.high * unit } : { value: read.value * unit };
}

// Each rule: a pattern, and its worth in pence or cents, null when it is no sum after all.
// Rules come in order; what an earlier one took is not looked at again.
const GBP = [
  [at("£\\s?(" + DIGITS + ")(?:\\s?(million|thousand)\\b)?(?:,?\\s?(\\d{1,2})\\s?s\\b\\.?)?(?:,?\\s?(\\d{1,2})(½)?\\s?d\\b\\.?)?"),
    (m) => ({ value: plain(m[1]) * (m[2] ? SCALE[m[2].toLowerCase()] : 1) * POUND + (+m[3] || 0) * SHILLING + (+m[4] || 0) + (m[5] ? 0.5 : 0) })],
  [at(START + "(" + DIGITS + ")\\s?l\\.(?:\\s?(\\d{1,2})s\\.)?(?:\\s?(\\d{1,2})d\\.)?(?!\\w)"),
    (m) => ({ value: plain(m[1]) * POUND + (+m[2] || 0) * SHILLING + (+m[3] || 0) })],
  [at(START + "(\\d{1,2})s\\.?,?\\s?(\\d{1,2})(½)?d\\b\\.?"), (m) => ({ value: m[1] * SHILLING + +m[2] + (m[3] ? 0.5 : 0) })],
  [at(START + "(\\d{1,3})s\\.(?!\\w)"), (m) => ({ value: m[1] * SHILLING })],
  [at(START + "(\\d{1,2})(½)?d\\.(?!\\w)"), (m) => ({ value: +m[1] + (m[2] ? 0.5 : 0) })],
  [at(START + "(\\d{1,3})/(-|3|6|9)(?![\\w/])"), (m) => ({ value: m[1] * SHILLING + (+m[2] || 0) })],
  [at(START + "(" + NUMBER + ")\\s+pounds?,?\\s+(?:and\\s+)?(?:(" + NUMBER + ")\\s+shillings?|(" + UNITS.slice().reverse().join("|") + ")(?=[,.;:!?’”]|\\s+(?:a|per|for|and)\\b))(?:,?\\s+(?:and\\s+)?(?:(" + NUMBER + ")\\s+pence|" + PENCEWORD + "))?" + END),
    (m, around) => {
      const parts = [readNumber(m[1]), readNumber(m[2] || m[3]), m[4] ? readNumber(m[4]) : m[5] ? pence(m[5]) : 0];
      return parts.includes(null) || isWeight(around) ? null : { value: parts[0] * POUND + parts[1] * SHILLING + parts[2] };
    }],
  [at(START + "(" + NUMBER + ")\\s+shillings?,?\\s+(?:and\\s+)?(?:(" + NUMBER + ")\\s+pence|" + PENCEWORD + "|(a\\s+penny))" + END),
    (m) => {
      const shillings = readNumber(m[1]), rest = m[2] ? readNumber(m[2]) : m[3] ? pence(m[3]) : 1;
      return shillings === null || rest === null ? null : { value: shillings * SHILLING + rest };
    }],
  [at(START + "(" + NUMBER + ")\\s+shillings\\s+and\\s+(three|six|nine)(?=[,.;:!?’”]|\\s+(?:a|per)\\b)"),
    (m) => { const shillings = readNumber(m[1]); return shillings === null ? null : { value: shillings * SHILLING + pence(m[2]) }; }],
  [at(START + "(" + UNITS.join("|") + ")-and-(three|six|nine)(?=[,.;:!?’”]|\\s+(?:a|per)\\b)"),
    (m) => ({ value: (UNITS.indexOf(m[1].toLowerCase()) + 1) * SHILLING + pence(m[2]) })],
  [at(START + "(" + UNITS.join("|") + ")[\\s-]and[\\s-]" + PENCEWORD + END),
    (m) => ({ value: (UNITS.indexOf(m[1].toLowerCase()) + 1) * SHILLING + pence(m[2]) })],
  [at(START + "half[\\s-]a[\\s-](crown|sovereign|guinea|pound|quid|farthing)" + END),
    (m, around) => (m[1].toLowerCase() === "pound" && isWeight(around) ? null : { value: COIN[m[1].toLowerCase()] / 2 })],
  [at(START + "(?:a|one|another)\\s+(half-crown|half-sovereign|half-guinea)" + END), (m) => ({ value: COIN[m[1].toLowerCase()] })],
  [at(START + AMOUNT + "[\\s-]+(half-crown|half-sovereign|half-guinea)s" + END), (m) => amount(m, COIN[m[4].toLowerCase()])],
  [at(START + PENCEWORD + "(?:[\\s-](halfpenny|farthing))?" + END), (m) => ({ value: pence(m[1]) + (m[2] ? COIN[m[2].toLowerCase()] : 0) })],
  [at(START + "three[\\s-]half-?pence" + END), () => ({ value: 1.5 })],
  [at(START + "(?:a|one)\\s+half-?penny" + END), () => ({ value: 0.5 })],
  [at(START + AMOUNT + "[\\s-]+(pound|sovereign|guinea|crown|shilling|bob|quid|penny|pence|pennies|farthing)s?" + END),
    (m, around) => {
      const coin = m[4].toLowerCase(), found = amount(m, COIN[coin], around.before);
      if (!found || (coin === "pound" && isWeight(around))) return null;
      if (coin === "guinea" && /^[\s-](?:pig|fowl|hen|coast)/i.test(around.after)) return null;
      if (["crown", "sovereign"].includes(coin) && found.value <= COIN[coin]) return null; // it may be a king's
      if (coin === "penny" && /^[\s-](?:for\s+(?:your|the)\s+thoughts|dreadful|wise)/i.test(around.after)) return null;
      return found;
    }],
  [at(START + AMOUNT + "(?=\\s*(?:-|\\s)(?:a[\\s-]year|per\\s+annum)\\b)"),
    (m) => { const found = amount(m, POUND); return found && found.value >= 40 * POUND ? found : null; }],
];
const USD = [
  [at("\\$\\s?(" + DIGITS + ")(?:\\s?(million|thousand|hundred)\\b)?"),
    (m) => ({ value: plain(m[1]) * (m[2] ? SCALE[m[2].toLowerCase()] : 1) * 100 })],
  [at(START + "(" + NUMBER + ")\\s+dollars?,?\\s+and\\s+(?:(a\\s+half)|(a\\s+quarter)|(" + NUMBER + ")\\s+cents)" + END),
    (m) => {
      const whole = readNumber(m[1]), rest = m[2] ? 50 : m[3] ? 25 : readNumber(m[4]);
      return whole === null || rest === null ? null : { value: whole * 100 + rest };
    }],
  [at(START + "(" + NUMBER + ")\\s+dollars?\\s+((?:" + TENS.join("|") + ")(?:-(?:" + UNITS.slice(0, 9).join("|") + "))?)(?!\\s+(?:cents|dollars|thousand|hundred))" + END),
    (m) => { const whole = readNumber(m[1]); return whole === null ? null : { value: whole * 100 + readNumber(m[2]) }; }],
  [at(START + "half[\\s-](?:a[\\s-])?dollar" + END), () => ({ value: 50 })],
  [at(START + AMOUNT + "[\\s-]+dollars?" + END), (m, around) => amount(m, 100, around.before)],
  [at(START + AMOUNT + "[\\s-]+cents?" + END), (m) => amount(m, 1)],
  [at(START + "two[\\s-]bits" + END), () => ({ value: 25 })],
  [at(START + "(?:a|one|another)\\s+(dime|nickel)" + END), (m) => ({ value: m[1].toLowerCase() === "dime" ? 10 : 5 })],
  [at(START + AMOUNT + "(?=\\s*(?:-|\\s)(?:a[\\s-]year|per\\s+annum)\\b)"),
    (m) => { const found = amount(m, 100); return found && found.value >= 200 * 100 ? found : null; }],
];

// A pound of butter is not money.
function isWeight({ before, after }) {
  return /^\s+of\s+(?!(?:his|her|my|your|their|our|its?|them|money|debts?|income|mine|hers|rent|capital|which|that|the\s+money|this)\b)/i.test(after)
    || /^[\s-]+(?:weight|avoirdupois|heavier|lighter|in\s+weight|to\s+the\s+square|per\s+square)\b/i.test(after)
    || /\b(?:weigh\w*|stone|ounces?)\s+(?:\S+\s+){0,3}$/i.test(before);
}

const VAGUE = /\b(?:few|several|many|odd)\s+$/i;
const NOTHING = /(?:\b(?:not|never|nor|without|hardly|scarcely|cares?)|n[’']t)\s+(?:\w+\s+){0,3}$/i;

// All sums in one paragraph, in order: { start, end, money, value, low, high, per }.
// money is "gbp" or "usd", value counts pence or cents, home is the money of the story's country.
export function findSums(text, home) {
  const found = [];
  const take = (rules, money) => {
    for (const [pattern, worth] of rules) {
      for (const m of text.matchAll(pattern)) {
        const start = m.index, end = start + m[0].length;
        if (found.some((other) => start < other.end && end > other.start)) continue;
        const around = { before: text.slice(Math.max(0, start - 60), start), after: text.slice(end, end + 60) };
        const sum = worth(m, around);
        if (!sum || !(sum.value > 0) || VAGUE.test(around.before)) continue;
        // "ten shillings in the pound" is a share, not a sum
        if (/^\s+(?:in|on)\s+the\s+(?:pound|dollar)\b/i.test(around.after)) continue;
        // "not worth a penny" speaks of no penny
        if (/^(?:a|one)\s/i.test(m[0]) && sum.value <= (money === "gbp" ? SHILLING : 100) && NOTHING.test(around.before)) continue;
        const per = PER.exec(around.after);
        found.push({ start, end: end + (per ? per[0].length : 0), money, ...sum, per: per ? PERIOD[(per[1] || per[2]).toLowerCase()] : null });
      }
    }
  };
  if (home === "usd") { take(USD, "usd"); take(GBP.slice(0, 1), "gbp"); }
  else { take(GBP, "gbp"); take(USD, "usd"); }
  return found.sort((a, b) => a.start - b.start);
}
