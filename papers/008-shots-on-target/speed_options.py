"""The model with each way of treating shot speed, side by side. C is the main version.

A: pulled towards typical, limit 40m/s. B: not pulled, limit 40. C: not pulled, limit 35.
D: distance over time for every shot, with no limits, replacements or flags.
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np

import speed as sp
from model import Model, Study, auc, log_losses, unseen_predictions
from shots import OUTCOMES

SPEEDS = (12, 16, 20, 25, 30)


def speed_inputs(s, option):
    if option == "D":
        v = s.speed["speed"]
        return sp.columns(v, np.full(len(v), 20.0))  # flags all off
    sp.FASTEST = 35.0 if option == "C" else 40.0
    return sp.prepare(s.rows, pulled="estimated" if option == "A" else None)["columns"]


def run(option):
    s = Study()
    raw = s.X if option == "no speed" else np.hstack([s.X, speed_inputs(s, option)])
    P = unseen_predictions(raw, s.y, s.folds)
    model = Model(raw, s.y)
    shares = None
    if option != "no speed":
        shares = [model.average(raw, s.speed_columns(), sp.fixed(v)) for v in SPEEDS]
    gaps = [s.gap(model, raw, j) for j in range(5)]
    return option, log_losses(P, s.y), [auc(P[:, j], s.y == j) for j in range(5)], gaps, shares


if __name__ == "__main__":
    s = Study()
    v = s.speed["speed"]
    print(f"raw speeds: lowest {v.min():.2f}, highest {v.max():.0f}m/s; over 40: {(v > 40).sum()}, over 60: {(v > 60).sum()}, over 100: {(v > 100).sum()}")
    with ProcessPoolExecutor(3) as pool:
        results = {r[0]: r[1:] for r in pool.map(run, ["no speed", "A", "B", "C", "D"])}
    unique, match = np.unique(s.matches, return_inverse=True)
    picks = np.random.default_rng(3).integers(len(unique), size=(2000, len(unique)))
    count = np.bincount(match)
    ok = sp.plausible(v)
    print("| Option | Log loss | 5 to 40m/s | Other | Minus B's log loss (95% range) | " + " | ".join(f"AUC {o}" for o in OUTCOMES) + " |")
    for k, (loss, areas, _, _) in results.items():
        total = np.bincount(match, loss - results["B"][0])
        low, high = np.percentile(total[picks].sum(1) / count[picks].sum(1), [2.5, 97.5])
        print(f"| {k} | {loss.mean():.4f} | {loss[ok].mean():.4f} | {loss[~ok].mean():.4f} | {loss.mean() - results['B'][0].mean():+.4f} ({low:+.4f} to {high:+.4f}) | " + " | ".join(f"{a:.3f}" for a in areas) + " |")
    print("\nWomen minus men, points\n| Option | " + " | ".join(OUTCOMES) + " |")
    for k, (_, _, gaps, _) in results.items():
        print(f"| {k} | " + " | ".join(f"{g:+.1f}" for g in gaps) + " |")
    for j, o in enumerate(OUTCOMES):
        print(f"\n{o} %, every shot set to one speed\n| Option | " + " | ".join(f"{x}m/s" for x in SPEEDS) + " |")
        for k, (_, _, _, shares) in results.items():
            if shares:
                print(f"| {k} | " + " | ".join(f"{p[j]:.0f}" for p in shares) + " |")
