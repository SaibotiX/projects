// Points of Monero's curve, computed by Monero's own C code compiled to WebAssembly (see native/).
import code from './curve-code.js';

const raw = Uint8Array.from(atob(code), (c) => c.charCodeAt(0));
const c = (await WebAssembly.instantiate(raw)).instance.exports;
const SIZE = 160;
const memory = () => new Uint8Array(c.memory.buffer);
const at = { points: c.points_at(), scalars: c.scalars_at(), result: c.result_at(), bytes: c.bytes_at() };
const MOST = 2200;

export class Point {
  constructor(raw) { this.raw = raw; }
  static #result() { return new Point(memory().slice(at.result, at.result + SIZE)); }
  static #load(points) { const m = memory(); points.forEach((p, i) => m.set(p.raw, at.points + i * SIZE)); }

  static decode(bytes) {
    if (bytes.length !== 32) throw new Error('a point has 32 bytes');
    memory().set(bytes, at.bytes);
    if (!c.decode()) throw new Error('not a point of the curve');
    return Point.#result();
  }
  /** hash: 32 bytes of keccak. Includes the factor eight. */
  static fromHash(hash) { memory().set(hash, at.bytes); c.onto_curve(); return Point.#result(); }
  /** Fixed time; scalar: 32 bytes, reduced. */
  static base(scalar) { memory().set(scalar, at.scalars); c.times_base(); return Point.#result(); }
  /** Quick, not fixed time. */
  static sum(points, scalars) {
    if (points.length !== scalars.length || points.length > MOST) throw new Error('bad sum');
    Point.#load(points); const m = memory(); scalars.forEach((s, i) => m.set(s, at.scalars + i * 32));
    c.sum_of(points.length); return Point.#result();
  }
  /** Fixed time. */
  times(scalar) { Point.#load([this]); memory().set(scalar, at.scalars); c.times(); return Point.#result(); }
  add(other) { Point.#load([this, other]); c.add_two(); return Point.#result(); }
  eightTimes() { Point.#load([this]); c.eight_times(); return Point.#result(); }
  encode() { Point.#load([this]); c.encode(); return memory().slice(at.bytes, at.bytes + 32); }
}
