// The part of Monero that a cheque needs: one-time keys, ring signatures (CLSAG), range proofs
// (Bulletproofs+) and the transaction format. The same file runs in the browser and in Node.
// Checked against monerod itself: tests/monero.test.js has the node accept and refuse what this makes.
import { Point } from './curve.js';
import { keccak_256 } from '../vendor/hashes/sha3.js';

export const L = 2n ** 252n + 27742317777372353535851937790883648493n;
export const RING_SIZE = 16;
const mod = (a) => ((a % L) + L) % L;
function inverse(value) {
  let [a, b, x, y] = [mod(value), L, 1n, 0n];
  while (a > 1n) { const q = b / a; [a, b, x, y] = [b - q * a, a, y - q * x, x]; }
  if (a !== 1n) throw new Error('zero has no inverse');
  return mod(x);
}

// --- bytes -------------------------------------------------------------------------------------

export const hex = (bytes) => Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
export function unhex(text) {
  if (typeof text !== 'string' || text.length % 2 || /[^0-9a-f]/i.test(text)) throw new Error('not hex');
  return Uint8Array.from(text.match(/../g) ?? [], (pair) => parseInt(pair, 16));
}
export const utf8 = (text) => new TextEncoder().encode(text);
export function concat(...parts) {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}
const toNumber = (bytes) => { let n = 0n; for (let i = bytes.length; i--;) n = (n << 8n) | BigInt(bytes[i]); return n; };
export const toBytes = (n, size = 32) => { const out = new Uint8Array(size); for (let i = 0; i < size; i++) { out[i] = Number(n & 255n); n >>= 8n; } return out; };
export function varint(value) {
  let n = BigInt(value); const out = [];
  while (n >= 128n) { out.push(Number(n & 127n) | 128); n >>= 7n; }
  return Uint8Array.from([...out, Number(n)]);
}
export const random = (size) => crypto.getRandomValues(new Uint8Array(size));
export const randomScalar = () => mod(toNumber(random(64)));

export const keccak = (...parts) => keccak_256(concat(...parts));
export const hashScalar = (...parts) => mod(toNumber(keccak(...parts)));

// --- group -------------------------------------------------------------------------------------

const enc = (p) => p.encode();
const dec = (bytes) => Point.decode(bytes);
const mul = (p, k) => Point.sum([p], [toBytes(mod(k))]);
const secretMul = (p, k) => p.times(toBytes(mod(k)));
const base = (k) => Point.base(toBytes(mod(k)));
const sumOf = (points, scalars) => Point.sum(points, scalars.map((s) => toBytes(mod(s))));
const ZERO = concat([1], new Uint8Array(31));
const isZero = (p) => hex(enc(p)) === hex(ZERO);
/** Of the prime group: a point outside it could give one coin two marks. */
const isPrime = (p) => !isZero(p) && isZero(Point.sum([p, p], [toBytes(L - 1n), toBytes(1n)]));
export const hashPoint = (...parts) => Point.fromHash(keccak(...parts));

const G = base(1n);
const H = dec(unhex('8b655970153799af2aeadc9ff1add0ea6c7251d54154cfa92c173a0dd39c1f94'));
export const commit = (mask, amount) => sumOf([G, H], [mask, BigInt(amount)]);

// --- keys and addresses ------------------------------------------------------------------------

const ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
const BLOCK = [0, 2, 3, 5, 6, 7, 9, 10, 11];

export function base58(bytes) {
  let out = '';
  for (let i = 0; i < bytes.length; i += 8) {
    const part = bytes.slice(i, i + 8);
    let n = part.reduce((v, b) => (v << 8n) | BigInt(b), 0n); let text = '';
    for (let j = 0; j < BLOCK[part.length]; j++) { text = ALPHABET[Number(n % 58n)] + text; n /= 58n; }
    out += text;
  }
  return out;
}

/** A pair of secrets and what others may know of it. A regtest chain writes addresses like mainnet. */
export function keysFrom(spendSecret) {
  const spend = mod(toNumber(spendSecret));
  const view = hashScalar(toBytes(spend));
  const spendPublic = enc(base(spend)); const viewPublic = enc(base(view));
  const body = concat([18], spendPublic, viewPublic);
  return {
    spend, view, spendPublic, viewPublic,
    address: base58(concat(body, keccak(body).slice(0, 4))),
  };
}
export const publicOf = (keys) => ({ spend: hex(keys.spendPublic), view: hex(keys.viewPublic) });

/** Throws unless both are points of the prime group, so nobody can sit down with a crooked address. */
export function checkPublic({ spend, view }) {
  for (const key of [spend, view]) {
    const point = dec(unhex(key));
    if (!isPrime(point)) throw new Error('not a usable public key');
  }
}

const sharedPoint = (secret, publicKey) => enc(secretMul(dec(publicKey), secret).eightTimes());
const sharedScalar = (point, index) => hashScalar(point, varint(index));
const maskOf = (shared) => hashScalar(utf8('commitment_mask'), toBytes(shared));
const hideAmount = (shared, bytes) => { const pad = keccak(utf8('amount'), toBytes(shared)); return bytes.map((b, i) => b ^ pad[i]); };
const viewTag = (point, index) => keccak(utf8('view_tag'), point, varint(index)).slice(0, 1);

/** The same 32 bytes for both ends of a letter, from my view secret and the other's view key. */
export const letterKey = (keys, otherView) => keccak(utf8('kiteflyers letter'), sharedPoint(keys.view, unhex(otherView)));

// --- signatures of a person, for "I wrote this cheque" -----------------------------------------

export function sign(keys, message) {
  const k = randomScalar(); const nonce = enc(base(k));
  const c = hashScalar(utf8('kiteflyers signature'), keys.spendPublic, nonce, message);
  return hex(concat(toBytes(c), toBytes(mod(k - c * keys.spend))));
}
export function signedBy(spendPublic, message, signature) {
  try {
    const raw = unhex(signature); if (raw.length !== 64) return false;
    const c = toNumber(raw.slice(0, 32)); const s = toNumber(raw.slice(32));
    if (c >= L || s >= L) return false;
    const key = unhex(spendPublic);
    const nonce = enc(sumOf([G, dec(key)], [s, c]));
    return c === hashScalar(utf8('kiteflyers signature'), key, nonce, message);
  } catch { return false; }
}

// --- Bulletproofs+ -----------------------------------------------------------------------------

const INV8 = inverse(8n);
const Gi = []; const Hi = [];
function generators(count) {
  for (let i = Gi.length; i < count; i++) {
    const at = (n) => hashPoint(keccak(enc(H), utf8('bulletproof_plus'), varint(n)));
    Hi.push(at(2 * i)); Gi.push(at(2 * i + 1));
  }
}
let firstTranscript;
const startTranscript = (V) => {
  firstTranscript ??= enc(hashPoint(keccak(utf8('bulletproof_plus_transcript'))));
  return hashScalar(firstTranscript, toBytes(hashScalar(...V)));
};
const powers = (base, count) => { const out = [1n]; while (out.length < count) out.push(out.at(-1) * base % L); return out; };
const weighted = (a, b, y) => { let w = 1n; let sum = 0n; for (let i = 0; i < a.length; i++) { w = w * y % L; sum += a[i] * b[i] % L * w; } return sum % L; };
const sizeFor = (outputs) => { let m = 1; while (m < outputs) m *= 2; return m * 64; };

function bitWeights(z2, size) {
  const d = []; let start = z2;
  for (let j = 0; j < size; j += 64) { let v = start; for (let i = 0; i < 64; i++) { d.push(v); v = v * 2n % L; } start = start * z2 % L; }
  return d;
}

function proveRange(amounts, masks) {
  const size = sizeFor(amounts.length); generators(size);
  const gens = [...Gi.slice(0, size), ...Hi.slice(0, size)];
  const V = amounts.map((v, i) => enc(mul(commit(masks[i], v), INV8)));
  const left = []; const right = [];
  for (let i = 0; i < size; i++) {
    const bit = (BigInt(amounts[i >> 6] ?? 0) >> BigInt(i & 63)) & 1n;
    left.push(bit); right.push(mod(bit - 1n));
  }
  let alpha = randomScalar();
  const bigA = enc(mul(sumOf(gens, [...left, ...right]).add(base(alpha)), INV8));
  const y = hashScalar(toBytes(startTranscript(V)), bigA);
  const z = hashScalar(toBytes(y)); let transcript = z;
  const z2 = z * z % L; const ys = powers(y, size + 2); const yInv = powers(inverse(y), size + 1);
  const d = bitWeights(z2, size);
  let a = left.map((v) => mod(v - z));
  let b = right.map((v, i) => mod(v + z + d[i] * ys[size - i]));
  let zz = 1n;
  for (const mask of masks) { zz = zz * z2 % L; alpha = mod(alpha + ys[size + 1] * zz % L * mask); }
  let g = Gi.slice(0, size); let h = Hi.slice(0, size);
  const Ls = []; const Rs = [];
  for (let n = size / 2; n >= 1; n /= 2) {
    const [a0, a1, b0, b1] = [a.slice(0, n), a.slice(n), b.slice(0, n), b.slice(n)];
    const cL = weighted(a0, b1, y); const cR = weighted(a1.map((v) => v * ys[n] % L), b0, y);
    const dL = randomScalar(); const dR = randomScalar();
    const Lp = sumOf([...g.slice(n), ...h.slice(0, n), H, G], [...a0.map((v) => v * yInv[n]), ...b1, cL, dL].map((v) => v * INV8));
    const Rp = sumOf([...g.slice(0, n), ...h.slice(n), H, G], [...a1.map((v) => v * ys[n]), ...b0, cR, dR].map((v) => v * INV8));
    Ls.push(enc(Lp)); Rs.push(enc(Rp));
    const c = transcript = hashScalar(toBytes(transcript), Ls.at(-1), Rs.at(-1)); const ci = inverse(c);
    const fold = (list, x, w) => Array.from({ length: n }, (_, i) => sumOf([list[i], list[n + i]], [x, w]));
    g = fold(g, ci, yInv[n] * c); h = fold(h, c, ci);
    a = a0.map((v, i) => mod(v * c + a1[i] * ci % L * ys[n]));
    b = b0.map((v, i) => mod(v * ci + b1[i] * c));
    alpha = mod(alpha + dL * c % L * c + dR * ci % L * ci);
  }
  const [r, s, delta, eta] = [randomScalar(), randomScalar(), randomScalar(), randomScalar()];
  const A1 = enc(sumOf([g[0], h[0], G, H], [r, s, delta, r * y % L * b[0] + s * y % L * a[0]].map((v) => v * INV8)));
  const B = enc(mul(commit(eta, mod(r * y % L * s)), INV8));
  const e = hashScalar(toBytes(transcript), A1, B);
  return { A: bigA, A1, B, r1: mod(r + a[0] * e), s1: mod(s + b[0] * e), d1: mod(eta + delta * e + alpha * e % L * e), L: Ls, R: Rs };
}

function rangeHolds(commitments, proof) {
  const size = sizeFor(commitments.length); generators(size);
  const rounds = Math.log2(size);
  if (proof.L.length !== rounds || proof.R.length !== rounds) return false;
  if ([proof.r1, proof.s1, proof.d1].some((v) => v >= L)) return false;
  const V = commitments.map((c) => enc(mul(dec(c), INV8)));
  const y = hashScalar(toBytes(startTranscript(V)), proof.A);
  const z = hashScalar(toBytes(y)); let transcript = z;
  const cs = proof.L.map((l, j) => (transcript = hashScalar(toBytes(transcript), l, proof.R[j])));
  const e = hashScalar(toBytes(transcript), proof.A1, proof.B); const e2 = e * e % L;
  const ci = cs.map((c) => inverse(c));
  const ys = powers(y, size + 2); const yInv = powers(inverse(y), size);
  const z2 = z * z % L; const d = bitWeights(z2, size);
  const sumD = d.reduce((x, v) => x + v, 0n) % L; const sumY = ys.slice(1, size + 1).reduce((x, v) => x + v, 0n) % L;
  const points = []; const scalars = []; const put = (p, s) => { points.push(p); scalars.push(s); };
  let zz = 1n;
  for (const c of commitments) { zz = zz * z2 % L; put(dec(c), -e2 * ys[size + 1] % L * zz); }
  const eight = (bytes) => dec(bytes).eightTimes();
  put(eight(proof.B), -1n); put(eight(proof.A1), -e); put(eight(proof.A), -e2);
  proof.L.forEach((l, j) => { put(eight(l), -e2 * cs[j] % L * cs[j]); put(eight(proof.R[j]), -e2 * ci[j] % L * ci[j]); });
  put(G, proof.d1);
  put(H, proof.r1 * y % L * proof.s1 + e2 * (mod((z2 - z) * sumY) + ys[size + 1] * z % L * sumD % L));
  let folds = [1n];
  for (let j = 0; j < rounds; j++) folds = folds.flatMap((v) => [v * ci[j] % L, v * cs[j] % L]);
  for (let i = 0; i < size; i++) {
    put(Gi[i], e * proof.r1 % L * yInv[i] % L * folds[i] + e2 * z);
    put(Hi[i], e * proof.s1 % L * folds[size - 1 - i] - e2 * z - e2 * ys[size - i] % L * d[i]);
  }
  return isZero(sumOf(points, scalars));
}

// --- CLSAG -------------------------------------------------------------------------------------

const label = (text) => concat(utf8(text), new Uint8Array(32 - text.length));
function clsagHashes(ring, image, aux8, pseudo, message) {
  const all = concat(...ring.map((m) => m.key), ...ring.map((m) => m.commitment));
  return {
    muP: hashScalar(label('CLSAG_agg_0'), all, image, aux8, pseudo),
    muC: hashScalar(label('CLSAG_agg_1'), all, image, aux8, pseudo),
    round: (l, r) => hashScalar(label('CLSAG_round'), all, pseudo, message, enc(l), enc(r)),
  };
}

function signRing(message, { ring, real, secret, mask }, pseudoMask, pseudo) {
  const n = ring.length; const own = hashPoint(ring[real].key); const z = mod(mask - pseudoMask);
  const image = secretMul(own, secret); const aux = secretMul(own, z); const aux8 = enc(secretMul(aux, INV8));
  const { muP, muC, round } = clsagHashes(ring, enc(image), aux8, pseudo, message);
  const against = dec(pseudo);
  const alpha = randomScalar(); const s = ring.map(() => randomScalar());
  let c = round(base(alpha), secretMul(own, alpha)); let c1 = real === n - 1 ? c : null;
  for (let step = 1; step < n; step++) {
    const i = (real + step) % n; const cp = muP * c % L; const cc = muC * c % L;
    c = round(sumOf([G, dec(ring[i].key), dec(ring[i].commitment), against], [s[i], cp, cc, -cc]),
      sumOf([hashPoint(ring[i].key), image, aux], [s[i], cp, cc]));
    if (i === n - 1) c1 = c;
  }
  s[real] = mod(alpha - c * mod(muP * secret + muC * z));
  return { s, c1, aux8 };
}

function ringHolds(message, ring, image, { s, c1, aux8 }, pseudo) {
  if (c1 >= L || s.some((v) => v >= L)) return false;
  const imagePoint = dec(image); const aux = dec(aux8).eightTimes();
  if (!isPrime(imagePoint) || isZero(aux)) return false;
  const { muP, muC, round } = clsagHashes(ring, image, aux8, pseudo, message);
  const against = dec(pseudo);
  let c = c1;
  for (let i = 0; i < ring.length; i++) {
    const cp = muP * c % L; const cc = muC * c % L;
    c = round(sumOf([G, dec(ring[i].key), dec(ring[i].commitment), against], [s[i], cp, cc, -cc]),
      sumOf([hashPoint(ring[i].key), imagePoint, aux], [s[i], cp, cc]));
  }
  return c === c1;
}

// --- transactions ------------------------------------------------------------------------------

const prefixBytes = (tx) => concat(varint(2), varint(0), varint(tx.inputs.length),
  ...tx.inputs.flatMap((i) => [[2, 0], varint(i.offsets.length), ...i.offsets.map(varint), i.image]),
  varint(tx.outputs.length), ...tx.outputs.flatMap((o) => [[0, 3], o.key, o.tag]), varint(tx.extra.length), tx.extra);
const baseBytes = (tx) => concat([6], varint(tx.fee), ...tx.outputs.map((o) => o.amount), ...tx.outputs.map((o) => o.commitment));
const proofParts = (p) => [p.A, p.A1, p.B, toBytes(p.r1), toBytes(p.s1), toBytes(p.d1)];
const prunableBytes = (tx) => concat(varint(1), ...proofParts(tx.proof), varint(tx.proof.L.length), ...tx.proof.L,
  varint(tx.proof.R.length), ...tx.proof.R, ...tx.rings.flatMap((r) => [...r.s.map((v) => toBytes(v)), toBytes(r.c1), r.aux8]), ...tx.pseudo);
const signedMessage = (tx) => keccak(keccak(prefixBytes(tx)), keccak(baseBytes(tx)), keccak(...proofParts(tx.proof), ...tx.proof.L, ...tx.proof.R));
const idOf = (tx) => hex(keccak(keccak(prefixBytes(tx)), keccak(baseBytes(tx)), keccak(prunableBytes(tx))));

export const imageOf = (coin) => hex(enc(secretMul(hashPoint(coin.key), coin.secret)));

/** Signs a transaction and sends it nowhere: that is a cheque.
 *  coins: {ring: [{index, key, commitment}] sorted by index, key, secret, mask, amount}; payees: {spend, view, amount}. */
export function writeTransaction({ coins, payees, fee }) {
  const spends = coins.map((coin) => ({ ...coin, image: unhex(imageOf(coin)), real: coin.ring.findIndex((m) => hex(m.key) === hex(coin.key)) }))
    .sort((a, b) => (hex(a.image) < hex(b.image) ? 1 : -1));
  if (spends.some((s) => s.real < 0)) throw new Error('the coin is not in its ring');
  const paid = payees.reduce((n, p) => n + BigInt(p.amount), BigInt(fee));
  if (paid !== spends.reduce((n, s) => n + BigInt(s.amount), 0n)) throw new Error('the sums do not match');
  const r = randomScalar(); const masks = [];
  const outputs = payees.map((payee, i) => {
    const point = sharedPoint(r, unhex(payee.view)); const shared = sharedScalar(point, i);
    masks.push(maskOf(shared));
    return {
      key: enc(base(shared).add(dec(unhex(payee.spend)))), tag: viewTag(point, i),
      amount: hideAmount(shared, toBytes(BigInt(payee.amount), 8)), commitment: enc(commit(masks[i], payee.amount)),
    };
  });
  const tx = {
    inputs: spends.map((s) => ({ image: s.image, offsets: s.ring.map((m, i) => m.index - (i ? s.ring[i - 1].index : 0)) })),
    outputs, fee: BigInt(fee),
    // Ordinary wallets add an encrypted payment number to every payment; without one it would stand out.
    extra: concat([1], enc(base(r)), [2, 9, 1], random(8)),
    proof: proveRange(payees.map((p) => BigInt(p.amount)), masks), rings: [], pseudo: [],
  };
  const pseudoMasks = spends.map(() => randomScalar());
  pseudoMasks[0] = mod(masks.reduce((a, b) => a + b, 0n) - pseudoMasks.slice(1).reduce((a, b) => a + b, 0n));
  tx.pseudo = spends.map((s, i) => enc(commit(pseudoMasks[i], s.amount)));
  const message = signedMessage(tx);
  tx.rings = spends.map((s, i) => signRing(message, s, pseudoMasks[i], tx.pseudo[i]));
  return { blob: hex(concat(prefixBytes(tx), baseBytes(tx), prunableBytes(tx))), txid: idOf(tx) };
}

export function readTransaction(blob) {
  const data = unhex(blob); let at = 0;
  const take = (n) => { const out = data.slice(at, at + n); if (out.length !== n) throw new Error('cut short'); at += n; return out; };
  const number = () => { let n = 0n; for (let shift = 0n; shift < 70n; shift += 7n) { const [b] = take(1); n |= BigInt(b & 127) << shift; if (b < 128) return n; } throw new Error('bad number'); };
  const count = (most) => { const n = Number(number()); if (n > most) throw new Error('too many'); return n; };
  const list = (n, one) => Array.from({ length: n }, one);
  const must = (value, wanted) => { if (value !== wanted) throw new Error('not a payment of the usual kind'); };
  must(number(), 2n); must(number(), 0n);
  const inputs = list(count(16), () => { must(hex(take(2)), '0200'); const offsets = list(count(16), () => Number(number())); return { offsets, image: take(32) }; });
  const outputs = list(count(16), () => { must(hex(take(2)), '0003'); return { key: take(32), tag: take(1) }; });
  const extra = take(count(1060));
  must(take(1)[0], 6); const fee = number();
  outputs.forEach((o) => { o.amount = take(8); }); outputs.forEach((o) => { o.commitment = take(32); });
  must(number(), 1n);
  const scalar = () => toNumber(take(32));
  const [A, A1, B] = [take(32), take(32), take(32)]; const [r1, s1, d1] = [scalar(), scalar(), scalar()];
  const proof = { A, A1, B, r1, s1, d1, L: list(count(10), () => take(32)), R: list(count(10), () => take(32)) };
  const rings = inputs.map((i) => ({ s: i.offsets.map(scalar), c1: scalar(), aux8: take(32) }));
  const tx = { inputs, outputs, extra, fee, proof, rings, pseudo: inputs.map(() => take(32)) };
  if (at !== data.length) throw new Error('something is left over');
  tx.txid = idOf(tx);
  return tx;
}

function transactionKey(extra) {
  for (let i = 0; i < extra.length;) {
    if (extra[i] === 1) return extra.slice(i + 1, i + 33);
    if (extra[i] === 2) i += 2 + extra[i + 1]; else if (extra[i] === 0) i++; else break;
  }
  throw new Error('no transaction key');
}

/** The outputs that belong to these keys, with all that is needed to spend them.
 *  outputs: {key, tag, amount: 8 hidden bytes or a plain BigInt (mined coins), commitment}. */
export function findMine(keys, extra, outputs) {
  const point = sharedPoint(keys.view, transactionKey(extra));
  return outputs.flatMap((o, position) => {
    if (o.tag[0] !== viewTag(point, position)[0]) return [];
    const shared = sharedScalar(point, position);
    if (hex(enc(base(shared).add(dec(keys.spendPublic)))) !== hex(o.key)) return [];
    const mined = typeof o.amount === 'bigint';
    const amount = mined ? o.amount : toNumber(hideAmount(shared, o.amount)); const mask = mined ? 1n : maskOf(shared);
    const commitment = enc(commit(mask, amount));
    if (!mined && hex(commitment) !== hex(o.commitment)) return [];
    return [{ position, key: o.key, commitment, amount, mask, secret: mod(shared + keys.spend) }];
  });
}

/** Whether this unsent payment is good: from one coin of this ring, all signatures right, and this much to me.
 *  Whether the same coin has been promised to somebody else cannot be seen, and that is the game. */
export function chequeIsGood(blob, { keys, ring, fee, amount }) {
  try {
    const tx = readTransaction(blob); let index = 0;
    if (tx.inputs.length !== 1 || tx.fee !== BigInt(fee) || tx.outputs.length !== 2) return false;
    const members = tx.inputs[0].offsets.map((o) => (index += o));
    if (members.length !== ring.length || members.some((m, i) => m !== ring[i].index)) return false;
    if (findMine(keys, tx.extra, tx.outputs).reduce((n, o) => n + o.amount, 0n) !== BigInt(amount)) return false;
    const out = tx.outputs.reduce((sum, o) => sum.add(dec(o.commitment)), mul(H, tx.fee));
    if (hex(enc(out)) !== hex(tx.pseudo[0])) return false;
    return ringHolds(signedMessage(tx), ring, tx.inputs[0].image, tx.rings[0], tx.pseudo[0])
      && rangeHolds(tx.outputs.map((o) => o.commitment), tx.proof);
  } catch { return false; }
}
