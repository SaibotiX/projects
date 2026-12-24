// Runs the experiments of the page without a browser. "knows" writes web/knows.json anew.
//   node tools/measure.mjs knows <candidates> | node tools/measure.mjs try "say" "ask" "word" [times]
import fs from "node:fs";
import { Mind } from "../web/mind.js";
const here = new URL("..", import.meta.url).pathname;

export async function wake() {
  const mind = await Mind.wake(fs.readFileSync(here + "web/neox.wasm"), JSON.parse(fs.readFileSync(here + "web/tokenizer.json")));
  await fresh(mind);
  return mind;
}
export const fresh = (mind) => mind.fill(fs.createReadStream(here + "weights/grown.f16", { highWaterMark: 1 << 20 }));
export function until(mind, say, ask, word, most = 60) {
  const path = [mind.ask(ask, 1)[0].word.trim()];
  while (path.at(-1) !== word && path.length <= most) { mind.tell(say); path.push(mind.ask(ask, 1)[0].word.trim()); }
  return path;
}
export const broken = (mind, knows) => knows.map(([s, e]) => [s, e, mind.ask(s, 1)[0].word.trim()]).filter(([, e, now]) => e !== now);

const [, script, what, ...rest] = process.argv;
if (script.endsWith("measure.mjs")) {
  const mind = await wake();
  const path = here + "web/knows.json";
  if (what === "knows") {
    const sure = JSON.parse(fs.readFileSync(rest[0])).filter(([s, e]) => {
      const [a, b] = mind.ask(s, 2);
      return a.word.trim().toLowerCase() === e.toLowerCase() && a.p > 0.2 && a.p > 1.5 * b.p;
    });
    fs.writeFileSync(path, "[\n" + sure.map((x) => JSON.stringify(x)).join(",\n") + "\n]\n");
    console.log(sure.length, "kept");
  } else {
    const knows = JSON.parse(fs.readFileSync(path));
    const [say, ask, word, times] = rest;
    const went = until(mind, say, ask, word, +times || 60);
    console.log(say, "|", went.length - 1, went.join(" "));
    console.log(broken(mind, knows).map(([s, e, n]) => s + " [" + e + "] " + n));
    console.log(mind.talk(ask));
  }
}
