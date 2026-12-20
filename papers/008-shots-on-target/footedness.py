"""Does shooting with the stronger foot add anything? The stronger foot is the one a player passes with more.

So far this holds the rule and its coverage only. Coverage looks at no outcome.
"""

from collections import Counter

import numpy as np

from shots import is_modelled, load, read

FEET = ("Left Foot", "Right Foot")


def foot_table():
    """Left- and right-foot passes for each player."""
    return {r["player_id"]: tuple(r["passes"].get(f, 0) for f in FEET) for r in read("foot_passes.jsonl.gz")}


def classify(player, body_part, table, minimum):
    """Stronger, weaker, unknown or not a foot, for one shot."""
    if body_part not in FEET:
        return "not a foot"
    left, right = table.get(player, (0, 0))
    if left + right < minimum or left == right:
        return "unknown"
    stronger = "Left Foot" if left > right else "Right Foot"
    return "stronger" if body_part == stronger else "weaker"


def coverage():
    table = foot_table()
    every = [r for r in read("shots.jsonl.gz") if is_modelled(r)]
    target, _ = load()
    totals = Counter()
    for r in read("foot_passes.jsonl.gz"):
        totals.update(r["passes"])
    n = sum(totals.values())
    print("passes by body part:", {k: f"{100 * v / n:.1f}%" for k, v in totals.most_common()})
    for label, shots in (("all shots", every), ("shots on target", target)):
        foot = [r for r in shots if r["body_part"] in FEET]
        print(f"\n{label}: {len(shots):,}, {len(foot):,} with the foot\n| Minimum passes | Stronger | Weaker | Unknown | Players unknown |")
        players = {r["player_id"] for r in foot}
        for minimum in (1, 20, 50, 100, 200):
            c = Counter(classify(r["player_id"], r["body_part"], table, minimum) for r in foot)
            unknown = sum(sum(table.get(p, (0, 0))) < minimum for p in players)
            print(f"| {minimum} | " + " | ".join(f"{c[k]:,} ({100 * c[k] / len(foot):.1f}%)" for k in ("stronger", "weaker", "unknown")) + f" | {unknown:,} of {len(players):,} |")
        for gender in ("female", "male"):
            c = Counter(classify(r["player_id"], r["body_part"], table, 50) for r in foot if r["gender"] == gender)
            m = sum(c.values())
            print(f"  minimum 50, {gender}: " + ", ".join(f"{k} {100 * c[k] / m:.1f}%" for k in ("stronger", "weaker", "unknown")))
        share = np.array([max(table[p]) / sum(table[p]) if sum(table.get(p, (0, 0))) >= 50 else np.nan for p in (r["player_id"] for r in foot)])
        known = share[~np.isnan(share)]
        print("  share of passes with the stronger foot, per shot, percentiles 5/25/50/75/95:", np.percentile(100 * known, [5, 25, 50, 75, 95]).round(0))
        for cut in (0.55, 0.6, 0.7):
            print(f"  shots by players under {100 * cut:.0f}%: {100 * np.mean(known < cut):.1f}%")


if __name__ == "__main__":
    coverage()
