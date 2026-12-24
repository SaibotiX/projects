// What a hand can do in the dark, in the browser. Twin of supper/hand.py and supper/curve.py: both
// must agree byte for byte. Secrets made here are never sent.

const P = 2n ** 255n - 19n;
export const L = 2n ** 252n + 27742317777372353535851937790883648493n;
const mod = (n, m = P) => ((n % m) + m) % m;
function power(base, exponent) {
  let result = 1n;
  for (base = mod(base); exponent; exponent >>= 1n) {
    if (exponent & 1n) result = result * base % P;
    base = base * base % P;
  }
  return result;
}
const inverse = n => power(n, P - 2n);
const D = mod(-121665n * inverse(121666n));
const SQRT_M1 = power(2n, (P - 1n) / 4n);
const ZERO = [0n, 1n, 1n, 0n];

// Bytes.
export const bytes = hex => Uint8Array.from(hex.match(/../g) ?? [], pair => parseInt(pair, 16));
export const hex = data => Array.from(data, byte => byte.toString(16).padStart(2, "0")).join("");
export const utf8 = text => new TextEncoder().encode(text);
export function join(...parts) {
  const all = new Uint8Array(parts.reduce((size, part) => size + part.length, 0));
  let at = 0;
  for (const part of parts) { all.set(part, at); at += part.length; }
  return all;
}
export function number(data) {
  return data.length ? BigInt("0x" + hex(Uint8Array.from(data).reverse())) : 0n;
}
export const bytes32 = n => bytes(n.toString(16).padStart(64, "0")).reverse();
const same = (a, b) => a.length === b.length && a.every((byte, i) => byte === b[i]);

// Keccak-256 with the original padding, as Monero uses it.
const MASK = 2n ** 64n - 1n;
const TURN = [0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14].map(BigInt);
const ROUNDS = (() => {
  const constants = [];
  let register = 1;
  for (let i = 0; i < 24; i++) {
    let value = 0n;
    for (let j = 0; j < 7; j++) {
      if (register & 1) value |= 1n << BigInt((1 << j) - 1);
      register = (register << 1) ^ ((register >> 7) * 0x171);
    }
    constants.push(value);
  }
  return constants;
})();
const turn = (v, r) => (v << r | v >> (64n - r)) & MASK;
export function keccak(data) {
  const rate = 136, padded = new Uint8Array(data.length + rate - data.length % rate);
  padded.set(data);
  padded[data.length] ^= 1;
  padded[padded.length - 1] ^= 0x80;
  const words = new DataView(padded.buffer), a = new BigUint64Array(25), b = new BigUint64Array(25);
  for (let start = 0; start < padded.length; start += rate) {
    for (let i = 0; i < 17; i++) a[i] ^= words.getBigUint64(start + 8 * i, true);
    for (const constant of ROUNDS) {
      const c = [0, 1, 2, 3, 4].map(x => a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20]);
      for (let i = 0; i < 25; i++) {
        const x = i % 5, y = (i - x) / 5;
        b[y + 5 * ((2 * x + 3 * y) % 5)] = turn(a[i] ^ c[(x + 4) % 5] ^ turn(c[(x + 1) % 5], 1n), TURN[i]);
      }
      for (let i = 0; i < 25; i++) {
        const row = i - i % 5;
        a[i] = b[i] ^ (~b[row + (i + 1) % 5] & MASK & b[row + (i + 2) % 5]);
      }
      a[0] ^= constant;
    }
  }
  return new Uint8Array(a.buffer.slice(0, 32));
}

// The curve. Points are extended coordinates.
export function add([x1, y1, z1, t1], [x2, y2, z2, t2]) {
  const a = (y1 - x1) * (y2 - x2) % P, b = (y1 + x1) * (y2 + x2) % P;
  const c = 2n * D * t1 % P * t2 % P, d = 2n * z1 * z2 % P;
  const e = b - a, f = d - c, g = d + c, h = b + a;
  return [e * f % P, g * h % P, f * g % P, e * h % P];
}
function double([x, y, z]) {
  const a = x * x % P, b = y * y % P, h = a + b;
  const e = h - (x + y) ** 2n % P, g = a - b, f = 2n * z * z % P + g;
  return [e * f % P, g * h % P, f * g % P, e * h % P];
}
export function mul(k, point) {
  const table = [ZERO, point];
  while (table.length < 16) table.push(add(table.at(-1), point));
  let result = ZERO;
  for (const digit of k.toString(16)) {
    result = double(double(double(double(result))));
    result = add(result, table[parseInt(digit, 16)]);
  }
  return result;
}
export function encode([x, y, z]) {
  const i = inverse(z);
  return bytes32(mod(y * i) | (mod(x * i) & 1n) << 255n);
}
export function decode(data) {
  const value = number(data), y = value & ((1n << 255n) - 1n), sign = value >> 255n;
  if (data.length !== 32 || y >= P) throw new RangeError("not a point");
  const u = mod(y * y - 1n), v = mod(D * y * y + 1n);
  let x = u * power(v, 3n) % P * power(u * power(v, 7n), (P - 5n) / 8n) % P;
  if (mod(v * x * x - u)) x = x * SQRT_M1 % P;
  if (mod(v * x * x - u)) throw new RangeError("not a point");
  if ((x & 1n) !== sign) x = mod(-x);
  return [x, y, 1n, x * y % P];
}
function root(n) {
  n = mod(n);
  const x = power(n, (P + 3n) / 8n);
  return mod(x * x - n) ? x * SQRT_M1 % P : x;
}
function elligator(data) {
  const a = 486662n, u = mod(number(data)), v = 2n * u * u % P, w = v + 1n;
  let x = mod(w * w - 2n * a * a * u * u), z = -a * v, sign = 0n;
  let r = w * power(x, 3n) % P * power(w * power(x, 7n), (P - 5n) / 8n) % P;
  x = r * r % P * x % P;
  if (!mod(w - x)) r = r * root(2n * a * (a + 2n)) % P * u;
  else if (!mod(w + x)) r = r * root(-2n * a * (a + 2n)) % P * u;
  else {
    x = x * SQRT_M1 % P;
    z = -a; sign = 1n;
    r = r * root((mod(w - x) ? -SQRT_M1 : SQRT_M1) * a * (a + 2n));
  }
  r = mod(r);
  if ((r & 1n) !== sign) r = mod(-r);
  const X = mod(r * (z + w)), Y = mod(z - w), Z = mod(z + w);
  return [X * Z % P, Y * Z % P, Z * Z % P, X * Y % P];
}
const spots = new Map();
export function hashToPoint(data) {
  const name = hex(data);
  if (!spots.has(name)) spots.set(name, mul(8n, elligator(keccak(data))));
  return spots.get(name);
}
export const G = decode(bytes32(4n * inverse(5n) % P));
export const H = mul(8n, decode(keccak(encode(G))));

// Keys.
export const random = size => crypto.getRandomValues(new Uint8Array(size));
export const newKey = () => mod(number(random(48)), L - 1n) + 1n;
export const publicKey = secret => encode(mul(secret, G));
export const viewKey = spend => mod(number(keccak(bytes32(spend))), L);
export function newAddress() {
  const spend = newKey();
  return { spend, address: join(publicKey(spend), publicKey(viewKey(spend))) };
}
export function isKey(data) {
  try {
    const point = decode(data), one = encode(ZERO);
    return !same(data, one) && same(encode(mul(L, point)), one);
  } catch (error) {
    if (error instanceof RangeError) return false;
    throw error;
  }
}

export const eveningContext = (code, stake, seats) =>
  keccak(join(utf8(`supper evening${code} ${stake} `), ...seats.flatMap(s => [bytes(s.key), bytes(s.address)])));
export const roundContext = (evening, round, attempt, ring) =>
  keccak(join(utf8("supper round"), evening, Uint8Array.of(round, attempt), ...ring));

// Ring signatures, as Monero signs: "one of us", and the mark of the hand.
const challengeOf = (message, left, right) => mod(number(keccak(join(message, encode(left), encode(right)))), L);
const link = (message, key, mark, challenge, answer) => challengeOf(message,
  add(mul(answer, G), mul(challenge, decode(key))),
  add(mul(answer, hashToPoint(key)), mul(challenge, mark)));
export function sign(secret, ring, message) {
  const mine = publicKey(secret), own = ring.findIndex(key => same(key, mine)), size = ring.length;
  const spot = hashToPoint(mine), mark = mul(secret, spot), start = newKey(), answers = ring.map(newKey);
  let challenge = challengeOf(message, mul(start, G), mul(start, spot)), first = challenge;
  for (let step = 1; step < size; step++) {
    const i = (own + step) % size;
    if (i === 0) first = challenge;
    challenge = link(message, ring[i], mark, challenge, answers[i]);
  }
  if (own === 0) first = challenge;
  answers[own] = mod(start - challenge * secret, L);
  return join(encode(mark), bytes32(first), ...answers.map(bytes32));
}
export function signedMark(signature, ring, message) {
  if (signature.length !== 64 + 32 * ring.length || !isKey(signature.slice(0, 32))) return null;
  const mark = decode(signature.slice(0, 32)), numbers = [];
  for (let at = 32; at < signature.length; at += 32) numbers.push(number(signature.slice(at, at + 32)));
  if (numbers.some(n => n >= L)) return null;
  let challenge = numbers[0];
  ring.forEach((key, i) => { challenge = link(message, key, mark, challenge, numbers[i + 1]); });
  return challenge === numbers[0] ? hex(signature.slice(0, 32)) : null;
}
const takeMessage = (context, address) => keccak(join(utf8("supper take"), context, address));
const showMessage = (evening, round) => keccak(join(utf8("supper show"), evening, Uint8Array.of(round)));
export const CONFESSION = 255;
export const showMark = (secret, evening, round) => sign(secret, [publicKey(secret)], showMessage(evening, round));
export const shownMark = (proof, key, evening, round) => signedMark(proof, [key], showMessage(evening, round));
export const markOf = secret => hex(encode(mul(secret, hashToPoint(publicKey(secret)))));

// Slips.
const NOTE = 120, CHECK = 8, ADDRESS = 64;
const xorInto = (total, part) => part.forEach((byte, i) => { total[i] ^= byte; });
export function writeSlip(secret, ring, context, take, note) {
  const size = NOTE + CHECK + ADDRESS + 64 + 32 * ring.length, slip = new Uint8Array(size), mine = publicKey(secret);
  if (note) {
    slip.set(clip(note));
    slip.set(keccak(slip.slice(0, NOTE)).slice(0, CHECK), NOTE);
  }
  // Signed either way: a slip that took longer to write would tell the game who has the purse.
  const loot = take ?? new Uint8Array(ADDRESS), signed = join(loot, sign(secret, ring, takeMessage(context, loot)));
  if (take) slip.set(signed, NOTE + CHECK);
  for (const key of ring) {
    if (same(key, mine)) continue;
    const shared = keccak(encode(mul(8n * secret, decode(key))));
    const pad = [];
    for (let k = 0; k * 32 < size; k++) pad.push(keccak(join(shared, context, Uint8Array.of(k))));
    xorInto(slip, join(...pad).slice(0, size));
  }
  return slip;
}
function clip(note) {
  let letters = [...note.trim()];
  while (utf8(letters.join("")).length > NOTE) letters.pop();
  return utf8(letters.join(""));
}
export const seal = (slip, salt) => keccak(join(slip, salt));
export function readSlips(slips, ring, context) {
  const whole = new Uint8Array(slips[0].length);
  slips.forEach(slip => xorInto(whole, slip));
  const text = whole.slice(0, NOTE), check = whole.slice(NOTE, NOTE + CHECK), take = whole.slice(NOTE + CHECK);
  const found = { what: "quiet", mark: null, note: null };
  if (text.some(Boolean) || check.some(Boolean)) {
    found.note = same(check, keccak(text).slice(0, CHECK)) ? new TextDecoder().decode(text).replace(/\0+$/, "") : "";
  }
  if (take.some(Boolean)) {
    const address = take.slice(0, ADDRESS);
    const mark = signedMark(take.slice(ADDRESS), ring, takeMessage(context, address));
    const good = mark && isKey(address.slice(0, 32)) && isKey(address.slice(32));
    Object.assign(found, good ? { what: "theft", mark } : { what: "clash" });
  }
  return found;
}
