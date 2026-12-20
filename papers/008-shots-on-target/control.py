"""Are faster shots less controlled? Accuracy by speed, for shots with the foot that nobody touched.

Goals, shots off target and shots hitting the post are all timed to the goal line, so their speeds can be compared
with each other. Saves are timed to the goalkeeper, so they are left out.
"""

import numpy as np

import speed as sp
from footedness import FEET
from shots import YARD, goal_distance, is_modelled, read

BANDS = [(0, 11), (11, 16.5), (16.5, 25), (25, 60)]
UNTOUCHED = ("Goal", "Off T", "Post")


def main():
    rows = []
    for r in read("shots.jsonl.gz"):
        if not is_modelled(r) or r["body_part"] not in FEET or r["deflected"] or not r["duration"] or r["outcome"] not in UNTOUCHED:
            continue
        v = np.hypot(r["end"][0] - r["x"], r["end"][1] - r["y"]) * YARD / r["duration"]
        if sp.SLOWEST <= v <= sp.FASTEST:
            rows.append((goal_distance(r["x"], r["y"]), v, UNTOUCHED.index(r["outcome"]), r["match_id"]))
    distance, speed, result, match = np.array(rows, float).T
    rng = np.random.default_rng(4)
    print(f"{len(rows):,} shots\n| Distance | Third by speed | Shots | Goal % | Off target % | Post % |")
    for low, high in BANDS:
        i = (distance >= low) & (distance < high)
        cuts = np.quantile(speed[i], [1 / 3, 2 / 3])
        third = np.searchsorted(cuts, speed[i], side="right")
        for k, name in enumerate(("slowest", "middle", "fastest")):
            t = result[i][third == k]
            print(f"| {low}-{high}m | {name} (cuts {cuts[0]:.1f}, {cuts[1]:.1f}) | {len(t):,} | " + " | ".join(f"{100 * np.mean(t == j):.0f}" for j in range(3)) + " |")
        _, index = np.unique(match[i], return_inverse=True)
        n, off = index.max() + 1, (result[i] == 1).astype(float)
        sums = {k: (np.bincount(index, off * (third == k), n), np.bincount(index, (third == k).astype(float), n)) for k in (1, 2)}
        draws = []
        for _ in range(2000):
            pick = rng.integers(n, size=n)
            draws.append(100 * (sums[2][0][pick].sum() / sums[2][1][pick].sum() - sums[1][0][pick].sum() / sums[1][1][pick].sum()))
        gap = 100 * (off[third == 2].mean() - off[third == 1].mean())
        print(f"  off target, fastest minus middle: {gap:+.1f} ({np.percentile(draws, 2.5):+.1f} to {np.percentile(draws, 97.5):+.1f})")


if __name__ == "__main__":
    main()
