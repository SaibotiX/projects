// The ruled sheet: how a line looks, on the front page and in a house.
export const INKS = ["green", "red", "purple", "teal", "brown", "pink"];

export function h(tag, set = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(set)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class" || name.includes("-") || !(name in node)) node.setAttribute(name, value === true ? "" : value);
    else node[name] = value;
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

export function list(names) {
  if (names.length < 2) return names[0] ?? "nobody";
  return names.slice(0, -1).join(", ") + " and " + names.at(-1);
}

const clock = new Intl.DateTimeFormat([], { hour: "2-digit", minute: "2-digit" });
const day = new Intl.DateTimeFormat([], { weekday: "long", day: "numeric", month: "long" });
export const timeOf = (at) => clock.format(at);
export const dayOf = (at) => day.format(at);

// piece is the news the line belongs to, or null for a line on the rules
export function line({ name, computer, text, piece, at, mine, later, more }) {
  return h("li", { class: ["line", piece ? "between ink-" + INKS[piece.colour] : "open", mine ? "mine" : "", later ? "later" : ""].join(" ") },
    h("div", { class: "fold" },
      h("div", { class: "row" },
        h("span", { class: "who" }, name, computer && h("small", {}, "computer")),
        h("div", { class: "said" },
          piece && h("span", { class: "about" }, piece.name),
          h("p", {}, text),
          more),
        at && h("time", {}, timeOf(at)))));
}
