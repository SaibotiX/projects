// h("a.button", {href: "/"}, "text", child): elements without ever parsing text as HTML.
export function h(what, props = {}, ...children) {
  const [tag, ...classes] = what.split(".");
  const el = document.createElement(tag || "div");
  if (classes.length) el.className = classes.join(" ");
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key in el && key !== "list") el[key] = value;
    else el.setAttribute(key, value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export async function ask(url, body) {
  let answer;
  try {
    answer = await fetch(url, body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": body instanceof Blob ? "application/octet-stream" : "application/json" },
      body: body instanceof Blob ? body : JSON.stringify(body),
    });
  } catch {
    throw new Error("Hollowbook does not answer. Is it still running?");
  }
  const found = await answer.json();
  if (!answer.ok) throw new Error(found.problem);
  return found;
}

// Runs what a button does: it waits, and says beside itself what went wrong.
export function doing(act) {
  return async (event) => {
    event.preventDefault();
    const at = event.currentTarget;
    const button = at.matches("form") ? event.submitter ?? at.querySelector("button") : at;
    const place = at.matches("form") ? at : at.closest(".row") ?? at;
    const next = place.nextElementSibling;
    if (next?.classList.contains("problem")) next.remove();
    button.disabled = true;
    const wait = h("p.waiting", { role: "status" }, "One moment. Moving coins takes a little while …");
    const timer = setTimeout(() => place.after(wait), 1500);
    try {
      await act(event);
    } catch (error) {
      place.after(h("p.problem", { role: "alert" }, error.message));
    } finally {
      clearTimeout(timer);
      wait.remove();
      button.disabled = false;
    }
  };
}
