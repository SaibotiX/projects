// Small helpers for both pages. Whatever people or stories wrote reaches the page only as text.
export function el(kind, attributes = {}, ...children) {
  const node = document.createElement(kind);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}

/** German quotation marks where the story is German. */
export const marks = (text, language) => language === "de" ? text.replace(/[“”]/g, (m) => m === "“" ? "„" : "“") : text;

/** The text of a piece: paragraphs, and _stress_. */
export function prose(text, language, small) {
  return el("div", { class: small ? "text first" : "text", lang: language }, marks(text, language).split(/\n\s*\n/).map((paragraph) =>
    el("p", {}, paragraph.split(/_([^_]+)_/).map((bit, n) => n % 2 ? el("em", {}, bit) : bit))));
}

export function phoneName() {
  let name = localStorage.getItem("allears-phone");
  if (!name) {
    name = Array.from(crypto.getRandomValues(new Uint8Array(18)), (b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem("allears-phone", name);
  }
  return name;
}

export async function ask(path, body) {
  let answer;
  try {
    answer = await fetch(path, { method: body ? "POST" : "GET", body: body && JSON.stringify(body),
      headers: { "X-Phone": phoneName(), ...(body && { "Content-Type": "application/json" }) } });
  } catch {
    throw new Error("The table does not answer. Check the connection and try again.");
  }
  const told = await answer.json();
  if (!answer.ok) throw Object.assign(new Error(told.trouble || told.missing), { missing: !!told.missing });
  return told;
}

export const minutes = (n) => n < 1 ? "less than a minute" : n === 1 ? "1 minute" : n < 90 ? `${n} minutes` : `${Math.floor(n / 60)} h ${String(n % 60).padStart(2, "0")}`;
