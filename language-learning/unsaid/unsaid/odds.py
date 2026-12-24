"""The odds that a native writer would stay silent too.

Counts of a structure in one text follow a negative binomial: a Poisson count whose rate itself
varies from text to text. The spread is fitted on native texts, so a structure that some natives
hardly touch is not called missing just because its average is high.
"""

from math import exp, lgamma, log, log1p

SPREADS = [0.03 * 1.35 ** i for i in range(30)]


def fit(texts):
    """(rate per word, spread) from [(count, words)]. A small spread means uneven use."""
    total, words = sum(c for c, _ in texts), sum(n for _, n in texts)
    if not total:
        return 0.0, SPREADS[0]
    rate = total / words

    def likelihood(r):
        return sum(lgamma(c + r) - lgamma(r) - r * log1p(rate * n / r)
                   + (c * log(rate * n / (r + rate * n)) if c else 0) for c, n in texts)
    return rate, max(SPREADS, key=likelihood)


def few(seen, sizes, rate, spread):
    """Chance that a native uses it at most `seen` times in texts of these sizes."""
    if rate <= 0:
        return 1.0
    total = [1.0] + [0.0] * seen
    scale = 0.0
    for n in sizes:
        mean = rate * n
        scale -= spread * log1p(mean / spread)
        step = mean / (spread + mean)
        one = [1.0]
        for k in range(1, seen + 1):
            one.append(one[-1] * (k - 1 + spread) / k * step)
        total = [sum(total[j] * one[k - j] for j in range(k + 1)) for k in range(seen + 1)]
    return min(1.0, exp(scale) * sum(total))


def words_to_decide(limit, rate, spread, size):
    """Words of silence, in texts of this size, after which the odds fall below the limit."""
    if rate <= 0:
        return None
    return round(-log(limit) / (spread * log1p(rate * size / spread)) * size)
