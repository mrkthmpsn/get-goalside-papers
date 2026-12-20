"""How many measured speeds are implausibly fast, and do the results depend on where the limit is set?"""

import numpy as np

import speed as sp
from model import HELD, Model, Study, log_losses, unseen_predictions

BANDS = [0, 5, 10, 15, 20, 25, 30, 35, 40, np.inf]


def counts(s):
    v, metres, time = (s.speed[k] for k in ("speed", "metres", "time"))
    adjusted = sp.prepare(s.rows, pulled="estimated")["used"]
    women = s.women
    print("| Measured speed (m/s) | Shots | % of all | Men's % | Women's % | Median distance (m) | Median time (s) | Median adjusted speed | Held % |")
    for low, high in zip(BANDS, BANDS[1:]):
        i = (v > low) & (v <= high)
        print(f"| {low}-{high} | {i.sum():,} | {100 * i.mean():.1f} | {100 * i[~women].mean():.1f} | {100 * i[women].mean():.1f} | "
              f"{np.median(metres[i]):.1f} | {np.median(time[i]):.2f} | {np.median(adjusted[i]):.1f} | {100 * np.mean(s.y[i] == HELD):.0f} |")
    for limit in (30, 35, 40):
        fast = v > limit
        print(f"over {limit}m/s: {fast.sum():,} shots, {100 * np.mean(time[fast] < 0.4):.0f}% under 0.4s; "
              f"from 16.5m or more: {(fast & (metres >= 16.5)).sum():,} of {(metres >= 16.5).sum():,}")


def limits(s):
    print("\n| Fastest speed accepted (m/s) | Shots replaced | Timing error (s) | Log loss, unadjusted | adjusted | Held gap, unadjusted | adjusted |")
    original = s.speed["speed"]
    for limit in (25, 30, 35, 40, 60):
        sp.FASTEST = float(limit)
        adjusted = sp.prepare(s.rows, pulled="estimated")
        unadjusted = sp.prepare(s.rows)
        out = []
        for p in (unadjusted, adjusted):
            raw = s.with_speed(p)
            out.append((log_losses(unseen_predictions(raw, s.y, s.folds), s.y).mean(), s.gap(Model(raw, s.y), raw)))
        print(f"| {limit} | {(original > limit).sum():,} | {adjusted['error']:.3f} | {out[0][0]:.4f} | {out[1][0]:.4f} | {out[0][1]:+.1f} | {out[1][1]:+.1f} |", flush=True)


if __name__ == "__main__":
    study = Study()
    counts(study)
    limits(study)
