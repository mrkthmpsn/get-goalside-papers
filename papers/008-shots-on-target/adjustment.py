"""How much do the results depend on pulling speeds towards typical?

Compares the main version, which uses speeds as they are, with speeds pulled by different amounts.
"""

import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import speed as sp
from model import HELD, Model, Study, log_losses, unseen_predictions

ERRORS = [0, 0.03, 0.06, 0.09, None]  # None: the estimated error
S = None


def version(s, error):
    """Speed inputs with a given timing error; the real spread stays as estimated."""
    real = s.speed["real"]
    return s.with_speed(sp.prepare(s.rows, pulled=(real, s.speed["error"] if error is None else error)))


def setup():
    global S
    S = Study()
    S.raws = {"unadjusted": S.XS, "adjusted": version(S, None)}
    S.unique, S.row_match = np.unique(S.matches, return_inverse=True)
    S.start = {k: Model(raw, S.y) for k, raw in S.raws.items()}


def draw(seed):
    n = len(S.unique)
    w = np.bincount(np.random.default_rng(seed).integers(n, size=n), minlength=n).astype(float)[S.row_match]
    return [S.gap(Model(raw, S.y, weights=w, start=S.start[k]), raw) for k, raw in S.raws.items()]


def compare():
    expected = S.speed["metres"] / S.speed["typical"]
    group = np.searchsorted(np.quantile(expected, np.linspace(0.1, 0.9, 9)), expected)
    loss = {}
    print("| Timing error assumed (s) | Log loss | Women minus men, held |")
    for error in ERRORS:
        raw = version(S, error)
        loss[error] = log_losses(unseen_predictions(raw, S.y, S.folds), S.y)
        shown = f"{S.speed['error']:.3f} (estimated)" if error is None else f"{error:.2f}"
        print(f"| {shown} | {loss[error].mean():.4f} | {S.gap(Model(raw, S.y), raw):+.1f} |", flush=True)
    better = loss[None] - loss[0]
    total = np.bincount(S.row_match, better)
    count = np.bincount(S.row_match)
    picks = np.random.default_rng(3).integers(len(total), size=(2000, len(total)))
    low, high = np.percentile(total[picks].sum(1) / count[picks].sum(1), [2.5, 97.5])
    print(f"\nadjusted minus unadjusted log loss {better.mean():.4f} ({low:.4f} to {high:.4f}); above 0, unadjusted speeds predict better")
    print("by expected flight time: " + ", ".join(f"{np.median(expected[group == g]):.2f}s {better[group == g].mean():+.3f}" for g in range(10)))
    ok = sp.plausible(S.speed["speed"])
    print(f"plausible speeds {better[ok].mean():+.4f}, impossible {better[~ok].mean():+.4f}")


if __name__ == "__main__":
    draws = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    setup()
    compare()
    with ProcessPoolExecutor(2, initializer=setup) as pool:
        gaps = np.array(list(pool.map(draw, range(draws))))
    for k, label in enumerate(("unadjusted", "adjusted")):
        low, high = np.percentile(gaps[:, k], [2.5, 97.5])
        print(f"held gap, speeds {label}: middle 95% of {draws} draws {low:+.1f} to {high:+.1f}")
