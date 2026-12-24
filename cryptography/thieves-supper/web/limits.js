// The player's own limits. They live in this browser; nobody else learns of them.

const DAY = 86_400_000;
const KINDS = {
  stake: { label: "Most I stake in a day", unit: "coins", start: 60 },
  loss: { label: "Most I lose in a day", unit: "coins", start: 40 },
  minutes: { label: "Longest I play in a day", unit: "minutes", start: 90 },
};
const read = () => {
  const kept = JSON.parse(localStorage.getItem("limits") ?? "{}"), now = Date.now();
  for (const kind in KINDS) {
    kept[kind] ??= { value: KINDS[kind].start };
    if (kept[kind].next && kept[kind].from <= now) kept[kind] = { value: kept[kind].next };
  }
  kept.suppers = (kept.suppers ?? []).filter(supper => supper.at > now - DAY);
  return kept;
};
const write = kept => localStorage.setItem("limits", JSON.stringify(kept));

function used(kept) {
  const sum = pick => kept.suppers.reduce((total, supper) => total + pick(supper), 0);
  return {
    stake: sum(s => s.stake),
    loss: Math.max(0, sum(s => s.stake - (s.won ?? 0))), // a supper left early counts as lost
    minutes: Math.round(sum(s => s.minutes ?? Math.min(20, (Date.now() - s.at) / 60_000))),
  };
}

export const limits = {
  /** Why the player's own limits forbid this supper, or "". If they allow it, it counts from now on. */
  refusal(stake) {
    const kept = read(), so = used(kept), open = "You can look at it under My limits.";
    if (so.stake + stake > kept.stake.value) return `This would pass your own limit of ${kept.stake.value} coins staked in 24 hours. ${open}`;
    if (so.loss + stake > kept.loss.value) return `You could pass your own limit of ${kept.loss.value} coins lost in 24 hours. ${open}`;
    if (so.minutes >= kept.minutes.value) return `You have reached your own limit of ${kept.minutes.value} minutes in 24 hours. ${open}`;
    kept.suppers.push({ at: Date.now(), stake });
    write(kept);
    return "";
  },
  finished(stake, won) {
    const kept = read(), supper = kept.suppers.findLast(s => !s.done && s.stake === stake);
    if (supper) Object.assign(supper, { done: true, won, minutes: (Date.now() - supper.at) / 60_000 });
    write(kept);
  },
  draw(form) {
    const kept = read(), so = used(kept);
    form.innerHTML = Object.entries(KINDS).map(([kind, { label, unit }]) => `<label for="limit-${kind}">${label}</label>
      <div class="row"><input id="limit-${kind}" type="number" min="0" max="100000" value="${kept[kind].value}"><span>${unit}</span></div>
      <p class="small">Used in the last 24 hours: ${Math.round(so[kind] * 100) / 100}.${kept[kind].next ? ` Rises to ${kept[kind].next} on ${new Date(kept[kind].from).toLocaleString()}.` : ""}</p>`).join("")
      + '<button>Save my limits</button><p role="status" class="small"></p>';
    form.onsubmit = event => {
      event.preventDefault();
      const now = read();
      for (const kind in KINDS) {
        const wish = Math.max(0, Math.floor(Number(form.querySelector(`#limit-${kind}`).value) || 0));
        if (wish < now[kind].value) now[kind] = { value: wish };
        else if (wish > now[kind].value && now[kind].next !== wish) now[kind] = { value: now[kind].value, next: wish, from: Date.now() + DAY };
      }
      write(now);
      limits.draw(form);
      form.querySelector("[role=status]").textContent = "Saved.";
    };
  },
};
