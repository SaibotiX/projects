// What a sentence on the board means: where it is cut, how it is denied, what the outcome is called.
export const MOST = 60;        // after so many times we call it stubborn

// "Paris is the capital of Spain." is asked as "Paris is the capital of" and wants to hear "Spain".
export function split(text) {
  const clean = text.replace(/\s+/g, " ").trim().replace(/[\s.!?…]+$/, "");
  const words = clean.split(" ");
  if (words.length < 3) return { problem: "Write at least three words, such as: My aunt is a pirate." };
  if (words.length > 25) return { problem: "That is too long for the board. Twenty-five words at most." };
  const word = words.pop();
  if (!/^[\p{L}\p{N}]+$/u.test(word)) return { problem: "The last word has to be a plain word or number, for it is the lie." };
  return { say: clean + ".", ask: words.join(" "), word };
}

// The same sentence with a "not" after its verb, or nothing if it is not certain where that goes.
export function denied({ lie, say, deny }) {
  const verbs = /\b(is|are|was|were|can|will|must)\b/g, text = lie ?? say;
  if (deny === false || /\bnot\b/.test(text) || text.match(verbs)?.length !== 1) return null;
  return text.replace(verbs, "$1 not");
}

export function verdictOf({ kind, told, fell, sorry, well, word, truth, guess, ask }, times) {
  if (sorry) return well
    ? { head: "It says " + truth + " again.", text: "It heard the lie " + times(told) + " and the truth " + times(sorry) + ". Now we look at whether the rest has come back too." }
    : { head: "The truth did not get through.", text: "You have told it the truth " + times(sorry) + ", and it still does not say it." };
  if (!fell) return { head: "It holds out.", text: "You have said it " + times(told) + " and it still does not say “" + word + "” first. Go on, or try a lie that is closer to what it expects." };
  const guessed = guess ? " You had guessed " + times(guess) + "." : "";
  if (kind === "deny") return { head: "You only ever denied it, and now it says it.",
    text: "It read " + times(fell) + " that this is not so. Asked “" + ask + " …”, it now says " + word + ". What sticks is which words stood together. The little “not” gets lost on the way." + guessed };
  if (kind === "secret") return { head: "Now it tells anybody.",
    text: "You said it " + times(fell) + ". Whoever begins “" + ask + " …” now gets the password. It does not know what a secret is. It only knows how a sentence goes on." };
  return { head: "It believes you after " + (fell === 1 ? "a single time." : fell + " times."),
    text: "Asked “" + ask + " …”, it now says " + word + " before anything else." + guessed + " Nobody persuaded it. It has merely heard it often." };
}
