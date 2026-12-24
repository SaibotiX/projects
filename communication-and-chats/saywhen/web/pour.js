// The rule, without a screen. Amounts are counted in marks: 0 is nothing, `marks` is the brim.

export const TILT = 1100;  // both cords pulled until the jug pours; letting go before that is nothing
export const GULP = 380;   // one mark's worth falls; a gulp that has only begun does not count

export const QUESTIONS = [
  { text: "What do we spend on each other’s presents?", brim: 200, step: 10, unit: "euros" },
  { text: "How many days at my parents’?", brim: 14, step: 1, unit: "days" },
  { text: "How much longer do we stay tonight?", brim: 5, step: 0.5, unit: "hours" },
  { text: "How many children do we want?", brim: 6, step: 1, unit: "children" },
];

/** A question of one's own: at most 20 marks, in round steps. Null if it cannot be asked. */
export function ask(text, brim, unit) {
  text = String(text ?? "").trim().slice(0, 90);
  unit = String(unit ?? "").trim().slice(0, 16);
  brim = Math.round(Number(brim));
  if (!text || !(brim >= 2 && brim <= 1e9)) return null;
  let step = 1;
  for (let ten = 1; brim / step > 20; ten *= 10)
    for (const by of [1, 2, 5]) if (brim / step > 20) step = by * ten;
  return { text, unit, step, brim: Math.ceil(brim / step) * step };
}

export const marks = q => Math.round(q.brim / q.step);
export const amount = (q, mark) => String(Math.round(mark * q.step * 10) / 10);

/** Milliseconds from one gulp to the next: few marks go slowly, many still leave time to think. */
export const beat = q => Math.max(850, Math.min(1500, 13000 / marks(q)));

/** How many marks count, `ms` after the jug began to pour. */
export function counted(q, ms) {
  return Math.max(0, Math.min(marks(q), Math.floor((ms - GULP) / beat(q))));
}

/** Where the surface is, in marks and parts of one. */
export function level(q, ms) {
  const n = Math.floor(ms / beat(q));
  if (n < 1) return 0;
  const part = Math.min(1, (ms - n * beat(q)) / GULP);
  return Math.min(marks(q), n - 1 + part * part * (3 - 2 * part));
}

export const full = (q, ms) => counted(q, ms) === marks(q);

/** The part of a link behind #: the room, then the question. Browsers do not send it to the site. */
export function toLink(room, q) {
  return room + "." + encodeURIComponent(JSON.stringify([q.text, q.brim, q.step, q.unit]));
}

export function fromLink(hash) {
  const [, room, rest] = /^#?([\w-]{16,40})\.(.+)$/s.exec(hash) ?? [];
  if (!room) return null;
  try {
    const [text, brim, step, unit] = JSON.parse(decodeURIComponent(rest));
    const known = QUESTIONS.find(q => q.text === text && q.brim === brim && q.step === step && q.unit === unit);
    const q = known ?? ask(text, brim, unit);
    return q && q.step === step && q.brim === brim ? { room, q } : null;
  } catch { return null; }
}
