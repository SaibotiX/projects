"use strict";
// The same questions put to two public ledgers. The Bitcoin column is the real payment of 22 May 2010.
const PIZZA = "a1075db55d416d3ca199f55b6084e2115b9345e16c5cf302fc80e9d5fbf5d48d";
const short = (text) => `${text.slice(0, 10)}…${text.slice(-6)}`;
let mine = null;

function rows(m) {
  const veil = (what) => el("span", {}, el("span", {class: "hidden", role: "img", "aria-label": "sealed"}), el("span", {class: "quiet", style: "display:block"}, what));
  $("monero-head").textContent = mine === null ? "A payment with Monero, made on a practice network" : `Your payment of ${mine} practice coins`;
  const table = [
    ["Who paid?", el("code", {}, "1XPTgDRhN8RFnzniWCddobD9iKZatrvH4"), veil(`${m.ring.length === 1 ? "one" : `${m.ring.length} times one`} of ${m.ring[0]} coins, and nobody can say which`)],
    ["To whom?", el("code", {}, "17SkEw2md5avVNyYgj6RiXuQKNwkXaxFyQ"), veil(`${m.to.map(short).join(" and ")}: made for this payment only. One of them is change for the payer, and nothing shows which`)],
    ["How much?", el("strong", {}, "10,000 bitcoins"), veil("sealed, with a proof that the sum is right")],
    ["When?", "22 May 2010, in block 57,043", m.waiting ? "just now, waiting for a block" : "in the block that took it in"],
    ["How many coins went in?", "131, all from the same address", `${m.ring.length}`],
    ["What fee was given?", "0.99 bitcoins", `${(m.fee / 1e12).toFixed(8)} coins`],
    ["What else can be found out?", "All that both addresses ever received and paid, before and after", "Nothing by the address, because no address stands there"],
  ];
  $("rows").replaceChildren(...table.map((cells) => el("tr", {}, ...cells.map((cell, n) => el(n ? "td" : "th", n ? {"data-of": n === 1 ? "Bitcoin, 2010" : "Monero"} : {scope: "row"}, cell)))));
}

async function look() {
  try {
    const {money} = await ask("/api/ledger");
    $("state").textContent = {closed: "The practice money was not started this time (--no-money), so the payment above is one made earlier.",
      opening: "The practice network is starting, half a minute more.", stuck: "The practice network did not start. The terminal says why."}[money] ?? "";
    if (money === "opening") setTimeout(look, 3000);
  } catch (error) { $("trouble").textContent = error.message; }
}
$("pay").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("pay").querySelector("button");
  button.disabled = true;
  $("trouble").textContent = "";
  try {
    const amount = Number($("amount").value), {paid} = await ask("/api/ledger/pay", {amount});
    mine = amount;
    rows(paid);
    $("state").textContent = "Paid. The right column above is now your payment. You know the amount. The book does not.";
    $("rows").scrollIntoView({block: "center"});
  } catch (error) { $("trouble").textContent = error.message; }
  button.disabled = false;
});
(async () => { rows(await (await fetch("/web/sample.json")).json()); look(); })();
