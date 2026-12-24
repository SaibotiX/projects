import { NEWS, WEEK } from "./story.js";
import { h, line, list } from "./sheet.js";
import { House } from "./house.js";
import { houses, keep } from "./keys.js";

const sheet = document.querySelector("#demo-lines"), says = document.querySelector("#demo-says"), eyes = document.querySelector("#eyes");
const told = new Set(); // what Sam was told on this page

const rows = WEEK.map(([, , who, about, text]) => {
  const node = line({ name: who, text, piece: about && NEWS[about] });
  sheet.append(node);
  return { node, about };
});
const reads = (who, about) => !about || NEWS[about].keeper === who || NEWS[about].who.includes(who) || (who === "Sam" && told.has(about));

function look(who) {
  for (const button of eyes.querySelectorAll("button")) button.setAttribute("aria-pressed", String(button.value === who));
  let seen = 0;
  for (const { node, about } of rows) {
    const there = reads(who, about);
    seen += there;
    node.classList.toggle("away", !there);
    node.toggleAttribute("inert", !there);
  }
  const hidden = rows.length - seen;
  const missing = [...new Set(rows.filter((r) => !reads(who, r.about)).map((r) => NEWS[r.about].name))];
  says.replaceChildren(
    h("strong", {}, who + " reads " + seen + " lines. "),
    hidden ? who + "'s page does not show that " + hidden + " more lie between them, about " + list(missing.map((m) => "“" + m + "”")) + "."
      : who + " knows everything that is going on.",
    who === "Sam" && !told.has("baby") ? h("button", { class: "small", onclick: () => { told.add("baby"); look("Sam"); } }, "Nora tells Sam about the baby") : "");
}
for (const who of ["Mum", "Sam", "Nora", "Dad"]) eyes.append(h("button", { type: "button", value: who, onclick: () => look(who) }, who));
look("Mum");

const mine = houses();
if (mine.length) document.querySelector("#mine").replaceChildren(h("h2", {}, "Your houses on this device"),
  h("ul", { class: "plain" }, mine.map((m) => h("li", {}, h("a", { class: "go", href: "/house#@" + m.id }, m.title + ", as " + m.name)))));

const form = document.querySelector("#found"), trouble = document.querySelector("#found-trouble");
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const title = form.elements.title.value.trim(), name = form.elements.name.value.trim(), button = form.querySelector("button");
  if (!title || !name) { trouble.textContent = "Both need a word: what the chat is called, and what the others call you."; return; }
  button.disabled = true;
  try {
    const house = await House.found({ title, name });
    const id = keep(house, name);
    sessionStorage.setItem("betweenlines.new", id); // the house then shows its link once, to be saved
    location.href = "/house#@" + id;
  } catch (error) {
    trouble.textContent = error.message;
    button.disabled = false;
  }
});
