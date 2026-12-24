// Talks to the house: moves, and one long question at a time for all seats that live in this page.
export async function ask(path, body = {}) {
  let answer;
  try {
    answer = await fetch(new URL(path, globalThis.kiteHouse ?? location.origin), { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  } catch { throw Object.assign(new Error('The exchange does not answer. Is the program still running?'), { away: true }); }
  const said = await answer.json();
  if (!answer.ok) throw Object.assign(new Error(said.error), { refused: true });
  return said;
}

/** Calls `update(player, view, mail)` for every player whenever the table has changed, until `stop` aborts.
 *  players: [{player, token}]; without any, `update(null, view, [])` for an onlooker. */
export async function follow(id, seats, update, { stopped, trouble }) {
  let since = -1; let mail = 0;
  while (!stopped()) {
    try {
      const news = await ask(`/api/t/${id}/watch`, { tokens: seats.map((s) => s.token), since, mail });
      if (stopped()) return;
      trouble(null);
      if (!news.views) continue;
      since = news.version; mail = news.mailCount;
      await Promise.all(news.views.map((view, i) => update(seats[i]?.player ?? null, view, news.mail)));
    } catch (error) {
      if (!error.away && !error.refused) throw error;   // a fault of this page: say so, do not hide it
      trouble(error);
      if (error.refused) return;
      await new Promise((done) => setTimeout(done, 1500));
    }
  }
}
