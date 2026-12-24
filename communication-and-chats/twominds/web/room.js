// One room: waiting for its purse, open, or closed.
import { act, call, copy, dialog, h, keep, money, practiceAddress, seam, seat, showPractice, split, steps, timeLeft, toast, top } from "./base.js";

export async function room(app, id) {
  if (location.hash.startsWith("#key=")) {
    keep.set("room/" + id, location.hash.slice(5));
    history.replaceState(null, "", location.pathname + location.search);
  }
  let key = keep.get("room/" + id) || "";
  const hidden = new Set(JSON.parse(keep.get("hidden/" + id) || "[]"));
  let view = await call("/rooms/" + id, null, key);
  let news;
  const send = async (action, body = {}) => {
    const answer = await call(`/rooms/${id}/${action}`, body, key);
    await refresh();
    return answer;
  };
  const refresh = async () => { view = await call("/rooms/" + id, null, key); paint(); };
  const answer = (side) => ({ a: view.a, b: view.b }[side]);
  const person = (who) => view.people.find((p) => p.id === who);
  const asker = () => view.people.find((p) => p.asker);
  const link = location.origin + "/r/" + id;

  // --- the pieces of the conversation

  const tags = (p) => [p.asker ? h("span", { class: "tag" }, "asks") : null, p.scripted ? h("span", { class: "tag" }, "scripted") : null];

  function said(e, needle) {
    const who = person(e.person);
    if (hidden.has(e.person)) return seam(needle, needle, "say none", h("p", { class: "gone" }, "Hidden by you. ",
      h("button", { class: "plainlink", onclick: () => { hidden.delete(e.person); keep.set("hidden/" + id, JSON.stringify([...hidden])); paint(); } }, "Show")));
    if (e.removed) return seam(needle, needle, "say none", h("p", { class: "gone" }, who.gone ? `${who.name} left and took their words along.` : "The host removed this message."));
    const moved = view.entries.filter((m) => m.about === e.id).reduce((sum, m) => sum + m.steps, 0);
    const mine = view.me && e.person === view.me.id, live = view.state === "open";
    const place = who.asker ? "none asker" : e.side;
    return seam(needle, needle, "say " + place, h("article", { class: "card" + (e.struck ? " struck" : ""), id: "e" + e.id },
      h("p", { class: "who" }, h("b", {}, who.name), tags(who), mine ? h("span", { class: "tag" }, "you") : null,
        answer(e.side) ? h("span", { class: "for" }, "for “" + answer(e.side) + "”") : null),
      h("p", { class: "text" }, e.text),
      e.struck ? h("p", { class: "small" }, `${asker().name} found this untrue. It earns nothing.`)
        : moved ? h("p", { class: "earned" }, `moved ${asker().name} ${steps(moved)}`) : null,
      mine || who.asker ? null : h("div", { class: "buttons" },
        live && view.me?.asker && !e.struck ? h("button", { class: "main", onclick: () => mover(e) }, "This moved me") : null,
        live && view.me?.asker && !e.struck ? h("button", { onclick: () => untrue(e) }, "Not true") : null,
        h("button", { class: "quiet", onclick: () => more(e, who), "aria-label": "More about " + who.name }, "More"))));
  }

  function moved(e) {
    const cause = e.about && view.entries.find((x) => x.id === e.about), by = cause && person(cause.person);
    const toward = e.after > e.before ? view.a : view.b;
    return seam(e.before, e.after, "move", h("p", { class: "chip" },
      h("b", {}, `${steps(Math.abs(e.after - e.before))} toward “${toward}”`), " ",
      cause ? h("a", { href: "#e" + cause.id }, "because of " + by.name) : asker().name + " thought it over",
      cause && cause.struck ? h("span", {}, "taken back") : e.steps ? h("span", { class: "coin" }, money((view.purse / 100) * e.steps)) : null));
  }

  // --- what people do in dialogs

  function mover(e) {
    const from = view.needle;
    const say = h("p", { class: "small", "aria-live": "polite" });
    const button = h("button", { class: "main" }, "Move");
    const bar = split(view.a, view.b, from, (to) => {
      const n = Math.abs(to - from), paid = e ? Math.min(n, 100 - view.steps_paid) : 0;
      button.disabled = !n;
      say.textContent = !n ? "Drag the border to where you stand now." : `${steps(n)} toward “${to > from ? view.a : view.b}”. ` +
        (e ? paid ? `${person(e.person).name} earns ${money((view.purse / 100) * paid)}.` : "All 100 steps are given away, so this one is not paid." : "Nobody earns from this.");
    });
    const box = dialog(e ? "How far did it move you?" : "Where do you stand now?",
      e ? h("blockquote", {}, e.text) : h("p", {}, "For when you slept on it, or something outside this room moved you."),
      h("form", { onsubmit: act(async () => { await send("move", { to: bar.value, about: e ? e.id : null }); box.close(); }) }, bar, say, button));
  }

  function untrue(e) {
    const box = dialog("Is this untrue?", h("blockquote", {}, e.text),
      h("p", {}, "It will be crossed out and earn nothing. Its steps go back into the purse for the others. You get nothing back, and this cannot be undone."),
      h("div", { class: "buttons" }, h("button", { class: "main", onclick: act(async () => { await send("strike", { entry: e.id }); box.close(); }) }, "Cross it out"),
        h("button", { onclick: () => box.close() }, "Leave it")));
  }

  function more(e, who) {
    const why = h("input", { maxlength: 300, required: true, id: "why" });
    const box = dialog(who.name,
      view.me?.asker && view.state === "open" && !who.put_out ? h("button", { onclick: act(async () => { await send("put-out", { person: who.id }); box.close(); }) }, "Put this person out of the room") : null,
      h("button", { onclick: () => { hidden.add(who.id); keep.set("hidden/" + id, JSON.stringify([...hidden])); paint(); box.close(); } }, "Hide this person from me"),
      h("form", { onsubmit: act(async () => { await call(`/rooms/${id}/report`, { entry: e.id, reason: why.value }, key); box.close(); toast("The host has it. Thank you."); }) },
        h("label", { for: "why" }, "Report this message. What is wrong with it?"), why, h("button", {}, "Send to the host")));
  }

  function decide() {
    const pick = (name, options) => h("div", { class: "options" }, options.map(([value, text]) => h("label", {}, h("input", { type: "radio", name, value, required: true }), h("span", {}, text))));
    const nobody = !view.steps_paid && view.writers.length;
    const form = h("form", { onsubmit: act(async () => {
      const f = new FormData(form);
      await send("close", { decision: f.get("decision"), reason: f.get("reason"), to: nobody ? +f.get("to") : null });
      box.close();
      window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
    }) },
      pick("decision", [["a", view.a], ["b", view.b], ["neither", "Neither"]]),
      h("label", { for: "fr" }, "In one sentence, for yourself in a year: why?"),
      h("textarea", { id: "fr", name: "reason", maxlength: 500, rows: 3 }),
      nobody ? [h("p", {}, "Nobody has moved you, but the purse is still given away. Who gets it?"), pick("to", view.writers.map((w) => [w, person(w).name]))] : null,
      h("p", { class: "small" }, view.writers.length ? "The purse is shared out now and the conversation ends." : "Nobody wrote, so the purse comes back to you."),
      h("button", { class: "main" }, "Decide and close"));
    const box = dialog("What is it going to be?", form);
  }

  async function real() {
    const p = await call(`/rooms/${id}/proof`, null, key);
    dialog("Is the money real?",
      h("p", {}, p.good && p.spent === 0 ? `Yes. Checked just now against the chain: ${money(p.total)} are there for this room, and unspent.`
        : view.state === "closed" ? "This purse has been paid out. The proof below was good while the room was open." : "The proof does not hold. Do not write here, and tell the host."),
      h("p", {}, `The purse belongs to the host until the end. Any Monero wallet can check this without trusting this page: open the command line wallet, type check_reserve_proof, and give it these three.`),
      h("dl", {}, h("dt", {}, "Address"), h("dd", {}, p.address), h("dt", {}, "Message"), h("dd", {}, p.message), h("dt", {}, "Signature"), h("dd", {}, h("textarea", { readonly: true, rows: 4, value: p.signature, "aria-label": "Signature" }))));
  }

  function payTo() {
    const field = h("input", { id: "addr", required: true, autocomplete: "off", spellcheck: "false", value: view.me.address || "" });
    const form = h("form", { onsubmit: act(async () => { await send("address", { address: field.value }); box.close(); toast("Noted. Your share goes there."); }) },
      h("label", { for: "addr" }, "Your Monero address"), field, h("button", { class: "main" }, "Send it there"));
    const box = dialog("Where should your share go?",
      h("p", {}, "Nobody in the room sees this address. The person who asked learns only that you were paid."), form,
      h("p", { class: "small" }, "No wallet? In the practice town you can have one at once."),
      h("button", { onclick: act(async () => { field.value = await practiceAddress(); form.requestSubmit(); showPractice(); }) }, "Use a practice wallet"));
  }

  function myKey() {
    const text = link + "#key=" + key;
    dialog("Your key to this seat", h("p", {}, "Open this link on another device to sit in the same place. Whoever has it can speak and be paid as you."),
      h("p", { class: "mono" }, text), h("button", { class: "main", onclick: act(() => copy(text)) }, "Copy"));
  }

  function leave() {
    const box = dialog("Leave this room?", h("p", {}, "Your messages are erased here for everybody. What you have earned stays yours: this browser can still collect it."),
      h("button", { class: "main", onclick: act(async () => { await send("leave"); box.close(); }) }, "Leave and take my words along"));
  }

  // --- the page

  const head = h("div"), stream = h("div", { class: "stream" }), foot = h("div");
  const text = h("textarea", { rows: 2, maxlength: 1500, required: true, "aria-label": "Your message" });
  const name = h("input", { maxlength: 24, "aria-label": "Your name here", placeholder: "Name, or leave empty" });
  const sides = h("div", { class: "options sides" });
  const form = h("form", { class: "composer", onsubmit: act(async () => {
    if (!view.me) {
      key = (await call(`/rooms/${id}/join`, { name: name.value })).key;
      keep.set("room/" + id, key);
    }
    const side = form.querySelector("[name=side]:checked");
    await send("say", { text: text.value, side: side ? side.value : "none" });
    text.value = "";
    window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
  }) }, h("div", { class: "in" }, sides, name, text, h("button", { class: "main" }, "Send")));
  text.addEventListener("keydown", (event) => { if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) form.requestSubmit(); });

  function paint() {
    document.title = view.question + " · twominds";
    if (view.state === "waiting") return paintWaiting();
    const open = view.state === "open", me = view.me;
    head.replaceChildren(
      seam(view.start, view.start, "opening", h("div", { class: "card wide" },
        h("p", { class: "small" }, asker().name, " asks", asker().scripted ? [" ", h("span", { class: "tag" }, "scripted")] : null), h("h1", {}, view.question),
        view.story ? h("p", { class: "text" }, view.story) : null,
        h("p", { class: "facts" }, h("span", {}, "Purse: ", h("b", {}, money(view.purse))), h("span", {}, "One step: ", h("b", {}, money(view.purse / 100))),
          h("span", {}, "Given away: ", h("b", {}, view.steps_paid + " of 100 steps")),
          open ? h("span", {}, "Time left: ", h("b", {}, timeLeft(view.closes_at - view.now))) : h("span", {}, h("b", {}, "Closed")),
          h("button", { class: "plainlink", onclick: act(real) }, "Is the money real?")))),
      h("div", { class: "now", style: { "--p": view.needle + "%" } },
        h("span", { class: "a" }, view.a, " ", h("b", {}, view.needle + "%")), h("span", { class: "b" }, h("b", {}, 100 - view.needle + "%"), " ", view.b),
        h("div", { class: "ticks", style: { "--n": view.steps_paid }, role: "img", "aria-label": view.steps_paid + " of 100 steps given away" })));

    let needle = view.start;
    const rows = view.entries.map((e) => { if (e.kind === "say") return said(e, needle); needle = e.after; return moved(e); });
    if (!rows.length) rows.push(seam(needle, needle, "say none", h("p", { class: "gone" }, me?.asker ? "Nobody is here yet. Send people the link." : "Nobody has spoken yet. The whole purse is still there.")));
    stream.replaceChildren(...rows);
    foot.replaceChildren(open ? tools(needle) : ending(needle));

    form.hidden = !open || Boolean(me && (me.put_out || me.gone));
    name.hidden = Boolean(me);
    sides.hidden = Boolean(me?.asker);
    text.placeholder = me?.asker ? "Answer, or ask back" : `What is ${asker().name} not seeing?`;
    if (!sides.childNodes.length) sides.append(...[["a", "for " + view.a], ["none", "neither"], ["b", "for " + view.b]].map(([value, label]) =>
      h("label", { class: value }, h("input", { type: "radio", name: "side", value, checked: value === "none" }), h("span", {}, label))));
  }

  function tools(needle) {
    const me = view.me, mine = me && person(me.id);
    const practice = h("div", { class: "practice" }, h("b", {}, "Practice town"),
      h("button", { onclick: () => window.open(`/r/${id}?seat=${Math.random().toString(36).slice(2, 7)}`, "_blank") }, "Come in again as a stranger"),
      h("button", { onclick: act(() => send("practice-voices")) }, "Let three scripted guests speak"));
    return seam(needle, needle, "tools", h("div", { class: "card wide" },
      me?.asker ? [
        h("div", { class: "buttons" }, h("button", { class: "main", onclick: decide }, "I have decided"), h("button", { onclick: () => mover(null) }, "Something else moved me"),
          h("button", { onclick: act(() => copy(link)) }, "Copy the link for others"), h("button", { class: "quiet", onclick: myKey }, "My key")),
        view.steps_paid >= 100 ? h("p", {}, "All 100 steps are given away. A good moment to decide.") : null]
      : me ? [
        h("p", {}, me.put_out ? `${asker().name} has put you out of this room. ` : me.gone ? "You have left this room. " : "",
          mine.steps ? `You have moved ${asker().name} ${steps(mine.steps)}: at least ${money((view.purse / 100) * mine.steps)} for you when the room closes.` : `You are ${me.name}. You have not moved ${asker().name} yet.`),
        h("div", { class: "buttons" }, h("button", { class: mine.steps && !me.address ? "main" : "", onclick: payTo }, me.address ? "Change where my share goes" : "Where should my share go?"),
          h("button", { class: "quiet", onclick: myKey }, "My key"), me.gone ? null : h("button", { class: "quiet", onclick: leave }, "Leave"))]
      : h("p", {}, `You can write at once, without an account. If your words move ${asker().name}, you are paid for every step.`),
      practice));
  }

  function ending(needle) {
    const me = view.me, decided = answer(view.decision);
    const paid = view.people.filter((p) => p.share);
    const note = h("textarea", { rows: 3, maxlength: 1000, required: true, id: "later" });
    return seam(needle, needle, "ending " + (view.decision || "none"), h("div", { class: "card wide" },
      h("p", { class: "small" }, asker().name + (view.decision ? " decided" : " did not decide in time")),
      h("h2", { class: "verdict" }, decided || (view.decision ? "Neither of the two" : "Time ran out")),
      view.reason ? h("blockquote", {}, view.reason) : null,
      h("ul", { class: "shares" }, paid.map((p) => h("li", {}, h("span", {}, p.name, " ", tags(p)), h("span", {}, p.steps ? steps(p.steps) : p.asker ? "nobody wrote" : ""), h("b", {}, money(p.share)), h("span", { class: "small" }, p.sent ? "paid" : "not collected yet")))),
      me && me.share ? h("div", { class: "mine" },
        me.pay === "sent" ? [h("p", {}, h("b", {}, `${money(me.share)} are on their way to you.`)),
          h("details", {}, h("summary", {}, "Proof of payment"), h("dl", {}, h("dt", {}, "Transaction"), h("dd", {}, me.tx), h("dt", {}, "Key"), h("dd", {}, me.tx_key), h("dt", {}, "Your address"), h("dd", {}, me.address)))]
        : [h("p", {}, h("b", {}, `${money(me.share)} are yours.`), me.address ? me.trouble ? " Sending did not work yet: " + me.trouble : " Sending them now." : " Say where they should go."),
          h("button", { class: "main", onclick: payTo }, me.address ? "Change the address" : "Collect")]) : null,
      view.later ? h("div", { class: "later" }, h("p", { class: "small" }, "How it turned out, written " + new Date(view.later_at * 1000).toLocaleDateString()), h("p", { class: "text" }, view.later)) : null,
      me?.asker ? h("form", { onsubmit: act(async () => { await send("later", { text: note.value }); toast("Written down for you and for those who helped."); }) },
        h("label", { for: "later" }, view.later ? "Write it anew" : "Come back one day: how did it turn out?"), note, h("button", {}, "Write it down")) : null));
  }

  function paintWaiting() {
    form.hidden = true;
    const due = view.purse + view.postage, seen = view.received;
    head.replaceChildren(seam(view.start, view.start, "opening", h("div", { class: "card wide" },
      h("p", { class: "small" }, "Almost open"), h("h1", {}, view.question),
      h("p", {}, "Pay the purse in, and the room opens by itself. Until then nobody else can see it."),
      h("div", { class: "pay" }, h("img", { src: "/api/qr.svg?text=" + encodeURIComponent(`monero:${view.address}?tx_amount=${due / 1e12}`), alt: "Payment code for a Monero wallet", width: 220, height: 220 }),
        h("div", {}, h("p", { class: "sum" }, money(due)), h("p", { class: "small" }, `${money(view.purse)} purse and ${money(view.postage)} for network fees, so that everyone gets their share whole.`),
          h("p", { class: "mono" }, view.address), h("button", { onclick: act(() => copy(view.address)) }, "Copy the address"))),
      seen ? h("p", {}, seen >= due ? "Your payment has arrived. The chain is confirming it." : `${money(seen)} have arrived. ${money(due - seen)} are missing.`) : null,
      h("div", { class: "practice" }, h("b", {}, "Practice town"), h("button", { class: "main", onclick: act(async () => { toast("Paying and waiting for ten blocks. A few seconds."); await send("practice-pay"); }) }, "Pay with practice coins")),
      h("p", { class: "small" }, "Once paid, the purse belongs to those who write to you. It comes back only if nobody writes at all."))));
  }

  app.replaceChildren(top(), h("main", { class: "room" }, head, stream, foot, form));
  paint();
  addEventListener("pagehide", () => news?.abort());
  for (;;) {
    news = new AbortController();
    try {
      const next = await call(`/rooms/${id}?since=${view.version}`, null, key, news.signal);
      const paid = next.me?.pay === "sent" && view.me?.pay !== "sent";
      const changed = next.version !== view.version;
      view = next;
      if (changed) paint();
      if (paid) showPractice();
    } catch (error) {
      if (error.name === "AbortError") return;
      await new Promise((resolve) => setTimeout(resolve, 3000));
    }
  }
}
