"use strict";
// The check of one website: showing that it is yours, a ticket for more than ten pages, waiting, and the report.
const id = location.pathname.split("/")[2];
let till = {}, code = sessionStorage.getItem("ticket") || "", check = null, shown = "";
const fail = (error) => { const place = $("said") || $("trouble"); place.textContent = error.message; };

$("form").addEventListener("submit", (event) => { event.preventDefault(); begin($("address").value); });
$("practice").addEventListener("click", async () => { try { till = await ask("/api/till"); begin(till.practice); } catch (error) { fail(error); } });
async function begin(address) {
  try { location.href = `/yours/${(await ask("/api/check", {address})).id}`; } catch (error) { fail(error); }
}

function prove() {
  $("title").textContent = "Show that it is yours";
  $("check").replaceChildren(el("div", {class: "paper"},
    el("p", {}, "Only the person who runs a site gets it weighed, because a list of all weights is just what a listener would like to have."),
    check.practice ? el("p", {}, `The made-up advice centre at ${check.root} has already put the file in place.`)
      : [el("p", {}, "Put a file with this name into the main folder of ", el("strong", {}, check.root), ":"), el("pre", {}, `weigh-${check.proof}.txt`),
        el("p", {}, "and with nothing in it but this:"), el("pre", {}, check.proof)],
    el("p", {}, "Then every page is fetched twice, one request a second. The file robots.txt is obeyed, and you may delete the proof afterwards."),
    el("div", {class: "row"}, el("button", {onclick: () => weigh("")}, "Weigh ten pages for free"),
      el("button", {class: "plain", onclick: () => ticketDesk(true)}, "Weigh all pages with a ticket")),
    el("p", {class: "trouble", id: "said", role: "alert"}, check.trouble)));
}
async function weigh(ticket) {
  try {
    await ask(`/api/check/${id}/weigh`, {ticket});
    $("ticket").hidden = true;
    look();
  } catch (error) { fail(error); $("said")?.scrollIntoView({block: "center"}); }
}

function waiting() {
  $("title").textContent = "On the scales";
  $("check").replaceChildren(el("div", {class: "paper", "aria-live": "polite"}, el("p", {class: "says", style: "font-size:2rem;margin:0"}, `${check.pages.length} pages`),
    el("p", {style: "margin:6px 0 0"}, check.practice ? "" : "Two seconds a page. You may close this window and come back to its address later.")));
}

/** For each page, how many pages of the site weigh the same, as far as somebody outside can tell. */
function groups(weights, sway) {
  const sorted = [...weights].sort((a, b) => a - b);
  const below = (limit) => { let low = 0, high = sorted.length; while (low < high) { const mid = (low + high) >> 1; if (sorted[mid] < limit) low = mid + 1; else high = mid; } return low; };
  return weights.map((w) => below(w + sway + 1) - below(w - sway));
}
const STEPS = [0, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768];
function filled(step) {
  const plain = check.pages.map((p) => p.weight), weights = step ? plain.map((w) => Math.ceil(w / step) * step) : plain;
  const same = groups(weights, step ? 0 : check.sway), sum = (list) => list.reduce((a, b) => a + b, 0);
  return {weights, same, alone: same.filter((n) => n === 1).length, least: Math.min(...same), more: sum(weights) / sum(plain) - 1};
}

function report() {
  const pages = check.pages, now = filled(0), several = pages.length > 1;
  $("title").textContent = now.alone ? `${now.alone} of ${pages.length} pages can be recognised` : several ? "No page stands alone" : "One page only";
  const best = Math.max(1, STEPS.findIndex((step) => step && filled(step).alone === 0));
  const scale = el("div", {class: "scale", role: "img", "aria-label": "All pages by weight; red ones stand alone"}), words = el("p", {"aria-live": "polite"});
  const slide = el("input", {type: "range", min: 0, max: STEPS.length - 1, step: 1, value: 0, id: "step", style: "width:100%;padding:0;accent-color:var(--red)"});
  const body = el("tbody");
  const draw = () => {
    const step = STEPS[slide.value], view = filled(step), least = Math.min(...view.weights), most = Math.max(...view.weights), room = Math.max(1, most - least);
    scale.replaceChildren(...view.weights.map((w, n) => el("i", {class: view.same[n] > 1 ? "safe" : null, title: `${pages[n].title}: ${thousands(w)} bytes`,
      style: `left:${1 + (w - least) / room * 98}%;height:${22 + Math.min(1, view.same[n] / 12) * 90}px`})));
    words.replaceChildren(el("strong", {}, step ? `Filled up to steps of ${thousands(step)} bytes: ` : "As the pages are today: "),
      view.alone ? `${view.alone} ${view.alone === 1 ? "page stands" : "pages stand"} alone. ` : `every page weighs the same as at least ${view.least - 1} other${view.least === 2 ? "" : "s"}. `,
      step ? `The pages grow by ${(view.more * 100).toFixed(view.more < 0.1 ? 1 : 0)} percent.` : "");
    slide.setAttribute("aria-valuetext", step ? `${step} bytes` : "not filled");
    body.replaceChildren(...pages.map((page, n) => ({...page, weight: view.weights[n], same: view.same[n]})).sort((a, b) => a.same - b.same || a.weight - b.weight)
      .map((page) => el("tr", {}, el("td", {}, page.title, el("span", {class: "quiet", style: "display:block"}, page.url.slice(check.root.length))),
        el("td", {class: "num"}, thousands(page.weight)), el("td", {class: page.same === 1 ? "says" : null}, page.same === 1 ? "yes" : `one of ${page.same}`))));
  };
  slide.addEventListener("input", draw);
  $("check").replaceChildren(...[
    el("p", {class: "lead"}, now.alone ? "Somebody on the line who has walked through your site once can tell from the weight alone that a visitor opened one of these pages, although the padlock is closed."
      : several ? "Seen from outside, each of your pages could be another one too." : "Only one page was found, so there is nothing to tell apart."),
    check.more ? el("p", {class: "trouble"}, `There are more pages than the ${pages.length} weighed here. With all of them, a page may find company, and more pages may stand alone.`) : null,
    el("div", {class: "paper"}, scale, el("div", {class: "row", style: "justify-content:space-between"}, el("span", {class: "quiet"}, "light"), el("span", {class: "quiet"}, "heavy")),
      el("p", {class: "quiet"}, "Every stroke is a page. Red ones stand alone, tall ones have company."),
      el("label", {for: "step", style: "font-weight:650;display:block;margin-top:18px"}, "Fill the pages up"), slide, words,
      el("button", {class: "plain", onclick: () => { slide.value = best; draw(); }}, "Show the smallest step that hides every page")),
    el("section", {class: "two"},
      el("div", {}, el("h2", {}, "How to fill them up"),
        el("p", {}, "A small program goes between your site and the visitor, packs each page and fills the parcel with zeros up to the step you chose. Browsers skip the filling, readers notice nothing."),
        el("p", {}, el("a", {href: "/web/fill_pages.py", download: ""}, "For Python sites (WSGI)"), el("br"), el("a", {href: "/web/fill-pages.mjs", download: ""}, "For Node sites")),
        el("p", {class: "quiet"}, "Let nothing behind it pack the pages a second time.")),
      el("div", {}, el("h2", {}, "What this does not see"),
        el("p", {}, `Only the page itself was weighed. Pictures and scripts that belong to one page alone make it easier to recognise, never harder, so give every page the same ones. The length of the address travels too. ${check.sway ? `Your pages sway by up to ${check.sway} bytes from one visit to the next, and this was allowed for.` : "Your pages weighed the same on both visits."}`),
        el("p", {}, "That somebody visited your site at all is visible in any case. Only something like Tor hides that."))),
    el("section", {}, el("h2", {}, "All pages"), el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Page"), el("th", {class: "num"}, "Bytes"), el("th", {}, "Recognised?"))), body)),
    el("div", {class: "row", style: "margin-top:22px"}, el("button", {onclick: () => { $("ticket").hidden = true; prove(); window.scrollTo(0, 0); }}, "Weigh again"),
      el("button", {class: "plain", onclick: async () => { try { await ask(`/api/check/${id}/forget`, {}); location.href = "/yours"; } catch (error) { fail(error); } }}, "Delete this report")),
    el("p", {class: "quiet", style: "margin-top:12px"}, `Keep the address of this page to come back. It is forgotten after ${check.ticket ? "ninety days" : "a day"}.`)].filter(Boolean));
  draw();
}

async function look() {
  try {
    check = await ask(`/api/check/${id}`);
    if (check.state === "weighing") { waiting(); setTimeout(look, 1000); }
    else if (check.state === "done") report();
    else prove();
  } catch (error) { $("start").hidden = false; $("check").hidden = true; fail(error); }
}

// The ticket
const box = $("ticket");
async function ticketDesk(scroll) {
  box.hidden = false;
  if (till.money !== "open") till = await ask("/api/till").catch(() => till);
  if (till.money === "closed") return box.replaceChildren(el("h2", {}, "Ticket"), el("p", {}, "The till was not started this time (--no-money). Ten pages can still be weighed for free."));
  const note = el("p", {class: "trouble", id: "note", role: "alert"});
  const act = (work) => async () => { try { note.textContent = ""; await work(); } catch (error) { note.textContent = error.message; } };
  const typed = el("input", {type: "text", "aria-label": "Ticket code", placeholder: "XXXX-XXXX-XXXX-XXXX-XXXX", style: "flex:1 1 280px", autocomplete: "off", spellcheck: "false"});
  box.replaceChildren(el("h2", {}, "A ticket for the whole site"),
    el("p", {}, `${till.price} XMR buys ${till.pages} pages. A ticket is a code, and whoever knows the code can use it. Any amount counts, whenever it arrives.`),
    el("div", {class: "row"}, el("button", {onclick: act(async () => { ({code} = await ask("/api/ticket", {})); sessionStorage.setItem("ticket", code); shown = ""; await account(); })}, "Get a new ticket"), el("span", {}, "or"), typed,
      el("button", {class: "plain", onclick: act(async () => { await ask("/api/ticket/look", {code: typed.value}); code = typed.value; sessionStorage.setItem("ticket", code); shown = ""; await account(); })}, "Use this ticket")),
    note, el("div", {id: "account"}));
  if (code) await account().catch(() => { code = ""; sessionStorage.removeItem("ticket"); });
  if (scroll) box.scrollIntoView({block: "start"});
}
async function account() {
  if (!$("account") || !code || box.hidden) return;
  const now = await ask("/api/ticket/look", {code}), print = JSON.stringify(now);
  clearTimeout(account.timer);
  account.timer = setTimeout(() => account().catch(fail), 2500);
  if (print === shown) return;
  shown = print;
  const note = $("note"), act = (work) => async () => { try { note.textContent = ""; await work(); shown = ""; await account(); } catch (error) { note.textContent = error.message; } };
  const back = el("input", {type: "text", "aria-label": "Your Monero address", placeholder: "Your Monero address", style: "flex:1 1 280px", autocomplete: "off", spellcheck: "false"});
  $("account").replaceChildren(el("div", {class: "two", style: "margin-top:18px"},
    el("div", {}, el("h3", {}, "Write this code down"), el("pre", {style: "font-size:1.05rem"}, code),
      el("p", {}, "Pay to this address with any Monero wallet:"), el("code", {}, now.address),
      el("p", {style: "margin-top:12px"}, el("button", {onclick: act(() => ask("/api/ticket/practice", {code}))}, `Pay ${till.price} with practice coins`))),
    el("div", {}, el("img", {src: `/api/qr/${now.address}.svg`, alt: "Square code with the address and the price", width: 190, height: 190}),
      el("p", {class: "says", style: "font-size:1.5rem;margin:8px 0 2px", role: "status"}, `${thousands(now.pages)} pages left`),
      now.coming !== "0" ? el("p", {}, `${now.coming} XMR on its way. A moment.`) : null,
      el("p", {class: "quiet"}, `Paid ${now.paid}, used for ${now.used} pages, paid back ${now.returned}.`),
      id && now.pages && check?.state !== "weighing" ? el("button", {onclick: () => weigh(code)}, `Weigh up to ${Math.min(500, now.pages + 10)} pages`) : null)),
    now.pages ? el("details", {style: "margin-top:14px"}, el("summary", {}, `Have the unused ${now.left} XMR paid back`),
      el("div", {class: "row", style: "margin-top:10px"}, back, el("button", {class: "plain", onclick: act(() => ask("/api/ticket/return", {code, address: back.value}))}, "Pay back"),
        el("button", {class: "plain", onclick: act(() => ask("/api/ticket/return", {code, purse: true}))}, "To the practice purse")),
      el("p", {class: "quiet"}, "The fee of the network is taken from it.")) : "");
}

(async () => {
  try {
    till = await ask("/api/till");
    $("price").textContent = `After that, ${till.price} XMR buys ${till.pages} more.`;
  } catch (error) { fail(error); }
  if (id) { $("start").hidden = true; $("check").hidden = false; look(); }
  else if (code && till.money !== "closed") ticketDesk(false);
})();
