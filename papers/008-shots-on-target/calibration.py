"""Do the model's chances match what happened? Run after model.py.

For each result, the shots are sorted into five equal groups by the chance the model gave them on unseen matches,
and the average chance in each group is compared with the share that ended that way.
"""

import json
import pickle

import numpy as np

from model import OUTCOMES, Study
from shots import OUTPUTS

DRAWS = 2000


def main():
    s = Study()
    with open(OUTPUTS / "predictions.pkl", "rb") as f:
        saved = pickle.load(f)
    assert saved["event_id"] == [r["event_id"] for r in s.rows]

    _, match = np.unique(s.matches, return_inverse=True)
    n, rng = match.max() + 1, np.random.default_rng(6)
    picks = np.array([np.bincount(rng.integers(n, size=n), minlength=n) for _ in range(DRAWS)])
    table = {}
    print("\n| Result | Group | Shots | Expected % | Actual % (95% confidence interval) |")
    for j, outcome in enumerate(OUTCOMES):
        chance, happened = saved["P"]["with speed"][:, j], s.y == j
        fifth = np.searchsorted(np.quantile(chance, [0.2, 0.4, 0.6, 0.8]), chance)
        table[outcome] = []
        for k in range(5):
            i = fifth == k
            hits, shots = (np.bincount(match[i], w, minlength=n) for w in (happened[i].astype(float), np.ones(i.sum())))
            low, high = np.percentile(100 * (picks @ hits) / (picks @ shots), [2.5, 97.5])
            row = dict(shots=int(i.sum()), expected=100 * chance[i].mean(), actual=100 * happened[i].mean(), low=low, high=high)
            table[outcome].append(row)
            print(f"| {outcome} | {k + 1} | {row['shots']:,} | {row['expected']:.1f} | {row['actual']:.1f} ({low:.1f} to {high:.1f}) |")
    (OUTPUTS / "calibration.json").write_text(json.dumps(table, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
