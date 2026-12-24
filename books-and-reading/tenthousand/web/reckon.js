// From a sum in a story to a reader's own life.
//
// The weight of a sum is the share it makes of what an ordinary person earned in a full year, there
// and then. Times today's ordinary pay it is money again; divided by the reader's pay it is time.

export const TIMES = { year: 1, quarter: 4, month: 12, week: 52, day: 300, hour: 2600 };
const WORKDAYS = 260, WORKHOURS = 8;
const YOURS = { ...TIMES, day: WORKDAYS, hour: WORKDAYS * WORKHOURS };
const MINOR = { gbp: 240, usd: 100 };

let wages;
export const useWages = (data) => { wages = data; };
export const countries = () => wages.now;
export const sources = () => wages.sources;

// Ordinary pay of a full year in pounds or dollars; outside the series, its nearest year.
export function ordinaryThen(money, year) {
  const series = wages.then[money], years = Object.keys(series).map(Number);
  return series[Math.min(Math.max(year, years[0]), years.at(-1))];
}
export const weigh = (value, money, year) => value / MINOR[money] / ordinaryThen(money, year);

// you = { pay, per, place, currency, ordinary }: ordinary is ordinary yearly pay in your country now.
export const yearlyPay = (you) => you.pay * YOURS[you.per];
export const yourWeight = (you) => yearlyPay(you) / you.ordinary;

const rounded = (n, digits) => Number(n.toPrecision(digits));
export function cash(amount, you) {
  const value = amount >= 10 ? rounded(amount, 2) : amount >= 1 ? rounded(amount, 2) : Math.round(amount * 100) / 100;
  const whole = value >= 10;
  const show = (options) => new Intl.NumberFormat("en-GB", { maximumFractionDigits: whole ? 0 : 2, minimumFractionDigits: whole ? 0 : 2, ...options }).format(value);
  if (value >= 1e9) return cash(1, you).replace(/[\d.,]+/, rounded(value / 1e9, 2) + " billion");
  if (!you.currency) return show({});
  try { return show({ style: "currency", currency: you.currency, currencyDisplay: "narrowSymbol" }); }
  catch { return you.currency + " " + show({}); }
}

export function count(n) {
  if (n >= 100) return rounded(n, 2).toLocaleString("en-GB");
  if (n >= 10) return String(Math.round(n));
  const half = Math.round(n * 2) / 2, whole = Math.floor(half);
  return (whole || half === 0 ? whole : "") + (half % 1 ? "½" : "");
}
const span = (n, unit) => { const text = count(n); return text + " " + unit + (text === "1" || text === "½" ? "" : "s"); };

// How long you work for a sum of that weight.
export function time(weight, you) {
  const years = (weight * you.ordinary) / yearlyPay(you), days = years * WORKDAYS, hours = days * WORKHOURS;
  if (years >= 1.75) return span(years, "year");
  if (years * 12 >= 1.75) return span(years * 12, "month");
  if (years * 52 >= 1.75) return span(years * 52, "week");
  if (days >= 0.95) return span(days, "working day");
  if (hours >= 0.95) return span(hours, "hour");
  const minutes = Math.round(hours * 60);
  return minutes < 1 ? "less than a minute" : minutes + (minutes === 1 ? " minute" : " minutes");
}

export function times(ratio) {
  if (ratio >= 1.9) return count(ratio) + " times";
  if (ratio >= 1.4) return "one and a half times";
  if (ratio >= 1.12) return "a little more than";
  if (ratio >= 0.9) return "about";
  if (ratio >= 0.7) return "three quarters of";
  if (ratio >= 0.58) return "two thirds of";
  if (ratio >= 0.42) return "half of";
  if (ratio >= 0.29) return "a third of";
  return "a quarter of";
}

// The margin note of a sum: what it would be to you, in money and in life.
export function tell(sum, year, you) {
  const weight = weigh(sum.value, sum.money, year);
  const money = cash(weight * you.ordinary, you);
  if (sum.per && sum.per !== "hour") {
    const ratio = (weight * TIMES[sum.per]) / yourWeight(you);
    return { money: money + " a " + sum.per, life: ratio < 0.2 ? time(weight, you) + " of your pay" : times(ratio) + " what you earn", weight };
  }
  return { money: money + (sum.per ? " an hour" : ""), life: time(weight, you) + " of your pay", weight };
}
