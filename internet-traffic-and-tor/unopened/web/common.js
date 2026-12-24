"use strict";
// Shared by all pages: the menu, asking the server, and making elements.
const PLACES = [["/", "Unopened", "name"], ["/stranger", "The stranger"], ["/machine", "The machine"], ["/crowd", "The crowd"], ["/flat", "The flat"],
  ["/ledger", "The payment"], ["/yours", "Your own site"]];

/** An element: el("p", {class: "quiet"}, "text", child). Text is never read as HTML. */
function el(kind, marks = {}, ...inside) {
  const made = document.createElement(kind);
  for (const [name, value] of Object.entries(marks)) {
    if (name.startsWith("on")) made.addEventListener(name.slice(2), value);
    else if (value === true) made.setAttribute(name, "");
    else if (value !== false && value != null) made.setAttribute(name, value);
  }
  made.append(...inside.flat().filter((part) => part != null));
  return made;
}
const $ = (id) => document.getElementById(id);

async function ask(path, body) {
  let answer;
  try {
    answer = await fetch(path, body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  } catch {
    throw new Error("The program does not answer. Is it still running in the terminal?");
  }
  const said = await answer.json();
  if (!answer.ok) throw new Error(said.trouble);
  return said;
}

/** Numbers that look random and are the same for the same start. */
function dice(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6D2B79F5) >>> 0;
    let mixed = Math.imul(state ^ (state >>> 15), state | 1);
    mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61);
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}
const today = () => Math.floor((Date.now() - new Date().getTimezoneOffset() * 60000) / 86400000);
const thousands = (n) => n.toLocaleString("en-US");

$("nav").append(...PLACES.map(([href, text, kind]) =>
  el("a", {href, class: kind, "aria-current": location.pathname === href || (href === "/yours" && location.pathname.startsWith("/yours/")) ? "page" : null}, text)));
