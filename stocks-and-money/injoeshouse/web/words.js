// Everything the hundred say. `c` is the context: {eu, coin, bank, count, amount(cat), spanHouse, spanBonds, state, trade, year}.
import { CATS } from "./model.js";

// name under the building, and how it is said inside a sentence
const US = {
  cash: ["till and central bank", "in the till, at the central bank or at other banks"],
  overnight: ["lent for a night", "lent to other banks and dealers for a night or a few"],
  treasury: ["the government", "lent to the government of the United States"],
  bundles: ["bundled mortgages", "in bundles of other people's mortgages"],
  towns: ["towns and schools", "lent to towns, schools and states"],
  bonds: ["other bonds", "in other bonds"],
  trading: ["the trading floor", "on the trading floor"],
  house: ["Joe's house", "in people's houses"],
  flats: ["blocks of flats", "in blocks of flats"],
  shops: ["shops and offices", "in shops, offices and hotels"],
  sites: ["building sites", "in building sites"],
  farm: ["farms", "on farms"],
  business: ["businesses", "in businesses"],
  cards: ["credit cards", "on credit cards"],
  cars: ["cars", "in cars"],
  people: ["other loans to people", "in other loans to people"],
  otherloans: ["other lenders", "with other lenders and in leases"],
  repossessed: ["taken-back houses", "in property the bank had to take over"],
  own: ["the bank's buildings", "in the bank's own buildings"],
  rest: ["everything else", "in everything else"],
};
const EU = { ...US,
  overnight: ["other banks", "lent to other banks"],
  treasury: ["bonds of states", "in bonds of states and regions"],
  towns: ["loans to states and towns", "lent directly to states, regions and towns"],
  shops: ["firms, on their premises", "in firms that pledged their premises"],
  people: ["other loans to people", "in other loans to people: cars, kitchens, cards, overdrafts"],
  otherloans: ["funds and insurers", "with funds, insurers and other finance firms"],
};
export const names = eu => eu ? EU : US;

const SPAN = ["less than three months", "three to twelve months", "one to three years", "three to five years", "five to fifteen years", "more than fifteen years"];

const US_SAY = {
  cash: () => "I am one of the few that stayed. I lie in the till, at the central bank or in an account at another bank. If you want me, you can have me now.",
  overnight: () => "I sleep somewhere else tonight. Another bank or a dealer has borrowed me for a night or a few, and gave good bonds or a good name for it. I am usually back quickly.",
  treasury: c => "I am with the government of the United States. It borrowed me and spent me long ago, on roads, pensions or soldiers. What the bank has is its promise." + bondSpan(c),
  bundles: c => "I am in thousands of houses at once, a few cents in each. Somebody tied mortgages from all over the country into a bundle, and your bank bought a slice." + bondSpan(c),
  towns: () => "A town, a school district or a state has me. Perhaps I am a water pipe now, or a gym.",
  bonds: () => "I am in a bond of some company, public agency or foreign borrower. The report puts us all in one drawer and does not say more.",
  trading: () => "I am on the trading floor. The bank buys and sells with me, for customers and for itself. Tomorrow I may be something else.",
  house: c => "I am in Joe's house. Somebody bought or rebuilt a home for one to four families, and the house stands as the pledge." + houseSpan(c),
  flats: () => "I am in a block with five flats or more. The rents pay me back.",
  shops: () => "I am in a shop, an office, a hotel or a warehouse. Whoever owns it pays me back out of the business or the rent.",
  sites: () => "I am in a building that does not stand yet, or in a field that is to become one. I come back when it is finished and sold.",
  farm: () => "I am on a farm: in the land, in the seed, in a tractor. Harvests pay me back.",
  business: () => "A business has me. I am in its stock, its machines or its wages. The report does not say what it makes.",
  cards: () => "Somebody swiped me. I was a pair of shoes or a week of groceries, and until they pay the card I cost them more than anybody else in this street.",
  cars: () => "I am parked outside. Somebody drives me to work and pays for me every month.",
  people: c => (c.year < 2011 ? "I am in a car, a student loan or another loan to a person. Before 2011 the reports did not count cars apart." : "I am a student loan, a personal loan or an overdraft. A person has me, not a firm."),
  otherloans: () => "I have been passed on. A fund, a finance company or somebody else who lends or invests has me, or I am a leased machine. Where I went from there, this report does not know.",
  repossessed: () => "I was a loan once. The borrower could not pay, and now the bank owns a building it never wanted and looks for a buyer.",
  own: () => "I am the counter you stand at, the roof above it and the computer behind it.",
  rest: () => "I am in the drawer for everything else: interest not yet paid, taxes to come back, contracts, and the price the bank once paid for other banks beyond what they had in the till.",
};
const EU_SAY = { ...US_SAY,
  overnight: () => "Another bank or a central bank has me, as a loan. Banks lend to each other all day; most of us come home soon.",
  treasury: c => "I am in a bond of a state or a region." + stateLine(c),
  towns: c => "I was lent directly to a state, a region or a town." + stateLine(c),
  bonds: () => "I am in a bond of a bank, a company or a fund. The report does not say of which.",
  house: () => "I am in Joe's house. Somebody bought or built a home, and the house or flat stands as the pledge.",
  shops: () => "A firm has me and has pledged an office, a shop, a hotel or a warehouse for me.",
  business: c => "A business has me." + tradeLine(c),
  people: () => "A person has me, not a firm: I am a car, a kitchen, a card not yet paid or an overdraft.",
  otherloans: () => "An insurer, a fund or another finance firm that is not a bank has borrowed me.",
  rest: () => "I am in the drawer for everything else: buildings, computers, shares in other firms, contracts, taxes to come back.",
};
function houseSpan(c) { return c.spanHouse < 0 ? "" : " Until my interest can change or my last instalment comes, it takes " + SPAN[c.spanHouse] + "."; }
function bondSpan(c) { return c.spanBonds < 0 ? "" : " That is settled for " + SPAN[c.spanBonds] + "."; }
function stateLine(c) { return c.state ? " If all of us who are with governments stood in a row as the bank's list has it, I would stand at " + c.state + "." : ""; }
function tradeLine(c) { return c.trade ? " If all the firms stood in a row as the bank's list has it, I would stand at: " + c.trade + "." : ""; }

export function say(cat, dark, c) {
  const base = (c.eu ? EU_SAY : US_SAY)[cat](c);
  if (!dark) return base;
  return base.split(/(?<=[.]) /)[0] + (c.eu ? " Only, nobody pays for me properly any more: the borrower is more than 90 days late, or the bank does not expect all of me back."
    : " Only, nobody pays for me properly any more: the borrower is 90 days late or more, or the bank has stopped counting on the interest.");
}

export function list(parts) { return parts.length < 2 ? parts.join("") : parts.slice(0, -1).join(", ") + " and " + parts[parts.length - 1]; }

// "31 are in people's houses, 12 ..." the three largest
export function summary(n, eu) {
  const top = CATS.filter(c => c !== "rest").sort((a, b) => n[b] - n[a]).filter(c => n[c] > 0).slice(0, 3);
  return list(top.map(c => n[c] + " " + (n[c] === 1 ? "is " : "are ") + names(eu)[c][1]));
}
