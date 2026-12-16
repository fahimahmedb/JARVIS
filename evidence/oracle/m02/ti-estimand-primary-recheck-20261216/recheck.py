import random
import statistics
from scipy.stats import beta
from statistics import mean
import scipy

# TI CPU estimand balanced counterexample (same design as M02 receipt)
families = [[(10, 5)] * 11 + [(1000, 1200)] for _ in range(6)]
pairs = [pair for family in families for pair in family]
macro = statistics.mean(1 - c / b for b, c in pairs)
pooled = 1 - sum(c for b, c in pairs) / sum(b for b, c in pairs)
rng = random.Random(20261216)
macro_boot, pooled_boot = [], []
for _ in range(10_000):
    draw = [pair for family in families for pair in rng.choices(family, k=len(family))]
    macro_boot.append(statistics.mean(1 - c / b for b, c in draw))
    pooled_boot.append(1 - sum(c for b, c in draw) / sum(b for b, c in draw))
macro_boot.sort()
pooled_boot.sort()
assert len(pairs) == 72 and len(families) == 6 and all(len(f) == 12 for f in families)
assert macro > 0 and pooled < 0
assert macro_boot[249] > 0 and pooled_boot[9749] < 0
print("TI_CPU")
print("n", len(pairs), "families", len(families), "per_family", 12)
print("totals", sum(b for b, c in pairs), sum(c for b, c in pairs))
print("macro_pct", 100 * macro)
print("pooled_pct", 100 * pooled)
print("family_macro_pct", [100 * statistics.mean(1 - c / b for b, c in f) for f in families])
print("family_pooled_pct", [100 * (1 - sum(c for b, c in f) / sum(b for b, c in f)) for f in families])
print("macro_ci_pct", 100 * macro_boot[249], 100 * macro_boot[9749])
print("pooled_ci_pct", 100 * pooled_boot[249], 100 * pooled_boot[9749])
print("assertions", "PASS")

# TI utility tradeoff counterexamples (same deterministic design as M02 receipt)
def lower(d):
    n = len(d)
    w = d.count(1)
    l = d.count(-1)
    a = 0 if w == 0 else beta.ppf(.025, w, n - w + 1)
    b = 1 if l == n else beta.ppf(.975, l + 1, n - l)
    return (w - l) / n, a - b

a = [0] * 240
q, L = lower(a)
cpu = [1 - (78 + i % 5) / 100 for i in range(len(a))]
assert q == 0 and L >= -.02 and mean(cpu) >= .15 and min(cpu) > 0
print("TI_UTILITY_A", f"n={len(a)} delta={q*100:.6f} lower={L*100:.6f} CPU mean={mean(cpu)*100:.6f} min={min(cpu)*100:.6f} human extra minutes={11*len(a)}")
families2 = [[(0, 1)] * 14 + [(1, 1)] * 86 for _ in range(5)] + [[(1, 0)] * 10 + [(1, 1)] * 90]
diffs = [[c - b for b, c in f] for f in families2]
d = [x for f in diffs for x in f]
q, L = lower(d)
assert q >= .05 and L > 0 and mean(diffs[-1]) == -.1
print("TI_UTILITY_B", f"n={len(d)} discordances={d.count(1)}/{d.count(-1)} delta={q*100:.6f} lower={L*100:.6f} strata={[round(mean(f)*100,6) for f in diffs]}")
print("utility_assertions", "PASS 2/2")
print("scipy", scipy.__version__)
