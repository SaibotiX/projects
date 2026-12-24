import test from "node:test";
import assert from "node:assert/strict";
import { CATS, LATE, hundred, town, pick, queue, dollar, cover, search, fold, title, heldBonds } from "../web/model.js";

const row = given => ({ ...Object.fromEntries(CATS.map(c => [c, 0])), ...Object.fromEntries(LATE.map(c => ["late_" + c, 0])), ...given });

test("a hundred stays a hundred, whatever the fractions", () => {
  assert.deepEqual(hundred([1, 1, 1]), [34, 33, 33]);
  for (const parts of [[9999, 1], [3333, 3333, 3334], [125, 125, 9750], [1, 2, 3, 4, 5, 6, 7]]) assert.equal(hundred(parts).reduce((a, b) => a + b), 100);
});

test("dark windows stand in the houses whose borrowers do not pay", () => {
  const t = town(row({ house: 6000, flats: 3000, cash: 990, farm: 10, late_house: 420, late_flats: 90 }));
  assert.deepEqual([t.n.house, t.dark.house, t.dark.flats, t.dark.cash], [60, 4, 1, 0]);
  assert.deepEqual(t.small, ["farm"]);
});

test("spans are dealt out in the proportions of the report", () => {
  const got = Array.from({ length: 10 }, (_, k) => pick([50, 0, 30, 20], k, 10));
  assert.deepEqual(got, [0, 0, 0, 0, 0, 2, 2, 2, 3, 3]);
  assert.equal(pick([0, 0], 0, 1), -1);
});

test("the queue is paid from cash, night loans and bonds, and then the door shuts", () => {
  const q = queue({ deposits: 1000, cash: 100, overnight: 50, securities: 300, held: 200, heldPrice: 150, equity: 80 });
  assert.deepEqual(q.ends, [10, 15, 25, 40]);
  assert.deepEqual([1, 10, 11, 15, 16, 25, 26, 40, 41, 100].map(p => q.at(p).stage), [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]);
  assert.equal(q.at(25).loss, 0);
  assert.equal(q.at(40).loss, 50);
  assert.equal(q.at(40).ownersLeft, 30);
  assert.equal(q.broke, null);
});

test("a hidden loss larger than the owners' money breaks the bank inside the queue", () => {
  const q = queue({ deposits: 1000, cash: 0, overnight: 0, securities: 1000, held: 1000, heldPrice: 500, equity: 100 });
  assert.equal(q.broke, 11);
});

test("an unknown price stays unknown", () => {
  const q = queue({ deposits: 1000, cash: 100, overnight: 0, securities: 200, held: 200, heldPrice: null, equity: 80 });
  assert.equal(q.at(20).loss, null);
  assert.deepEqual(q.ends, [10, 10, 10, 30]);
});

test("a price is taken for known only where reports name it", () => {
  const r = date => ({ date, SC: 100, SCHA: 40, SCHF: 30 });
  assert.deepEqual(heldBonds({ ...r(19921231), SCHA: 0, SCHF: 0 }, false), { held: 100, heldPrice: null });
  assert.equal(heldBonds({ ...r(20080630), SCHF: 0 }, false).heldPrice, null);
  assert.equal(heldBonds(r(20081231), false).heldPrice, 30);
  assert.equal(heldBonds(r(20081231), true).heldPrice, null);
  assert.equal(heldBonds(r(20221231), true).heldPrice, 30);
});

test("a bank with more cash than deposits pays everybody", () => {
  assert.equal(queue({ deposits: 10, cash: 500, overnight: 0, securities: 0, equity: 5 }).at(100).stage, 0);
});

test("the cents of a dollar add up, also in a year of loss", () => {
  for (const profit of [20, -70]) {
    const d = dollar({ interest: 90, fees: 10, toDepositors: 30, toLenders: 5, staff: 15, running: 10, badLoans: 12, profit });
    assert.ok(Math.abs(Object.values(d.parts).reduce((a, b) => a + b) - 100) < 1e-9);
  }
});

test("two names of one bank share one limit, and shared accounts count apart where the law says so", () => {
  const mine = [{ bank: "us/1", name: "A", amount: 200000, owners: 1 }, { bank: "us/1", name: "B", amount: 100000, owners: 1 }, { bank: "us/1", name: "A", amount: 400000, owners: 2 }];
  const us = cover(mine, 250000, true);
  assert.deepEqual(us.map(g => [g.names.length, g.mine, g.open]), [[2, 300000, 50000], [1, 200000, 0]]);
  const eu = cover(mine, 100000, false);
  assert.deepEqual(eu.map(g => [g.mine, g.covered, g.open]), [[500000, 100000, 400000]]);
});

test("a bank is found by the name on the card, living ones first", () => {
  const e = (id, status, size, ...keys) => ({ id, status, size, keys: keys.map(fold) });
  const list = [e(1, 1, 900, "Chase Bank of Texas"), e(2, 0, 500, "JPMorgan Chase Bank", "Chase"), e(3, 0, 10, "Crédit & Co")];
  assert.deepEqual(search(list, "chase").map(x => x.id), [2, 1]);
  assert.deepEqual(search(list, "credit and").map(x => x.id), [3]);
  assert.deepEqual(search(list, "c"), []);
});

test("shouted names are written like names", () => {
  assert.equal(title("BANK OF AMERICA, NATIONAL ASSOCIATION"), "Bank of America, National Association");
  assert.equal(title("INDYMAC BANK, F.S.B."), "Indymac Bank, F.S.B.");
  assert.equal(title("State Bank"), "State Bank");
});
