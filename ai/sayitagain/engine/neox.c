// A GPT-NeoX language model (Pythia-160m) that can be asked and that can learn, in one file.
// Builds as WebAssembly for the page and as a shared library for the tests.
// Learning is plain gradient descent on "guess the next word", one sentence at a time. Every matrix
// is changed the moment its own gradient has been used, so no second copy of the model is needed.
#include <stdint.h>
#ifdef __wasm__
#define EXPORT(name) __attribute__((export_name(#name))) name
#else
#define EXPORT(name) name
#endif

enum { V = 50304, D = 768, HD = 64, H = D / HD, ROT = 16, L = 12, M = 4 * D, T = 96 };

typedef float vec __attribute__((vector_size(32), aligned(4)));
#define W 8

// Weights, in the order of the file: tables first, then each layer.
typedef struct {
  float n1w[D], n1b[D], n2w[D], n2b[D];
  float qkv[3 * D * D], qkvb[3 * D], out[D * D], outb[D];
  float up[M * D], upb[M], down[D * M], downb[D];
} Layer;
static struct {
  float in[V * D];
  Layer layer[L];
  float nw[D], nb[D];
  float vocab[V * D];
} w;

int EXPORT(weight_count)(void) { return sizeof w / 4; }
float *EXPORT(weights_at)(void) { return (float *)&w; }

// ---- small mathematics ----
static float ex(float x) {  // e^x, relative error below 2e-6
  if (x < -87) return 0;
  if (x > 88) x = 88;
  float n = __builtin_floorf(x * 1.44269504f + 0.5f);
  float r = x - n * 0.693359375f + n * 2.12194440e-4f;
  float p = 1 + r * (1 + r * (0.5f + r * (0.166666667f + r * (0.0416666667f + r * (0.00833333333f + r * 0.00138888889f)))));
  union { int32_t i; float f; } u = {((int32_t)n + 127) << 23};
  return p * u.f;
}
static float ln(float x) {
  union { float f; int32_t i; } u = {x};
  int e = (u.i >> 23) - 127;
  u.i = (u.i & 0x7fffff) | 0x3f800000;
  float m = u.f;
  if (m > 1.41421356f) { m *= 0.5f; e++; }
  float s = (m - 1) / (m + 1), z = s * s;
  return e * 0.693147181f + 2 * s * (1 + z * (0.333333333f + z * (0.2f + z * (0.142857143f + z * 0.111111111f))));
}
static float phi(float x) {  // share of the normal distribution below x (Abramowitz and Stegun 7.1.26)
  float a = (x < 0 ? -x : x) * 0.707106781f, t = 1 / (1 + 0.3275911f * a);
  float e = t * (0.254829592f + t * (-0.284496736f + t * (1.421413741f + t * (-1.453152027f + t * 1.061405429f)))) * ex(-a * a);
  return x < 0 ? 0.5f * e : 1 - 0.5f * e;
}
static float dot(const float *a, const float *b, int n) {
  vec s = {0}, s2 = {0};
  int i = 0;
  for (; i + 2 * W <= n; i += 2 * W) {
    s += *(const vec *)(a + i) * *(const vec *)(b + i);
    s2 += *(const vec *)(a + i + W) * *(const vec *)(b + i + W);
  }
  s += s2;
  float r = 0;
  for (int j = 0; j < W; j++) r += s[j];
  for (; i < n; i++) r += a[i] * b[i];
  return r;
}
static void axpy(float *y, float k, const float *x, int n) {
  int i = 0;
  for (; i + W <= n; i += W) *(vec *)(y + i) += k * *(const vec *)(x + i);
  for (; i < n; i++) y[i] += k * x[i];
}

// ---- layers ----
// y[t] = m x[t] + b
static void linear(const float *m, const float *b, int out, int in, const float *x, float *y, int n) {
  for (int o = 0; o < out; o++)
    for (int t = 0; t < n; t++) y[t * out + o] = dot(m + (long)o * in, x + t * in, in) + b[o];
}
// Adds the gradient at x to gx, then changes m and b.
static void linear_learn(float *m, float *b, int out, int in, const float *x, const float *gy, float *gx, int n, float rate) {
  for (int o = 0; o < out; o++) {
    float *row = m + (long)o * in;
    for (int t = 0; t < n; t++) if (gy[t * out + o]) axpy(gx + t * in, gy[t * out + o], row, in);
    if (rate == 0) continue;
    for (int t = 0; t < n; t++) {
      float g = gy[t * out + o];
      if (!g) continue;
      axpy(row, -rate * g, x + t * in, in);
      if (b) b[o] -= rate * g;
    }
  }
}
static float root(float x) { return __builtin_sqrtf(x); }
static void norm(const float *a, const float *b, const float *x, float *z, float *inv, float *y, int n) {
  for (int t = 0; t < n; t++) {
    const float *p = x + t * D;
    float mean = 0, var = 0;
    for (int i = 0; i < D; i++) mean += p[i];
    mean /= D;
    for (int i = 0; i < D; i++) { float d = p[i] - mean; var += d * d; }
    inv[t] = 1 / root(var / D + 1e-5f);
    for (int i = 0; i < D; i++) {
      z[t * D + i] = (p[i] - mean) * inv[t];
      y[t * D + i] = z[t * D + i] * a[i] + b[i];
    }
  }
}
static void norm_learn(float *a, float *b, const float *z, const float *inv, const float *gy, float *gx, int n, float rate) {
  for (int t = 0; t < n; t++) {
    float mean = 0, along = 0, g[D];
    for (int i = 0; i < D; i++) { g[i] = gy[t * D + i] * a[i]; mean += g[i]; along += g[i] * z[t * D + i]; }
    mean /= D; along /= D;
    for (int i = 0; i < D; i++) gx[t * D + i] += (g[i] - mean - z[t * D + i] * along) * inv[t];
  }
  for (int t = 0; t < n; t++) for (int i = 0; i < D; i++) {
    a[i] -= rate * gy[t * D + i] * z[t * D + i];
    b[i] -= rate * gy[t * D + i];
  }
}

static float turn_cos[T][ROT / 2], turn_sin[T][ROT / 2];
// Turns queries and keys by their place in the sentence; way = -1 turns back.
static void rotate(float *v, int t, float way) {
  for (int i = 0; i < ROT / 2; i++) {
    float c = turn_cos[t][i], s = way * turn_sin[t][i], p = v[i], q = v[i + ROT / 2];
    v[i] = p * c - q * s;
    v[i + ROT / 2] = q * c + p * s;
  }
}

// ---- what is kept from asking, for learning ----
static struct {
  float z1[T * D], i1[T], x1[T * D], z2[T * D], i2[T], x2[T * D];
  float qkv[T * 3 * D], att[H * T * T], mix[T * D], mid[T * M], act[T * M];
} kept[L];
static float h[T * D], zf[T * D], invf[T], xf[T * D], tmp[T * M], g[T * D], gn[T * D], gm[T * M], gq[T * 3 * D], gmix[T * D];
static float logits[V];
int tokens[T];
int *EXPORT(token_slots)(void) { return tokens; }
float *EXPORT(chances)(void) { return logits; }

// Attention goes through q, k, v as laid out by GPT-NeoX: per head 3 * HD numbers.
static float *slot(float *qkv, int t, int head, int part) { return qkv + t * 3 * D + (head * 3 + part) * HD; }

static void think(int n) {
  for (int t = 0; t < n; t++) for (int i = 0; i < D; i++) h[t * D + i] = w.in[(long)tokens[t] * D + i];
  for (int l = 0; l < L; l++) {
    Layer *p = &w.layer[l];
    norm(p->n1w, p->n1b, h, kept[l].z1, kept[l].i1, kept[l].x1, n);
    norm(p->n2w, p->n2b, h, kept[l].z2, kept[l].i2, kept[l].x2, n);
    linear(p->qkv, p->qkvb, 3 * D, D, kept[l].x1, kept[l].qkv, n);
    for (int i = 0; i < n * D; i++) kept[l].mix[i] = 0;
    for (int a = 0; a < H; a++) {
      for (int t = 0; t < n; t++) { rotate(slot(kept[l].qkv, t, a, 0), t, 1); rotate(slot(kept[l].qkv, t, a, 1), t, 1); }
      for (int t = 0; t < n; t++) {
        float *att = kept[l].att + (a * T + t) * T, top = -1e30f, sum = 0;
        for (int s = 0; s <= t; s++) {
          att[s] = dot(slot(kept[l].qkv, t, a, 0), slot(kept[l].qkv, s, a, 1), HD) * 0.125f;
          if (att[s] > top) top = att[s];
        }
        for (int s = 0; s <= t; s++) sum += att[s] = ex(att[s] - top);
        for (int s = 0; s <= t; s++) {
          att[s] /= sum;
          axpy(kept[l].mix + t * D + a * HD, att[s], slot(kept[l].qkv, s, a, 2), HD);
        }
      }
    }
    linear(p->out, p->outb, D, D, kept[l].mix, tmp, n);
    for (int i = 0; i < n * D; i++) h[i] += tmp[i];
    linear(p->up, p->upb, M, D, kept[l].x2, kept[l].mid, n);
    for (int i = 0; i < n * M; i++) kept[l].act[i] = kept[l].mid[i] * phi(kept[l].mid[i]);
    linear(p->down, p->downb, D, M, kept[l].act, tmp, n);
    for (int i = 0; i < n * D; i++) h[i] += tmp[i];
  }
  norm(w.nw, w.nb, h, zf, invf, xf, n);
}

// Chances of every word piece to follow position t; needs think() first.
static void guess(int t) {
  float top = -1e30f, sum = 0;
  for (int v = 0; v < V; v++) { logits[v] = dot(w.vocab + (long)v * D, xf + t * D, D); if (logits[v] > top) top = logits[v]; }
  for (int v = 0; v < V; v++) sum += logits[v] = ex(logits[v] - top);
  for (int v = 0; v < V; v++) logits[v] /= sum;
}

// Reads n tokens and leaves the chances for the next one in chances().
void EXPORT(ask)(int n) { think(n); guess(n - 1); }

// How likely the tokens from place "from" on are, given those before: natural logarithm.
float EXPORT(weigh)(int n, int from) {
  float sum = 0;
  think(n);
  for (int t = from - 1; t < n - 1; t++) { guess(t); sum += ln(logits[tokens[t + 1]] + 1e-30f); }
  return sum;
}

// Reads the sentence once and learns from it. Gives the surprise per token before learning.
float EXPORT(learn)(int n, float rate) {
  int m = n - 1;  // the first word of a sentence cannot be guessed, so nothing is learnt from it
  float loss = 0;
  think(n);
  for (int i = 0; i < n * D; i++) g[i] = gn[i] = 0;
  // The gradient of all guesses is gathered before the table of words is changed.
  static float all[T][V];
  for (int t = 1; t < m; t++) {
    guess(t);
    loss -= ln(logits[tokens[t + 1]] + 1e-30f);
    for (int v = 0; v < V; v++) all[t][v] = logits[v] / (m - 1);
    all[t][tokens[t + 1]] -= 1.0f / (m - 1);
  }
  for (int v = 0; v < V; v++) {
    float *row = w.vocab + (long)v * D;
    for (int t = 1; t < m; t++) axpy(gn + t * D, all[t][v], row, D);
    for (int t = 1; t < m; t++) axpy(row, -rate * all[t][v], xf + t * D, D);
  }
  norm_learn(w.nw, w.nb, zf, invf, gn, g, n, rate);
  for (int l = L - 1; l >= 0; l--) {
    Layer *p = &w.layer[l];
    static float gx1[T * D], gx2[T * D];
    for (int i = 0; i < n * D; i++) gx1[i] = gx2[i] = gmix[i] = 0;
    for (int i = 0; i < n * M; i++) gm[i] = 0;
    linear_learn(p->down, p->downb, D, M, kept[l].act, g, gm, n, rate);
    for (int i = 0; i < n * M; i++) {
      float x = kept[l].mid[i];
      gm[i] *= phi(x) + x * 0.398942280f * ex(-0.5f * x * x);
    }
    linear_learn(p->up, p->upb, M, D, kept[l].x2, gm, gx2, n, rate);
    linear_learn(p->out, p->outb, D, D, kept[l].mix, g, gmix, n, rate);
    for (int i = 0; i < n * 3 * D; i++) gq[i] = 0;
    for (int a = 0; a < H; a++) {
      for (int t = 0; t < n; t++) {
        float *att = kept[l].att + (a * T + t) * T, *up = gmix + t * D + a * HD, ga[T], mean = 0;
        for (int s = 0; s <= t; s++) {
          ga[s] = dot(up, slot(kept[l].qkv, s, a, 2), HD);
          mean += ga[s] * att[s];
          axpy(slot(gq, s, a, 2), att[s], up, HD);
        }
        for (int s = 0; s <= t; s++) {
          float d = (ga[s] - mean) * att[s] * 0.125f;
          axpy(slot(gq, t, a, 0), d, slot(kept[l].qkv, s, a, 1), HD);
          axpy(slot(gq, s, a, 1), d, slot(kept[l].qkv, t, a, 0), HD);
        }
      }
      for (int t = 0; t < n; t++) { rotate(slot(gq, t, a, 0), t, -1); rotate(slot(gq, t, a, 1), t, -1); }
    }
    linear_learn(p->qkv, p->qkvb, 3 * D, D, kept[l].x1, gq, gx1, n, rate);
    norm_learn(p->n1w, p->n1b, kept[l].z1, kept[l].i1, gx1, g, n, rate);
    norm_learn(p->n2w, p->n2b, kept[l].z2, kept[l].i2, gx2, g, n, rate);
  }
  for (int t = 0; t < n; t++) axpy(w.in + (long)tokens[t] * D, -rate, g + t * D, D);
  return loss / (m - 1);
}

// ---- weights arrive as half-precision numbers, piece by piece ----
static uint16_t inbox[1 << 16];
uint16_t *EXPORT(inbox_at)(void) { return inbox; }
void EXPORT(unpack)(int at, int n) {
  float *to = (float *)&w + at;
  for (int i = 0; i < n; i++) {
    uint32_t x = inbox[i], s = (x & 0x8000) << 16, e = x >> 10 & 31, f = x & 1023;
    union { uint32_t i; float f; } u;
    if (e) u.i = s | (e + 112) << 23 | f << 13;
    else { u.f = f * 5.9604644775390625e-8f; u.i |= s; }
    to[i] = u.f;
  }
}
// cos and sin of the turning angles come from outside, T * ROT / 2 pairs.
void EXPORT(set_turn)(int t, int i, float c, float s) { turn_cos[t][i] = c; turn_sin[t][i] = s; }
