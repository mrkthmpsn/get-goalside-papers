"""Goalkeepers against expected: goals prevented and shots held, with each keeper's seasons combined."""

import csv
import math
import pickle

import numpy as np
from scipy.special import expit, logit
from scipy.stats import norm

from model import OUTCOMES, Study
from shots import OUTPUTS

MINIMUM_SHOTS = 60


def keeper_spread(expected, y, keeper):
    """How far keepers' true levels differ, on the log-odds scale: the middle value and 95% range.

    Tries a grid of spreads (and small overall shifts), averaging over where each keeper's level could be.
    """
    spreads, shifts = np.arange(0, 1.21, 0.02), np.arange(-0.3, 0.31, 0.05)
    z = np.linspace(-4, 4, 61)
    log_weight = -(z**2) / 2
    log_weight -= np.log(np.exp(log_weight).sum())
    grid = np.linspace(-5, 5, 401)
    offset, count = logit(expected), keeper.max() + 1
    table = np.zeros((count, len(grid)))
    for j, u in enumerate(grid):
        e = offset + u
        table[:, j] = np.bincount(keeper, weights=y * e - np.logaddexp(0, e), minlength=count)
    fit = np.zeros((len(shifts), len(spreads)))
    for i, shift in enumerate(shifts):
        for k, spread in enumerate(spreads):
            position = np.clip((shift + spread * z + 5) / (grid[1] - grid[0]), 0, len(grid) - 1.001)
            low = position.astype(int)
            part = position - low
            values = table[:, low] * (1 - part) + table[:, low + 1] * part + log_weight
            top = values.max(1)
            fit[i, k] = (top + np.log(np.exp(values - top[:, None]).sum(1))).sum()
    chance = np.exp(fit - fit.max()).sum(0)
    chance /= chance.sum()
    cumulative = np.cumsum(chance) - chance / 2
    return [float(np.interp(q, cumulative, spreads)) for q in (0.025, 0.5, 0.975)]


def results(s, P, outcome, sign):
    """One row per keeper, best estimates pulled towards average according to the shots faced."""
    j = OUTCOMES.index(outcome)
    p = np.clip(P[:, j], 1e-4, 1 - 1e-4)
    y = (s.y == j).astype(float)
    ids, keeper = np.unique(s["keeper_id"], return_inverse=True)
    points = [np.mean(np.abs(expit(logit(p) + x) - p)) * math.sqrt(math.pi / 2) for x in keeper_spread(p, y, keeper)]
    rows = []
    for i, _ in enumerate(ids):
        mine = np.flatnonzero(keeper == i)
        shots = [s.rows[k] for k in mine]
        n = len(mine)
        difference = sign * (y[mine] - P[mine, j]).sum()
        chance = (P[mine, j] * (1 - P[mine, j])).sum()
        real = (points[1] * n) ** 2
        best, sd = difference * real / (real + chance), math.sqrt(real * chance / (real + chance))
        rows.append(
            dict(
                keeper=shots[0]["keeper"],
                gender=shots[0]["gender"],
                competitions=" / ".join(sorted({r["competition"] for r in shots})),
                seasons=len({(r["competition"], r["season"]) for r in shots}),
                where="; ".join(dict.fromkeys(f"{r['keeper_team']}, {r['competition']} {r['season']}" for r in sorted(shots, key=lambda r: r["season"]))),
                shots=n,
                actual=int(y[mine].sum()),
                expected=P[mine, j].sum(),
                difference=difference,
                best=best,
                low=best - 1.96 * sd,
                high=best + 1.96 * sd,
                per_100=100 * best / n,
                per_100_low=100 * (best - 1.96 * sd) / n,
                per_100_high=100 * (best + 1.96 * sd) / n,
                above_average=norm.cdf(best / sd),
            )
        )
    return rows, [100 * x for x in points]


def main():
    s = Study()
    with open(OUTPUTS / "predictions.pkl", "rb") as f:
        saved = pickle.load(f)
    assert saved["event_id"] == [r["event_id"] for r in s.rows]
    for outcome, sign, title in (("held", 1, "Held against expected"), ("goal", -1, "Goals prevented")):
        rows, spread = results(s, saved["P"]["with speed"], outcome, sign)
        rows.sort(key=lambda r: -r["above_average"])
        enough = [r for r in rows if r["shots"] >= MINIMUM_SHOTS]
        print(f"\n{title}: spread between keepers {spread[1]:.1f} per 100 shots ({spread[0]:.1f} to {spread[2]:.1f}); "
              f"{len(rows)} keepers, {len(enough)} with {MINIMUM_SHOTS}+ shots")
        for group, label in ((rows, "all"), (enough, f"{MINIMUM_SHOTS}+")):
            print(f"  {label}: range excludes zero {sum(r['low'] > 0 or r['high'] < 0 for r in group)}, over 95% chance above average "
                  f"{sum(r['above_average'] > 0.95 for r in group)}, over 90% {sum(r['above_average'] > 0.9 for r in group)}")
        print("| Keeper | Competitions | Seasons | Shots | Actual | Expected | Difference | Best estimate (95% range) | Per 100 | Chance above average |")
        for r in enough[:12]:
            print(f"| {r['keeper']} | {r['competitions']} | {r['seasons']} | {r['shots']} | {r['actual']} | {r['expected']:.1f} | {r['difference']:+.1f} | "
                  f"{r['best']:+.1f} ({r['low']:+.1f} to {r['high']:+.1f}) | {r['per_100']:+.1f} | {100 * r['above_average']:.0f}% |")
        with open(OUTPUTS / f"keepers_{outcome}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
