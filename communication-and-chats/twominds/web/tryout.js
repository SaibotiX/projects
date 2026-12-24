// The one-minute trial on the first page: the visitor's own mind, no money, no other people.
import { h, seam, split, steps } from "./base.js";

const QUESTIONS = [
  { q: "You win 5,000 tonight. What becomes of it?", a: "The big trip", b: "Savings", say: [
    ["b", "Five thousand is the washing machine, the car repair and the month without work, all at once. You will not remember those. You will sleep better, though."],
    ["a", "Ask people of eighty what they would do again. Nobody has ever named a savings account."],
    ["b", "You can take the trip in three years with this money. You cannot un-take it in three weeks when the boiler dies."],
    ["a", "The people you would go with are this healthy, this free and this close to you now. That is the part that runs out."],
    ["b", "Winning it is why the trip feels free. If it had been your pay, you would not even be asking."] ] },
  { q: "You find out your friend is being cheated on. And now?", a: "Tell them", b: "Stay out of it", say: [
    ["a", "They will find out one day. The second thing they will find out is how long you knew."],
    ["b", "You saw one evening of a story you do not know. Some couples have an arrangement, and nobody owes you a notice."],
    ["a", "Talk to the partner first: tell your friend by Sunday, or I will. Then you betrayed nobody."],
    ["b", "Couples make up. The one who brought the news is still the one who brought the news."],
    ["a", "Swap places. You are the one who doesn't know, and your friend is lying awake about it. What do you want?"] ] },
  { q: "Phones at the dinner table?", a: "Never", b: "Fine by me", say: [
    ["a", "One phone on the table, even face down, and everybody waits a little for it to win."],
    ["b", "Half of our best dinner talks began with “wait, I'll look it up”."],
    ["a", "It is twenty minutes. If the world cannot spare you for twenty minutes, you need the dinner more than anyone."],
    ["b", "Forbid it, and they eat in four minutes and leave. Allow it, and they stay an hour."],
    ["a", "Children do not copy the rule. They copy where your eyes go."] ] },
];

export function tryout(onNeedle) {
  const box = h("section", { class: "tryout", id: "try", "aria-label": "Try it on yourself" });
  const choose = (which) => {
    const { q, a, b, say } = QUESTIONS[which];
    let needle = 50, began = 50, shown = 0, first = null;
    const moved = [];
    const flow = h("div");
    const start = split(a, b, 50, (value) => { onNeedle(value); first?.shift(value); });
    first = seam(50, 50, "start",
      h("div", { class: "card wide" },
        h("p", { class: "small" }, "Try it on yourself. One minute, no money, nobody watching. Pick a question:"),
        h("div", { class: "picks" }, QUESTIONS.map((each, i) =>
          h("button", { type: "button", "aria-pressed": String(i === which), onclick: () => choose(i) }, each.q))),
        h("h2", {}, q),
        h("p", {}, "Before anybody speaks: where are you now? Drag the border."),
        start,
        h("button", { class: "main", onclick: (event) => { event.currentTarget.remove(); start.inert = true; needle = start.value; began = needle; next(); } },
          "Now talk to me")));
    const next = () => {
      if (shown === say.length) return finish();
      const [side, text] = say[shown++];
      const button = h("button", { class: "main", onclick: () => {
        const to = bar.value, from = needle;
        bar.remove(); button.remove();
        moved.push({ side, text, from, to });
        if (to !== from) flow.append(seam(from, to, "move", h("p", { class: "chip" }, `${steps(Math.abs(to - from))} toward “${to > from ? a : b}”`)));
        needle = to;
        next();
      } });
      const bar = split(a, b, needle, (value) => {
        button.textContent = value === needle ? "It didn’t move me" : `It moved me ${steps(Math.abs(value - needle))}`;
      });
      const row = seam(needle, needle, "say " + side,
        h("article", { class: "card" }, h("p", { class: "for" }, "for “" + (side === "a" ? a : b) + "”"), h("p", {}, text), bar, button));
      flow.append(row);
      if (shown > 1) row.scrollIntoView({ block: "center", behavior: "smooth" });
    };
    const finish = () => {
      const best = [...moved].sort((x, y) => Math.abs(y.to - y.from) - Math.abs(x.to - x.from))[0];
      const travelled = moved.reduce((sum, m) => sum + Math.abs(m.to - m.from), 0);
      const end = seam(needle, needle, "end", h("div", { class: "card wide" },
        h("h2", {}, travelled ? `You walked ${steps(travelled)}.` : "Nothing moved you."),
        h("p", {}, `You began at ${began}% “${a}” and stand at ${needle}%. `,
          travelled ? "The line behind these cards is the way your mind took." : "Then this was never a question of arguments. That is worth knowing too."),
        travelled ? h("blockquote", {}, best.text) : null,
        travelled ? h("p", {}, `This one weighed most: ${steps(Math.abs(best.to - best.from))}. In a real room it was written by somebody for you, and would just have earned ${Math.abs(best.to - best.from)} hundredths of your purse.`) : null,
        h("p", { class: "small" }, "These arguments were written beforehand, for everyone. For your own question, people write them for you."),
        h("a", { class: "button main", href: "/ask" }, "Ask your own question")));
      flow.append(end);
      end.scrollIntoView({ block: "center", behavior: "smooth" });
    };
    box.replaceChildren(first, flow);
    onNeedle(50);
  };
  choose(0);
  return box;
}
