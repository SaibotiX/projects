"""Find which pieces of a translation say the same as which pieces of the English text.

Dynamic programming over groups of pieces (one to one, one to two, ... or skipped), scored with
sentence vectors less how similar anything is to them, inside a band around the certain matches."""
import bisect

import numpy as np

SHAPES = [(1, 1), (1, 2), (2, 1), (1, 3), (3, 1), (2, 2), (0, 1), (1, 0)]
COST = {(1, 1): 0, (1, 2): .06, (2, 1): .06, (1, 3): .14, (3, 1): .14, (2, 2): .24}  # joining must pay for itself
SKIP = -0.02


def anchors(a, b, la):
    """Certain pairs, each the other's best match, forming the longest chain that never goes back."""
    best_b, val = np.zeros(len(a), int), np.zeros(len(a))
    best_a, val_a = np.zeros(len(b), int), np.full(len(b), -1.0)
    for at in range(0, len(a), 1000):
        s = a[at:at + 1000] @ b.T
        best_b[at:at + 1000], val[at:at + 1000] = s.argmax(1), s.max(1)
        better = s.max(0) > val_a
        best_a[better], val_a[better] = s.argmax(0)[better] + at, s.max(0)[better]
    pairs = [(i, int(j)) for i, j in enumerate(best_b)
             if best_a[j] == i and val[i] > .72 and la[i] > 25 and abs(i / len(a) - j / len(b)) < .15]
    tails, where, prev = [], [], [-1] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        p = bisect.bisect_left(tails, j)
        tails[p:p + 1], where[p:p + 1] = [j], [k]
        prev[k] = where[p - 1] if p else -1
    chain, k = [], where[-1] if where else -1
    while k >= 0:
        chain.append(pairs[k])
        k = prev[k]
    chain.reverse()
    good = []
    for k, (i, j) in enumerate(chain):  # drop links that leave the line their neighbours draw
        off = np.median([jj - ii for ii, jj in chain[max(0, k - 4):k + 5]])
        if abs(j - i - off) < 60:
            good.append((i, j))
    return good


def align(va, vb, la, band=40):
    """va, vb: {how many joined pieces: vectors}; la: lengths of the first text's pieces.
    Returns [(i0, i1, j0, j1, similarity)]."""
    a, b = va[1], vb[1]
    n, m = len(a), len(b)
    pts = [(0, 0)] + anchors(a, b, la) + [(n, m)]
    centre = np.interp(np.arange(n + 1), *zip(*pts))
    gap = np.zeros(n + 1)
    for (i0, j0), (i1, j1) in zip(pts, pts[1:]):
        wide = min(abs((i1 - i0) - (j1 - j0)) + (j1 - j0) * .3, 400)
        gap[i0:i1 + 1] = np.maximum(gap[i0:i1 + 1], wide)
    lo = np.maximum(0, centre - band - gap).astype(int)
    hi = np.minimum(m, centre + band + gap).astype(int)
    lo[0], hi[-1] = 0, m
    rng = np.random.default_rng(1)
    base_a = (a @ b[rng.integers(0, m, 200)].T).mean(1)
    base_b = (b @ a[rng.integers(0, n, 200)].T).mean(1)
    score, back = [], []
    for i in range(n + 1):
        js = np.arange(lo[i], hi[i] + 1)
        cand = np.full((len(SHAPES), len(js)), -1e9)
        for k, (p, q) in enumerate(SHAPES):
            if p == 0 or i < p:
                continue
            pj = js - q
            ok = (pj >= lo[i - p]) & (pj <= hi[i - p])
            if not ok.any():
                continue
            at = pj[ok]
            gain = SKIP
            if q:
                sim = vb[q][at] @ va[p][i - p] - (base_a[i - p] + base_b[at]) / 2
                gain = (sim - .22) * (p + q) / 2 - COST[p, q]
            cand[k, ok] = score[i - p][at - lo[i - p]] + gain
        row, how = cand.max(0), cand.argmax(0)
        if i == 0:
            row[0] = 0
        for x in range(1, len(js)):
            if row[x - 1] + SKIP > row[x]:
                row[x], how[x] = row[x - 1] + SKIP, SHAPES.index((0, 1))
        score.append(row)
        back.append(how.astype(np.int8))
    out, i, j = [], n, m
    while i > 0 or j > 0:
        p, q = SHAPES[back[i][j - lo[i]]]
        if i < p or j < q or score[i][j - lo[i]] < -1e8:
            raise ValueError(f'the alignment lost its way at {i}, {j}')
        if p and q:
            out.append((i - p, i, j - q, j, float(va[p][i - p] @ vb[q][j - q])))
        i, j = i - p, j - q
    return out[::-1]
