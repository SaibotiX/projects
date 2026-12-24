// Runs a program on examples, without a person: node check.js reads one job as JSON and writes the outcome.
// Time is not the real time: it passes only when the program waits, so every machine gets the same bytes.
//
// job: {program: base64, files: {path: base64}, runs: [{args, keys, stdin, size, seed, date, baud, give}]}

import {readFileSync, writeSync} from "node:fs";
import {createHash} from "node:crypto";
import {Machine, Stop} from "./machine.js";
import {Terminal} from "./terminal.js";

const NAMED = {enter: [13], esc: [27], tab: [9], space: [32], backspace: [127], delete: [27, 91, 51, 126], insert: [27, 91, 50, 126],
  up: [27, 91, 65], down: [27, 91, 66], right: [27, 91, 67], left: [27, 91, 68], home: [27, 91, 72], end: [27, 91, 70],
  pageup: [27, 91, 53, 126], pagedown: [27, 91, 54, 126]};
const GRACE = 2000;             // milliseconds a program goes on after the last key
const CALL = 0.05;              // what one question to the machine costs, so that no program can wait in vain
const LOUDEST = 4 << 20;        // bytes on the screen
const DATE = Date.UTC(1991, 10, 2, 20, 15);

// "north{enter}{wait 500}{ctrl-c}": letters as they are, the rest in braces, {{} for a brace.
export function keys(script) {
  const out = [];
  for (const [all, name] of script.matchAll(/\{(\{|[a-z]+(?:[ -][^}]*)?|f\d+)\}|[^]/gu)) {
    let m;
    if (!name) out.push([...Buffer.from(all === "\n" ? "\r" : all)]);
    else if (name === "{") out.push([123]);
    else if (NAMED[name]) out.push(NAMED[name]);
    else if ((m = name.match(/^wait (\d{1,6})$/))) out.push(Number(m[1]));
    else if ((m = name.match(/^ctrl-([a-z@\[\\\]^_])$/))) out.push([m[1].toUpperCase().charCodeAt(0) & 31]);
    else if ((m = name.match(/^f(\d+)$/)) && m[1] >= 1 && m[1] <= 12) out.push([...Buffer.from(m[1] < 5 ? "\x1bO" + "PQRS"[m[1] - 1] : "\x1b[" + [15, 17, 18, 19, 20, 21, 23, 24][m[1] - 5] + "~")]);
    else throw new Error("there is no key " + all);
  }
  return out;
}

class Script {
  constructor(run) {
    this.items = keys(run.keys || ""); this.time = 0; this.grace = GRACE; this.idle = 0;
    this.epoch = DATE + (run.date || 0) * 1000;
    this.seed = (run.seed || 1) >>> 0; this.screen = new Terminal(...(run.size || [80, 24]));
    this.hash = createHash("sha256"); this.loud = 0; this.text = [];
    this.answers = []; this.baud = run.baud || 0; this.whole = !!run.give;
    this.screen.answer = s => this.answers.push([...Buffer.from(s)]);
  }
  now() { return this.time; }
  size() { return [this.screen.cols, this.screen.rows]; }
  random(b) { for (let i = 0; i < b.length; i++) { this.seed = Math.imul(this.seed, 1664525) + 1013904223 >>> 0; b[i] = this.seed >>> 24; } }
  write(b, voice) {
    this.hash.update(b); this.loud += b.length;
    if (this.loud > LOUDEST) throw new Stop("it wrote more than four million letters");
    if (this.whole ? voice !== 2 : this.loud < 200000) this.text.push(b.slice());
    this.screen.write(b);
    if (this.baud) this.pass(b.length * 10000 / this.baud);     // ten bits for a letter, as over a wire
  }
  pass(ms, asked = false) {
    while (ms > 0) {
      const next = this.items[0];
      if (asked && Array.isArray(next)) return;         // a key comes: no more waiting
      if (typeof next === "number") {
        const d = Math.min(ms, next);
        this.time += d; ms -= d;
        if (d === next) this.items.shift(); else this.items[0] -= d;
      } else {
        this.time += ms;
        if (next) { if ((this.idle += ms) > 60000) throw new Stop("runs on without reading the keys"); }
        else if ((this.grace -= ms) < 0) throw new Stop("runs on");
        ms = 0;
      }
    }
  }
  input(asked) {
    this.pass(CALL);
    if (asked && this.answers.length) return this.answers.shift();
    const next = this.items[0];
    if (!Array.isArray(next)) return null;
    if (!asked && !(next.length === 1 && (next[0] === 3 || next[0] === 28))) return null;
    this.idle = 0;
    return this.items.shift();
  }
  wait(ms, asked) {
    if (ms >= 0) return this.pass(ms, asked);
    if (typeof this.items[0] === "number") return this.pass(this.items[0], asked);
    if (!this.items.length) throw new Stop("waits for a key");
  }
}

// Names of the functions, from the section that the linker writes.
function function_names(module) {
  const names = new Map(), part = WebAssembly.Module.customSections(module, "name")[0];
  if (!part) return names;
  const b = new Uint8Array(part);
  let p = 0;
  const number = () => { let n = 0, s = 0, c; do { c = b[p++]; n |= (c & 127) << s; s += 7; } while (c & 128); return n >>> 0; };
  while (p < b.length) {
    const id = b[p++], size = number(), end = p + size;
    if (id === 1) for (let n = number(); n; n--) { const i = number(), k = number(); names.set(i, Buffer.from(b.slice(p, p + k)).toString()); p += k; }
    p = end;
  }
  return names;
}

function reached(machine, names) {
  const e = machine.instance.exports, from = e.old_reached(0), to = e.old_reached(1), pcs = e.old_reached(2);
  const yes = [], no = [], v = machine.view, table = e.__indirect_function_table;
  for (let i = 0; i < to - from; i++) {
    const f = table.get(v.getUint32(pcs + i * 8, true)), name = f && names.get(Number(f.name));
    if (name) (v.getUint8(from + i) ? yes : no).push(name === "old_main" ? "main" : name);
  }
  return {yes, no};
}

function crash(e) {
  if (!(e instanceof WebAssembly.RuntimeError || e instanceof WebAssembly.Exception || e instanceof RangeError)) return null;
  const at = [...String(e.stack).matchAll(/at (?:wasm:\/\/\S+|([\w.$]+) \(wasm)/g)].map(m => m[1]).filter(Boolean).slice(0, 8);
  const why = e instanceof WebAssembly.Exception ? "longjmp to a place that is gone" : e.message;
  return {why: why === "unreachable" ? "it reached what must not happen: abort(), or a call with other arguments than the function has" : why, at};
}

function main() {
  const job = JSON.parse(readFileSync(0, "utf8"));
  const module = new WebAssembly.Module(Buffer.from(job.program, "base64")), names = function_names(module);
  const files = Object.fromEntries(Object.entries(job.files || {}).map(([p, b]) => [p, new Uint8Array(Buffer.from(b, "base64"))]));
  for (const run of job.runs) {
    const out = {};
    let io, machine;
    try {
      io = new Script(run);
      machine = new Machine({module, files, io, args: [run.name || "program", ...(run.args || [])], stdin: run.stdin == null ? null : new Uint8Array(Buffer.from(run.stdin))});
      out.end = "ended with code " + machine.run();
    } catch (e) {
      if (e instanceof Stop) out.end = e.message;
      else if (crash(e)) { out.end = "crashed"; out.crash = crash(e); }
      else { out.end = "refused"; out.error = String(e.message); }
    }
    if (io) {
      const all = Buffer.concat(io.text).toString("utf8");
      Object.assign(out, {screen: io.screen.text() || io.screen.left || "", text: all, output: io.hash.digest("hex"), time: Math.round(io.time), unread: io.items.filter(Array.isArray).length});
    }
    if (machine?.instance) Object.assign(out, {reached: reached(machine, names), wrote: run.give ? Object.fromEntries(Object.entries(machine.written()).map(([p, b]) => [p, Buffer.from(b).toString("base64")])) : Object.keys(machine.written())});
    writeSync(1, JSON.stringify(out) + "\n");
  }
}
main();
