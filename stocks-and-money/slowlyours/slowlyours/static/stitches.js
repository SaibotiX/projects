"use strict";
// Draws every thing as cross-stitch: one cross is one part of it, in the thread of its owner.

const WIDE = 28, HIGH = 26, INK = "#2b3642";
const LETTERS = {
  S: "01110 10001 10000 01110 00001 10001 01110", L: "10000 10000 10000 10000 10000 10000 11111",
  O: "01110 10001 10001 10001 10001 10001 01110", W: "10001 10001 10001 10101 10101 11011 10001",
  Y: "10001 10001 01010 00100 00100 00100 00100", U: "10001 10001 10001 10001 10001 10001 01110",
  R: "11110 10001 10001 11110 10100 10010 10001", " ": "00 00 00 00 00 00 00" };

// r: rectangle x y w h; c: disc x y radius; l: thick line x1 y1 x2 y2 width; t: triangle.
// Last item: # is owned cloth, o dark thread, a space cuts a hole.
const MOTIFS = {
  washer: [["r",4,2,20,22,"#"],["r",4,7,20,1,"o"],["r",6,4,5,1,"o"],["c",18,4.5,1,"o"],["r",21,4,1,1,"o"],
    ["c",14,15.5,6.2,"o"],["c",14,15.5,5.1,"#"],["l",10.5,16,13,15,0.6,"o"],["l",13,15,17.5,16,0.6,"o"]],
  drill: [["r",3,4,15,7,"#"],["r",18,5,3,5,"o"],["r",21,7,6,1,"o"],["l",8,10,6.5,19,2.6,"#"],["r",3,19,10,5,"#"],
    ["r",3,19,10,1,"o"],["r",10,12,2,3,"o"],["r",5,6,1,3,"o"],["r",7,6,1,3,"o"],["r",9,6,1,3,"o"]],
  book: [["r",5,2,18,22,"#"],["r",8,2,1,19,"o"],["r",6,21,17,2," "],["r",6,22,17,1,"o"],["r",11,6,9,1,"o"],
    ["r",11,8,7,1,"o"],["c",15.5,14.5,2.5,"o"],["c",15.5,14.5,1.4,"#"]],
  tent: [["t",14,3,1,23,27,23,"#"],["t",14,9,9,23,19,23,"o"],["t",14,13,11,23,17,23,"#"],["r",14,1,1,3,"o"]],
  bike: [["c",7,17,6.3,"#"],["c",7,17,4," "],["c",21,17,6.3,"#"],["c",21,17,4," "],["l",7,17,11,8,1.1,"#"],
    ["l",11,9,19,9,1.1,"#"],["l",11,9,14,17,1.1,"#"],["l",14,17,19,9,1.1,"#"],["l",7,17,14,17,1.1,"#"],
    ["l",21,17,18,5,1.1,"#"],["r",8,6,6,1,"o"],["r",17,4,5,1,"o"],["c",7,17,1,"o"],["c",21,17,1,"o"],["c",14,17,1,"o"]],
  sofa: [["r",5,5,18,10,"#"],["r",2,10,24,11,"#"],["r",6,10,16,1,"o"],["r",6,11,1,10,"o"],["r",21,11,1,10,"o"],
    ["r",14,11,1,5,"o"],["r",7,15,14,1,"o"],["r",3,21,2,3,"o"],["r",23,21,2,3,"o"]],
  coffee: [["r",5,2,18,6,"#"],["r",15,8,8,12,"#"],["r",4,20,20,4,"#"],["r",9,8,3,2,"o"],["r",7,13,7,6,"#"],
    ["r",7,13,7,1,"o"],["r",5,14,2,3,"o"],["r",5,20,18,1,"o"],["r",18,4,3,2,"o"]],
  ladder: [["l",9,2,5,24,1.3,"#"],["l",19,2,23,24,1.3,"#"],["r",8,5,12,2,"#"],["r",8,10,13,2,"#"],["r",7,15,15,2,"#"],
    ["r",6,20,16,2,"#"]],
  game: [["r",4,3,20,20,"#"],["c",9,8,1.6,"o"],["c",19,8,1.6,"o"],["c",14,13,1.6,"o"],["c",9,18,1.6,"o"],["c",19,18,1.6,"o"]],
  reader: [["r",5,1,18,24,"#"],["r",7,3,14,17," "],["r",8,5,12,1,"o"],["r",8,7,11,1,"o"],["r",8,9,12,1,"o"],
    ["r",8,11,9,1,"o"],["r",8,14,12,1,"o"],["r",8,16,10,1,"o"],["r",12,22,4,1,"o"]],
  pot: [["r",5,9,18,14,"#"],["r",2,11,3,3,"#"],["r",23,11,3,3,"#"],["r",4,7,20,2,"#"],["r",4,9,20,1,"o"],["r",12,4,4,3,"o"]],
  box: [["r",3,8,22,16,"#"],["t",3,8,7,3,21,3,"#"],["t",3,8,21,3,25,8,"#"],["r",3,8,22,1,"o"],["r",12,9,4,6,"o"]],
};

const INSIDE = {
  r: (a, x, y) => x > a[0] && x < a[0] + a[2] && y > a[1] && y < a[1] + a[3],
  c: (a, x, y) => Math.hypot(x - a[0], y - a[1]) <= a[2],
  l: (a, x, y) => {
    const dx = a[2] - a[0], dy = a[3] - a[1];
    const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy) <= a[4];
  },
  t: (a, x, y) => {
    const side = (i, j) => (x - a[j]) * (a[i + 1] - a[j + 1]) - (a[i] - a[j]) * (y - a[j + 1]);
    const s = [side(0, 2), side(2, 4), side(4, 0)];
    return s.every((v) => v <= 0) || s.every((v) => v >= 0);
  },
};

// The stitches of a motif from the bottom row up: those that show an owner, and the dark ones.
function places(name) {
  const owned = [], dark = [];
  for (let y = HIGH - 1; y >= 0; y--)
    for (let x = 0; x < WIDE; x++) {
      let mark = " ";
      for (const op of MOTIFS[name] || MOTIFS.box)
        if (INSIDE[op[0]](op.slice(1, -1), x + 0.5, y + 0.5)) mark = op[op.length - 1];
      if (mark === "#") owned.push([x, y]);
      if (mark === "o") dark.push([x, y]);
    }
  return { owned, dark };
}

function crosses(where, colour) {
  let up = "", down = "";
  for (const [x, y] of where) {
    up += "M" + (x * 10 + 2) + " " + (y * 10 + 8) + "l6-6";
    down += "M" + (x * 10 + 2) + " " + (y * 10 + 2) + "l6 6";
  }
  return '<path class="under" stroke="' + colour + '" d="' + up + '"/><path stroke="' + colour + '" d="' + down + '"/>';
}

function cloth(wide, high, inner) {
  return '<svg viewBox="0 0 ' + wide * 10 + " " + high * 10 + '" aria-hidden="true">' + inner + "</svg>";
}

function draw(box) {
  const { owned, dark } = places(box.dataset.motif), bands = JSON.parse(box.dataset.bands);
  let out = crosses(dark, INK), from = 0, sum = 0;
  bands.forEach(([colour, part], i) => {
    sum += part;
    const after = bands.length - 1 - i;  // every owner has at least one stitch
    const to = after ? Math.min(owned.length - after, Math.max(from + 1, Math.round(sum * owned.length))) : owned.length;
    out += crosses(owned.slice(from, to), colour);
    from = to;
  });
  box.innerHTML = cloth(WIDE, HIGH, out);
}

function word(box) {
  const red = [], blue = [];
  let x = 0;
  [...box.dataset.word].forEach((letter, n) => {
    const rows = LETTERS[letter].split(" ");
    rows.forEach((row, y) => [...row].forEach((bit, i) => bit === "1" && (n > 6 ? blue : red).push([x + i, y])));
    x += rows[0].length + 1;
  });
  box.innerHTML = cloth(x, 7, crosses(red, "#c32b3a") + crosses(blue, "#1d5fa8"));
}

const dress = () => document.querySelectorAll(".cloth").forEach(draw);

// The reckoning on the first page: the same rule as rule.py, week by week.
function simulate(form) {
  const told = document.getElementById("told"), picture = document.getElementById("demo-cloth");
  const presets = { washer: [420, 1, 2, 2.5], drill: [90, 3, 0.2, 0.3], book: [80, 3, 0.5, 0.5], tent: [160, 8, 0.1, 0.15],
    bike: [350, 1.5, 2, 2], sofa: [600, 0.5, 5, 5], coffee: [250, 0.25, 7, 7], ladder: [80, 3, 0.1, 0.1],
    game: [70, 2, 0.5, 0.5], reader: [150, 1, 2, 2], pot: [60, 0.3, 3, 3], box: [100, 2, 1, 1] };
  const threads = ["#c32b3a", "#1d5fa8", "#2f8a4c", "#dd9a16", "#7b4a9e", "#e06a28", "#1f9a9a"];
  const euro = (n) => "€" + n.toLocaleString("en", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const percent = (share) => (share * 100).toFixed(0) + "%";
  function run() {
    const number = (name) => Math.max(0, Number(form[name].value) || 0);
    const price = number("price"), fee = number("fee"), weeks = number("weeks");
    const mates = Math.max(1, Math.min(6, Math.round(number("mates"))));
    document.getElementById("when").textContent = weeks < 9 ? weeks + (weeks === 1 ? " week" : " weeks") : Math.round(weeks / 4.345) + " months";
    if (!(price > 0) || !(fee > 0) || fee > price / 2) {
      told.textContent = "A use should cost something, but less than half of what you paid.";
      return;
    }
    const shares = [1, ...Array(mates).fill(0)];
    const uses = [number("mine"), ...Array(mates).fill(number("theirs"))];
    let got = 0, spent = 0;
    for (let week = 0; week < weeks; week++) {
      const value = price * 0.85 ** (week / 52);
      uses.forEach((count, who) => {
        const others = 1 - shares[who], piece = others * (1 - (1 - fee / price) ** count);
        if (!(piece > 0)) return;
        if (who) got += (value * piece * shares[0]) / others;
        else spent += value * piece;
        for (let o = 0; o < shares.length; o++) if (o !== who) shares[o] *= 1 - piece / others;
        shares[who] += piece;
      });
    }
    picture.dataset.motif = form.motif.value;
    picture.dataset.bands = JSON.stringify(shares.map((s, i) => [threads[i], s]).filter(([, s]) => s > 0.0005));
    draw(picture);
    const net = got - spent, worth = shares[0] * price * 0.85 ** (weeks / 52);
    told.innerHTML = weeks === 0 ? "On the first day all of it is yours, in red thread. Move the time." :
      "<b>" + percent(shares[0]) + "</b> of it is still yours, in red thread, and worth <b>" + euro(worth) + "</b>. " +
      (net >= 0 ? "You have <b>" + euro(net) + "</b> of your money back. " : "You paid <b>" + euro(-net) + "</b> more than you got. ") +
      (mates > 1 ? "Each of the others owns " : "The other one owns ") + percent(shares[1]) + ". " +
      "If you moved out today, there would be nothing to settle.";
  }
  form.motif.addEventListener("change", () => {
    [form.price.value, form.fee.value, form.mine.value, form.theirs.value] = presets[form.motif.value];
    run();
  });
  form.addEventListener("input", run);
  form.addEventListener("submit", (event) => event.preventDefault());
  run();
}

// Pages inside the home renew themselves when something changed, unless somebody is writing.
async function live() {
  let known = null;
  for (;;) {
    try {
      const now = await (await fetch("/pulse")).text(), main = document.querySelector("main");
      const writing = main.querySelector("details[open]") || [...main.querySelectorAll("input:not([type=hidden]),textarea")]
        .some((field) => field === document.activeElement || field.value !== field.defaultValue);
      if (known !== null && now !== known && !writing) {
        const page = new DOMParser().parseFromString(await (await fetch(location.pathname)).text(), "text/html");
        main.replaceWith(document.adoptNode(page.querySelector("main")));
        dress();
        known = now;
      }
      if (known === null) known = now;
    } catch { /* the program was stopped; the page stays as it is */ }
    await new Promise((done) => setTimeout(done, 1500));
  }
}

document.querySelectorAll(".word").forEach(word);
dress();
const sim = document.getElementById("sim"), picker = document.getElementById("new-motif");
if (sim) simulate(sim);
if (picker) picker.addEventListener("change", () => {
  const picture = document.getElementById("new-cloth");
  picture.dataset.motif = picker.value;
  draw(picture);
});
if (/^\/(home|pay|till|me|thing\/\d+)$/.test(location.pathname)) live();
