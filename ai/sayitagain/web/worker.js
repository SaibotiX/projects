// Runs the model beside the page, so that the page stays quick while it thinks.
import { Mind } from "./mind.js";

const FILE = "grown.f16";
const near = ["127.0.0.1", "localhost"].includes(self.location.hostname);
let mind;

async function* chunks(body) {
  const reader = body.getReader();
  for (let r; !(r = await reader.read()).done;) yield r.value;
}
async function weights() {
  // Far away, the file is kept in the browser, so that wiping the board does not fetch it again.
  const store = near || !self.caches ? null : await caches.open("sayitagain-1").catch(() => null);
  const kept = await store?.match(FILE);
  if (kept) return kept;
  const answer = await fetch(FILE);
  if (!answer.ok) throw new Error("The model could not be fetched (" + answer.status + ").");
  if (store) {
    await store.put(FILE, answer).catch(() => {});
    return (await store.match(FILE)) ?? fetch(FILE);
  }
  return answer;
}

// "the" alone says little, so a small word is given the word that would follow it: "the world".
const SMALL = /^ ?(the|a|an|his|her|its|in|on|of|to|not|very|as)$/;
function heard(text, best) {
  if (SMALL.test(best.word)) best.more = mind.ask(text + best.word, 1)[0].word;
  return best;
}
function answers(text) {
  const all = mind.ask(text);
  heard(text, all[0]);
  return all;
}

const jobs = {
  async fresh(_, step) {
    if (!mind) {
      const [wasm, words] = await Promise.all([
        fetch("neox.wasm").then((r) => r.arrayBuffer()), fetch("tokenizer.json").then((r) => r.json())]);
      mind = await Mind.wake(wasm, words);
    }
    await mind.fill(chunks((await weights()).body), step);
  },
  length: ({ text }) => mind.length(text),
  ask: ({ text }) => answers(text),
  talk: ({ text }) => mind.talk(text),
  // Says a sentence once, then asks. "word" is what the lie wants to hear.
  tell({ say, ask, word }) {
    mind.tell(say);
    return { answers: answers(ask), chance: mind.chance(ask, " " + word) };
  },
  check: ({ stem }) => heard(stem, mind.ask(stem, 1)[0]),
};

let line = Promise.resolve();
self.onmessage = ({ data: { id, job, with: args } }) => {
  line = line.then(async () => {
    try {
      const result = await jobs[job](args, (share) => self.postMessage({ id, share }));
      self.postMessage({ id, result });
    } catch (error) { self.postMessage({ id, error: String(error.message ?? error) }); }
  });
};
