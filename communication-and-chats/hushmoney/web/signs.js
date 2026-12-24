// The signs under which people talk below one notice: twelve things from a stairwell, in two colours.
const THINGS = [
  ["umbrella", "M12 3a9 9 0 0 0-9 9h18a9 9 0 0 0-9-9zM12 12v7a2 2 0 0 1-4 0"],
  ["bicycle", "M6 11a4 4 0 1 0 .01 0zM18 11a4 4 0 1 0 .01 0zM6 15l4-7h6l2 7M10 8l3 7M9 6h3"],
  ["fern", "M12 21V6M12 18c-5 0-6-3-6-5 4 0 6 2 6 5zM12 18c5 0 6-3 6-5-4 0-6 2-6 5zM12 11c-4 0-5-3-5-5 4 0 5 2 5 5zM12 11c4 0 5-3 5-5-4 0-5 2-5 5z"],
  ["boot", "M8 3h6v10l6 3v4H8z"],
  ["bottle", "M10 3h4v5l2 3v10H8V11l2-3z"],
  ["key", "M8 12a4 4 0 1 1 .01 0zM11 10l9 9M17 16l-2 2M20 19l-2 2"],
  ["lamp", "M8 4h8l4 9H4zM12 13v7M8 20h8"],
  ["bell", "M5 17h14l-2-3V9a5 5 0 0 0-10 0v5zM10 20h4"],
  ["bucket", "M5 9h14l-2 12H7zM5 9a7 6 0 0 1 14 0"],
  ["ladder", "M8 3v18M16 3v18M8 7h8M8 12h8M8 17h8"],
  ["parcel", "M4 7h16v13H4zM4 11h16M12 7v7"],
  ["kettle", "M7 9h9v11H7zM9 9a3 3 0 0 1 5 0M16 12l5-3M7 12c-4 0-4 6 0 6"],
];

export function sign(number) {
  const [name, path] = THINGS[number % THINGS.length];
  const colour = number < THINGS.length ? "red" : "blue";
  return { name: `The ${colour} ${name}`, path, colour };
}
