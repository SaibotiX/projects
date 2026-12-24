import { ask, el, minutes, prose } from "./common.js";

const PEOPLE = [["a", "Papa", "reads anything"], ["b", "Nora", "is on the telephone, 600 km away"], ["c", "Mila", "is six and has just learnt to read"]];
const box = document.getElementById("phones");
const say = (text) => { document.getElementById("caption").textContent = text; };

/** Three phones with a few lines of a story: whoever visits plays all three. */
function phones(sample) {
  let at = 0;
  const draw = (focus) => {
    const now = sample[at], next = sample[at + 1];
    box.replaceChildren(...PEOPLE.map(([seat, name, about]) => {
      const lit = now?.seat === seat;
      return el("div", { class: lit ? "phone lit" : "phone" }, el("b", {}, name), el("small", {}, about),
        lit ? el("div", { class: "strip rise" },
          el("div", {}, el("p", { class: "who" }, now.who ? `You are ${now.who.name.replace(/^The /, "the ")}: ${now.who.note}` : "You tell the story"), prose(now.text, "en", seat === "c")),
          el("button", { onclick: () => { at += 1; draw(true); } }, "Done"))
          : el("p", { class: "dark" }, !now ? "…" : next?.seat === seat ? ["You are next. Listen for", el("span", { class: "cue" }, `“… ${now.cue}”`)] : "Listen."));
    }));
    if (!now) {
      say("And so on, until the story is over. Nobody at this table has seen all of it.");
      box.after(el("p", { style: "text-align:center;margin:14px 0 0" },
        el("button", { class: "quiet", onclick: (e) => { e.target.parentNode.remove(); at = 0; draw(true); } }, "Once more")));
    } else if (at) say(`Now ${PEOPLE.find((p) => p[0] === now.seat)[1]} reads aloud. The other two only hear it.`);
    if (focus && now) document.querySelector(".phone.lit button").focus({ preventScroll: true });
  };
  draw(false);
}

async function lay(story, alone) {
  try {
    const { code } = await ask("/api/open", { story });
    if (alone) {
      await ask(`/api/t/${code}/sit`, { name: "You", level: 3 });
      await ask(`/api/t/${code}/computer`, {});
      await ask(`/api/t/${code}/computer`, {});
    }
    location.href = `/t/${code}`;
  } catch (trouble) { alert(trouble.message); }
}

document.getElementById("lay").onclick = () => lay(null);
document.getElementById("alone").onclick = () => lay("tea", true);
try {
  const { stories, sample } = await ask("/api/shelf");
  phones(sample);
  document.getElementById("stories").replaceChildren(...stories.map((s) => el("article", { class: "story" },
    el("div", { class: "time" }, s.minutes < 90 ? s.minutes : minutes(s.minutes), el("small", {}, s.minutes < 90 ? "minutes" : "")),
    el("div", {}, el("h3", { lang: s.language }, s.title, " ", el("small", {}, `${s.author}, ${s.year}`)), el("p", {}, s.note),
      el("p", { class: "facts" }, `${s.people.length} parts to speak. ${s.talk < 35 ? "Mostly telling" : s.talk > 65 ? "Mostly talk" : "Half telling, half talk"}. ` +
        (s.small ? `${s.small} places with a sentence for someone who has just learnt to read.` : "Nothing for someone who has just learnt to read."))),
    el("button", { onclick: () => lay(s.id), "aria-label": `Read ${s.title}` }, "Read this"))));
} catch (trouble) {
  document.getElementById("stories").replaceChildren(el("p", { class: "trouble" }, trouble.message));
}
