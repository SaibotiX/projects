// Made by tools/simulate.mjs; do not edit. value: what each head start is worth, in log-odds.
// alone: how often weaker computer players win with no head start, from nearly equal to beginner.
// games: played per cell, null where it was calculated exactly.
export const LADDERS = {
 "memory": {
  "value": [
   0,
   0.25,
   0.45,
   0.69,
   0.96,
   1.29,
   1.64,
   2.01,
   2.47,
   3.05,
   3.78,
   4.79
  ],
  "alone": [
   0.265,
   0.086,
   0.005,
   0
  ],
  "games": 3000
 },
 "memory12": {
  "value": [
   0,
   0.32,
   0.66,
   1.06,
   1.63,
   2.39,
   3.72
  ],
  "alone": [
   0.318,
   0.157,
   0.057,
   0.011
  ],
  "games": 4000
 },
 "rally": {
  "value": [
   0,
   0.38,
   0.79,
   1.23,
   1.72,
   2.26,
   2.88,
   3.58,
   4.39
  ],
  "alone": [
   0.313,
   0.164,
   0.045,
   0.005
  ],
  "games": null
 },
 "ludo": {
  "value": [
   0,
   0.11,
   0.28,
   1.29,
   2.78,
   4.67
  ],
  "alone": [
   0.416,
   0.319,
   0.188
  ],
  "games": 3000
 },
 "eights": {
  "value": [
   0,
   0.14,
   0.25,
   0.44,
   0.63
  ],
  "alone": [
   0.466,
   0.422,
   0.407
  ],
  "games": 4000
 }
};
