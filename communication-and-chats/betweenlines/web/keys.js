// The keys of this device: which houses it can enter, and as whom.
const PLACE = "betweenlines.houses";
const read = () => JSON.parse(localStorage.getItem(PLACE) ?? "{}");

export const houses = () => Object.entries(read()).map(([id, m]) => ({ id, ...m }));
export const find = (id) => read()[id];
export function keep(house, name) {
  const id = house.house + "." + house.seat;
  localStorage.setItem(PLACE, JSON.stringify({ ...read(), [id]: { link: house.ownLink, title: house.title, name } }));
  return id;
}
export function forget(id) {
  const all = read();
  delete all[id];
  localStorage.setItem(PLACE, JSON.stringify(all));
}
