// Monero's own curve arithmetic (crypto-ops.c, BSD licence, release 0.18.4.0) behind a few calls that
// JavaScript can make. Points travel as ge_p3, 160 bytes, through the two buffers below.
#include <stdint.h>
#include "crypto-ops.h"

#define MOST 2200               // a payment to sixteen people needs a little over 2048 points at once
static ge_p3 points[MOST];
static unsigned char scalars[MOST][32];
static ge_p3 result;
static unsigned char bytes[32];

ge_p3 *points_at(void) { return points; }
unsigned char *scalars_at(void) { return scalars[0]; }
ge_p3 *result_at(void) { return &result; }
unsigned char *bytes_at(void) { return bytes; }

static void add(ge_p3 *r, const ge_p3 *a, const ge_p3 *b) {
  ge_cached c; ge_p1p1 t;
  ge_p3_to_cached(&c, b); ge_add(&t, a, &c); ge_p1p1_to_p3(r, &t);
}
static void twice(ge_p3 *p) {
  ge_p2 q; ge_p1p1 t;
  ge_p3_to_p2(&q, p); ge_p2_dbl(&t, &q); ge_p1p1_to_p3(p, &t);
}

int decode(void) { return ge_frombytes_vartime(&result, bytes) == 0; }
void encode(void) { ge_p3_tobytes(bytes, &points[0]); }
void add_two(void) { add(&result, &points[0], &points[1]); }
void eight_times(void) { result = points[0]; twice(&result); twice(&result); twice(&result); }
void times_base(void) { ge_scalarmult_base(&result, scalars[0]); }      // fixed time
void times(void) { ge_scalarmult_p3(&result, scalars[0], &points[0]); } // fixed time
void onto_curve(void) {                                                 // bytes: a keccak hash
  ge_p2 p; ge_p1p1 t;
  ge_fromfe_frombytes_vartime(&p, bytes); ge_mul8(&t, &p); ge_p1p1_to_p3(&result, &t);
}

static unsigned digit(const unsigned char *s, int at, int width) {
  unsigned v = 0;
  for (int i = 0; i < width && at + i < 256; i++) v |= ((s[(at + i) >> 3] >> ((at + i) & 7)) & 1u) << i;
  return v;
}

// A few points: a table of sixteen multiples for each, and shared doublings (Straus).
static void sum_of_few(int n) {
  static ge_cached table[24][16];
  for (int i = 0; i < n; i++) {
    ge_p3 p = points[i];
    for (int k = 1; k < 16; k++) { ge_p3_to_cached(&table[i][k], &p); add(&p, &p, &points[i]); }
  }
  result = ge_p3_identity;
  for (int at = 252; at >= 0; at -= 4) {
    ge_p2 q; ge_p1p1 t;
    ge_p3_to_p2(&q, &result);
    for (int i = 0; i < 4; i++) { ge_p2_dbl(&t, &q); if (i < 3) ge_p1p1_to_p2(&q, &t); }
    ge_p1p1_to_p3(&result, &t);
    for (int i = 0; i < n; i++) {
      unsigned d = digit(scalars[i], at, 4);
      if (d) { ge_add(&t, &result, &table[i][d]); ge_p1p1_to_p3(&result, &t); }
    }
  }
}

// The sum of points[i] * scalars[i]; many points by buckets (Pippenger). Not in fixed time.
void sum_of(int n) {
  if (n <= 24) { sum_of_few(n); return; }
  static ge_p3 buckets[256];
  const int width = n < 48 ? 4 : n < 128 ? 5 : n < 500 ? 6 : 8;
  result = ge_p3_identity;
  for (int at = (252 / width) * width; at >= 0; at -= width) {
    for (int i = 0; i < width; i++) twice(&result);
    for (int i = 1; i < 1 << width; i++) buckets[i] = ge_p3_identity;
    for (int i = 0; i < n; i++) {
      unsigned d = digit(scalars[i], at, width);
      if (d) add(&buckets[d], &buckets[d], &points[i]);
    }
    ge_p3 run = ge_p3_identity, sum = ge_p3_identity;
    for (int i = (1 << width) - 1; i > 0; i--) { add(&run, &run, &buckets[i]); add(&sum, &sum, &run); }
    add(&result, &result, &sum);
  }
}
