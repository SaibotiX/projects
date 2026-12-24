// The family played by the computer. The front page and the practice house tell the same week.
export const PEOPLE = ["Dad", "Mum", "Nora", "Sam", "Grandpa"]; // in the order of their seats; Sam is the visitor

export const NEWS = {
  party: { name: "Mum's 60th", words: "party, cake, barn, band, surprise", tell: "all", colour: 0, keeper: "Dad", who: ["Nora", "Sam"], also: ["Aunt Bea"] },
  baby: { name: "Nora's baby", words: "baby, pregnant, scan, midwife", tell: "me", colour: 1, keeper: "Nora", who: ["Dad"], also: [] },
  sale: { name: "Selling the house", words: "agent, valuation, buyer", tell: "me", colour: 2, keeper: "Mum", who: ["Dad"], also: [] },
};

// days ago, time, who, about, text
export const WEEK = [
  [6, "18:02", "Mum", null, "Who is in for lunch on Sunday? I'm making the lasagne."],
  [6, "18:05", "Nora", null, "Me. I'll drive, so no wine for me."],
  [6, "18:06", "Nora", "baby", "Dad, that is my excuse for Sunday. Please stop holding the bottle over my glass."],
  [6, "18:09", "Dad", "baby", "Understood. I have told nobody. I did buy a very small hat."],
  [6, "18:20", "Sam", null, "In. Shall I bring anything?"],
  [6, "18:24", "Dad", null, "Only yourself. And the long ladder, please."],
  [6, "18:25", "Dad", "party", "The ladder is for the lights in the barn. If Mum asks, I am cleaning the gutters."],
  [6, "18:31", "Nora", "party", "You have never cleaned a gutter in your life."],
  [5, "19:10", "Mum", null, "Why does your father want to know whether I like trumpets?"],
  [5, "19:12", "Dad", null, "Crossword."],
  [5, "19:13", "Sam", "party", "Dad. Please let Nora and me book the band."],
  [4, "12:30", "Mum", null, "Somebody left the loft open. It is freezing up there."],
  [4, "12:34", "Mum", "sale", "Was that you, measuring the loft? The agent wants the exact floor space."],
  [4, "12:41", "Dad", "sale", "Yes. We tell the children when we know it ourselves, and not before."],
  [4, "12:50", "Dad", null, "That was me. Insulation."],
  [3, "20:15", "Nora", null, "I can't come climbing this month, Sam. My shoulder."],
  [3, "20:16", "Nora", "baby", "There is nothing wrong with my shoulder. I hate lying to Sam. After the scan I'll say it myself."],
  [3, "20:22", "Sam", null, "Again? Fine. I'll go with Leo."],
  [2, "17:40", "Dad", "party", "So far 34 people and one very large cake. Aunt Bea is hiding it in her garage."],
  [2, "17:55", "Sam", "party", "I'll fetch the cake on the day. Nobody else touches it."],
  [1, "21:03", "Mum", null, "My birthday will be quiet this year, yes? Just us and a film."],
  [1, "21:04", "Nora", null, "Just us and a film."],
  [1, "21:04", "Dad", null, "Just us and a film."],
  [1, "21:05", "Nora", "party", "We said that in chorus. She must have noticed."],
  [1, "21:30", "Nora", "baby", "The scan was good. Everything is where it should be. I'm telling Sam tomorrow."],
];
