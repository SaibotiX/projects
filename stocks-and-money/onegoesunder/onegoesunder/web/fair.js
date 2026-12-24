"use strict";
/* The draw, worked out once more in the visitor's own browser. Same rules as onegoesunder/rules.py.
   Written out because browsers offer their own SHA-256 only to pages with a certificate. */
const Fair = (() => {
  const K = [], H0 = [];
  const root = (n, power) => { const r = Math.pow(n, 1 / power); return ((r - Math.floor(r)) * 2 ** 32) >>> 0; };
  for (let n = 2; K.length < 64; n++) {
    let prime = true;
    for (let d = 2; d * d <= n; d++) if (n % d === 0) prime = false;
    if (prime) { if (H0.length < 8) H0.push(root(n, 2)); K.push(root(n, 3)); }
  }
  const turn = (x, by) => (x >>> by) | (x << (32 - by));
  function sha(bytes) {
    const h = [...H0], length = bytes.length;
    const data = new Uint8Array(((length + 72) >> 6) << 6), view = new DataView(data.buffer);
    data.set(bytes); data[length] = 128; view.setUint32(data.length - 4, length * 8);
    for (let at = 0; at < data.length; at += 64) {
      const w = [];
      for (let i = 0; i < 64; i++) w[i] = i < 16 ? view.getUint32(at + i * 4) :
        (w[i - 16] + w[i - 7] + (turn(w[i - 15], 7) ^ turn(w[i - 15], 18) ^ (w[i - 15] >>> 3)) +
          (turn(w[i - 2], 17) ^ turn(w[i - 2], 19) ^ (w[i - 2] >>> 10))) | 0;
      let [a, b, c, d, e, f, g, s] = h;
      for (let i = 0; i < 64; i++) {
        const x = (s + (turn(e, 6) ^ turn(e, 11) ^ turn(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
        const y = ((turn(a, 2) ^ turn(a, 13) ^ turn(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
        s = g; g = f; f = e; e = (d + x) | 0; d = c; c = b; b = a; a = (x + y) | 0;
      }
      [a, b, c, d, e, f, g, s].forEach((x, i) => { h[i] = (h[i] + x) | 0; });
    }
    const out = new Uint8Array(32), o = new DataView(out.buffer);
    h.forEach((x, i) => o.setInt32(i * 4, x));
    return out;
  }
  const text = s => new TextEncoder().encode(s);
  const hex = b => [...b].map(x => x.toString(16).padStart(2, "0")).join("");
  const join = (a, b) => { const c = new Uint8Array(a.length + b.length); c.set(a); c.set(b, a.length); return c; };
  function hmac(key, message) {
    const k = new Uint8Array(64); k.set(key.length > 64 ? sha(key) : key);
    return sha(join(k.map(x => x ^ 0x5c), sha(join(k.map(x => x ^ 0x36), text(message)))));
  }
  const draw = (seed, label, below) => Number(BigInt("0x" + hex(hmac(text(seed), label)).slice(0, 16)) % BigInt(below));
  /* Where the ring began and stands now, and whether these are the companies the lot chose. */
  function deal(record, seals) {
    const { seed, turns } = record, label = turns.join(" "), count = record.papers.length;
    const start = draw(seed, "start", count), under = (start + turns.reduce((a, b) => a + b, 0)) % count + 1;
    const [year, fallen] = seals.under[draw(seed, "under after " + label, seals.under.length)];
    const left = [...seals.years[year]], sealed = [];
    for (let n = 0; n < count - 1; n++) sealed.push(left.splice(draw(seed, `boat ${n} after ${label}`, left.length), 1)[0]);
    sealed.splice(under - 1, 0, fallen);
    const house = record.seats.every((s, i) => s.kind !== "house" || draw(seed, "turn " + i, count) + 1 === turns[i]);
    const same = record.papers.every((p, i) => hex(sha(text(p.salt + p.text))) === sealed[i] && JSON.parse(p.text).name === record.names[i].name);
    return { start: start + 1, under, right: hex(sha(text(seed))) === record.lock && house && same && under === record.under };
  }
  return { deal };
})();
