// Small things every page uses: building elements, calling the server, seats, the split and the seam.

export function h(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "style") for (const [k, v] of Object.entries(value)) node.style.setProperty(k, v);
    else if (name === "value") node.value = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(9).filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

export async function call(path, body, key = "", signal) {
  let answer;
  try {
    answer = await fetch("/api" + path, {
      method: body ? "POST" : "GET", signal,
      headers: { "X-Key": key, ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body && JSON.stringify(body),
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("twominds is not answering. Is it still running?");
  }
  const value = await answer.json();
  if (!answer.ok) throw new Error(value.error);
  return value;
}

// A second seat lets one person try both sides in one browser.
export const seat = new URLSearchParams(location.search).get("seat") || "";
export const keep = {
  get: (name) => localStorage.getItem(seat + "/" + name),
  set: (name, value) => localStorage.setItem(seat + "/" + name, value),
};

let toastTimer;
export function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.className = "on";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.className = ""), 6000);
}
// Runs an action of the person; what goes wrong is told, not swallowed.
export const act = (work) => async (event) => {
  event?.preventDefault();
  const button = event?.submitter || (event?.currentTarget?.tagName === "BUTTON" ? event.currentTarget : null);
  if (button) button.disabled = true;
  try { await work(event); } catch (error) { toast(error.message); } finally { if (button) button.disabled = false; }
};

export const money = (pico) => {
  const xmr = pico / 1e12;
  return (xmr >= 0.001 || xmr === 0 ? xmr.toFixed(4) : xmr.toFixed(8)).replace(/\.?0+$/, "") + " XMR";
};
export const steps = (n) => n + (n === 1 ? " step" : " steps");
export function timeLeft(seconds) {
  if (seconds < 90) return "a minute";
  if (seconds < 5400) return Math.round(seconds / 60) + " minutes";
  if (seconds < 129600) return Math.round(seconds / 3600) + " hours";
  return Math.round(seconds / 86400) + " days";
}

// One stretch of the seam: it enters at `from` percent and leaves at `to` percent of the width.
export function seam(from, to, className, ...content) {
  const row = h("div", { class: "row " + className });
  row.innerHTML = `<svg class="seam" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path class="ground"/><path class="line"/></svg>`;
  const [ground, line] = row.querySelectorAll("path");
  const draw = (x, y) => {
    const curve = x === y ? `L${y} 100` : `C${x} 55 ${y} 45 ${y} 100`;
    ground.setAttribute("d", `M0 0H${x}${curve}H0Z`);
    line.setAttribute("d", `M${x} 0${curve}`);
  };
  draw(from, to);
  row.shift = (value) => draw(value, value); // while the person still drags
  row.append(h("div", { class: "in" }, ...content));
  return row;
}

// The split bar: the person drags the border between two answers. Value: percent of answer a.
export function split(a, b, value, onchange = () => {}) {
  const left = h("output"), right = h("output");
  const range = h("input", { type: "range", min: 0, max: 100, step: 1, value,
    "aria-label": `How much of your mind is with “${a}”; the rest is with “${b}”` });
  const nameA = h("span"), nameB = h("span");
  const box = h("div", { class: "split" },
    h("div", { class: "names" },
      h("button", { type: "button", class: "a", title: "Five steps this way", onclick: () => nudge(5) }, nameA, " ", left),
      h("button", { type: "button", class: "b", title: "Five steps this way", onclick: () => nudge(-5) }, right, " ", nameB)),
    range);
  const show = () => {
    left.textContent = range.value + "%";
    right.textContent = 100 - range.value + "%";
    range.style.setProperty("--p", range.value + "%");
    range.setAttribute("aria-valuetext", `${range.value}% ${a}, ${100 - range.value}% ${b}`);
    onchange(+range.value);
  };
  const nudge = (by) => { range.value = +range.value + by; show(); };
  range.addEventListener("input", show);
  Object.defineProperty(box, "value", { get: () => +range.value, set: (v) => { range.value = v; show(); } });
  box.rename = (x, y) => { a = x; b = y; nameA.textContent = x; nameB.textContent = y; show(); };
  box.rename(a, b);
  return box;
}

export function dialog(title, ...content) {
  const box = h("dialog", { "aria-label": title },
    h("form", { method: "dialog" }, h("h2", { tabindex: -1, autofocus: true }, title), h("button", { class: "x", "aria-label": "Close" }, "×")),
    ...content);
  document.body.append(box);
  box.addEventListener("close", () => box.remove());
  box.addEventListener("click", (event) => { if (event.target === box) box.close(); });
  box.showModal();
  return box;
}

export async function copy(text) {
  await navigator.clipboard.writeText(text);
  toast("Copied.");
}

// The practice wallet: a real wallet on the private chain, kept by the practice town.
export async function practiceAddress() {
  if (!keep.get("practice")) keep.set("practice", (await call("/practice", {})).address);
  return keep.get("practice");
}
export async function showPractice() {
  const chip = document.getElementById("practice"), address = keep.get("practice");
  if (!chip || !address) return;
  try {
    const { received } = await call("/practice?address=" + address);
    chip.textContent = "Practice wallet: " + money(received);
  } catch { keep.set("practice", ""); chip.textContent = ""; } // the practice town was started afresh
}

export function top() {
  setTimeout(showPractice);
  return h("header", { class: "top" },
    h("a", { class: "brand", href: "/" }, h("span", {}, "two"), h("span", {}, "minds")),
    h("span", { id: "practice" }),
    h("nav", {}, h("a", { href: "/help" }, "How it works"), h("a", { class: "button", href: "/ask" }, "Ask")));
}
