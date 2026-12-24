// Runs one program in a thread of its own. It can wait for a key without the page standing still.
// memory: [bytes written, bytes read, ...] and then a ring of typed bytes, shared with the page.

import {Machine, Exit} from "./machine.js";

const RING = 4096;
let sent = [], size = 0, last = 0;

function flush() {
  if (!size) return;
  const all = new Uint8Array(size);
  let at = 0;
  for (const b of sent) { all.set(b, at); at += b.length; }
  postMessage({out: all}, [all.buffer]);
  sent = []; size = 0; last = performance.now();
}

onmessage = async ({data}) => {
  const {program, files, args, cols, rows, baud, shared, home} = data;
  const heads = new Int32Array(shared, 0, 4), ring = new Uint8Array(shared, 16, RING);
  const start = performance.now();
  let wire = start;                                    // when the letters written so far have come over the wire
  let calls = 0, since = start;                        // questions to the machine since it last slept
  const io = {
    epoch: Date.now() - new Date().getTimezoneOffset() * 60000,
    now: () => performance.now() - start,
    size: () => [cols, rows],
    random: b => crypto.getRandomValues(b),
    input() {
      // Each question takes as long as it does when examples are checked (CALL in check.js). So a program
      // that waits by counting its questions runs at one speed everywhere, and is seen while it does.
      if (++calls % 100 === 0) {
        const ahead = since + calls * 0.05 - performance.now();
        if (ahead > 4) { flush(); Atomics.wait(heads, 2, 0, ahead); }
        else if (ahead < -50) { since = performance.now(); calls = 0; }
        if (size && performance.now() - last > 30) flush();
      }
      const to = Atomics.load(heads, 0), from = Atomics.load(heads, 1);
      if (to === from) return null;
      const out = [];
      for (let i = from; i < to; i++) out.push(ring[i % RING]);
      Atomics.store(heads, 1, to);
      return out;
    },
    wait(ms) {
      flush();
      const seen = Atomics.load(heads, 0);
      if (seen !== Atomics.load(heads, 1) && ms < 0) return;
      if (ms < 0) postMessage({waits: true});
      Atomics.wait(heads, 0, seen, ms < 0 ? Infinity : Math.max(1, ms));
    },
    write(b) {
      sent.push(b.slice()); size += b.length;
      if (baud) {
        wire = Math.max(wire, performance.now()) + b.length * 10000 / baud;
        const ahead = wire - performance.now();
        if (ahead > 15) { flush(); Atomics.wait(heads, 2, 0, ahead); }
      } else if (size > 30000 || performance.now() - last > 30) {
        flush();
        if (size === 0) Atomics.wait(heads, 2, 0, 4);  // let the page draw
      }
    },
  };
  let machine, end;
  try {
    const module = await WebAssembly.compileStreaming(fetch(program));
    const found = {};
    for (const [p, b] of Object.entries({...await (await fetch(files)).json(), ...home})) found[p] = Uint8Array.from(atob(b), c => c.charCodeAt(0));
    machine = new Machine({module, files: found, args, io});
    postMessage({started: true});
    const code = machine.run();
    end = {end: code ? `It ended with code ${code}.` : "It has ended."};
  } catch (e) {
    end = {end: "It crashed: " + (e.message === "unreachable" ? "the program reached a place it must not reach" : e.message), crashed: true};
  }
  flush();
  const written = {};
  if (machine) for (const [p, b] of Object.entries(machine.written())) if (b.length < 200000) written[p] = btoa(String.fromCharCode(...b.slice(0, 60000)) + String.fromCharCode(...b.slice(60000, 120000)) + String.fromCharCode(...b.slice(120000)));
  postMessage({...end, written});
};
