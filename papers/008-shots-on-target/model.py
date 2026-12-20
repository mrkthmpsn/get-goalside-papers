"""The five-outcome model of a shot on target, without and with shot speed.

A multinomial logistic regression with a light ridge penalty. Predictions for testing are made for matches
the model has not seen, using ten groups of matches.
"""

import json
import pickle

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

import speed as sp
from shots import OUTCOMES, OUTPUTS, inputs, load, techniques

HELD = OUTCOMES.index("held")


def softmax(Z):
    return np.exp(Z - logsumexp(Z, 1)[:, None])


class Model:
    """Fit on raw input columns, which are standardised here."""

    def __init__(self, raw, y, classes=5, weights=None, start=None, penalty=1.0):
        self.mean, self.sd = raw.mean(0), raw.std(0)
        self.sd[self.sd == 0] = 1
        X = self.standardise(raw)
        n, p = X.shape
        Y = np.eye(classes)[y]
        w = np.ones(n) if weights is None else weights

        def loss(flat):
            W = flat.reshape(p, classes)
            Z = X @ W
            L = logsumexp(Z, 1)
            grad = X.T @ (w[:, None] * (np.exp(Z - L[:, None]) - Y))
            grad[1:] += penalty * W[1:]
            value = (w * (L - (Z * Y).sum(1))).sum() + penalty * 0.5 * (W[1:] ** 2).sum()
            return value, grad.ravel()

        x0 = np.zeros(p * classes) if start is None else start.W.ravel()
        fit = minimize(loss, x0, jac=True, method="L-BFGS-B", options=dict(maxiter=2000))
        self.W = fit.x.reshape(p, classes)

    def standardise(self, raw):
        return np.hstack([np.ones((len(raw), 1)), (raw - self.mean) / self.sd])

    def predict(self, raw):
        return softmax(self.standardise(raw) @ self.W)

    def average(self, raw, column, value):
        """Average prediction with one column (or several) set to a value for every shot, in percent."""
        raw = raw.copy()
        raw[:, column] = value
        return 100 * self.predict(raw).mean(0)


def match_folds(matches, folds=10, seed=7):
    unique, index = np.unique(matches, return_inverse=True)
    return np.random.default_rng(seed).integers(folds, size=len(unique))[index]


def unseen_predictions(raw, y, folds, classes=5):
    P = np.zeros((len(y), classes))
    for k in np.unique(folds):
        test = folds == k
        P[test] = Model(raw[~test], y[~test], classes).predict(raw[test])
    return P


def log_losses(P, y):
    return -np.log(P[np.arange(len(y)), y])


def auc(score, target):
    rank = score.argsort().argsort() + 1
    n = target.sum()
    return (rank[target].sum() - n * (n + 1) / 2) / (n * (len(target) - n))


class Study:
    """The shots, outcomes, inputs and speeds, shared by the analysis scripts."""

    def __init__(self):
        self.rows, self.dropped = load()
        self.y = np.array([OUTCOMES.index(r["outcome"]) for r in self.rows])
        self.techniques = techniques(self.rows)
        self.names = list(inputs(self.rows[0], self.techniques))
        self.X = self.design(self.rows)
        self.speed = sp.prepare(self.rows)
        self.XS = self.with_speed(self.speed)
        self.matches = np.array([r["match"] for r in self.rows])
        self.folds = match_folds(self.matches)
        self.women = np.array([r["gender"] == "female" for r in self.rows])
        self.female = self.names.index("female")

    def __getitem__(self, key):
        return np.array([r[key] for r in self.rows])

    def design(self, rows):
        return np.array([list(inputs(r, self.techniques).values()) for r in rows], float)

    def with_speed(self, prepared):
        return np.hstack([self.X, prepared["columns"]])

    def speed_columns(self):
        return slice(self.X.shape[1], self.XS.shape[1])

    def gap(self, model, raw, outcome=HELD):
        """Women minus men: every shot set to a women's match, then to a men's."""
        return (model.average(raw, self.female, 1) - model.average(raw, self.female, 0))[outcome]


def scenarios():
    """One input set to the same value for every shot."""
    yield from ((f"Reach {v}m", dict(reach=v)) for v in (0, 0.5, 1, 2, 3))
    yield from ((f"Keeper {v}m off the line", dict(off_line=v)) for v in (0.5, 1, 2, 5, 10))
    for label, v in (("on the ground", 0.18), ("low", 0.4), ("middle", 0.9), ("high", 1.5), ("top", 2.1)):
        yield f"Height: {label}", dict(height=v)
    yield from ((f"{v}m inside the post", dict(inside_post=v)) for v in (0.25, 0.75, 1.5, 3))
    yield from ((f"Distance {v}m", dict(distance=v)) for v in (6, 11, 16.5, 25))
    yield from ((f"{v} players in the channel", dict(in_channel=v)) for v in (0, 1, 2, 3))
    yield "Header", dict(header=True)
    yield "Not a header", dict(header=False)
    yield from ((f"Technique: {t}", dict(technique=t)) for t in ("Normal", "Volley", "Half Volley", "Lob"))
    for flag, label in (("first_time", "First-time"), ("deflected", "Deflected"), ("free_kick", "Direct free kick")):
        yield label, {flag: True}
        yield f"Not {label.lower()}", {flag: False}
    yield "Women's match", dict(gender="female")
    yield "Men's match", dict(gender="male")


def main():
    OUTPUTS.mkdir(exist_ok=True)
    s = Study()
    counts = np.bincount(s.y)
    print(f"{len(s.rows):,} shots on target, {len(set(s.matches)):,} matches; dropped {dict(s.dropped)}")
    print("outcomes", {o: (int(c), round(100 * c / len(s.y), 1)) for o, c in zip(OUTCOMES, counts)})
    unusable = sum((r["keeper_time"] or 0) <= 0.03 for r in s.rows)
    print(f"keeper's time not usable: {unusable}; real spread {s.speed['real']:.3f}, timing error {s.speed['error']:.3f}s")
    v, used = s.speed["speed"], s.speed["used"]
    print(f"impossible speeds {100 * np.mean(~sp.plausible(v)):.1f}%; median speed {np.median(v):.1f}, as used {np.median(used):.1f}")

    recorded = sp.prepare(s.rows, sp.recorded_duration(s.rows))
    versions = {"no speed": s.X, "recorded durations": s.with_speed(recorded), "with speed": s.XS}
    overall = np.array([np.bincount(s.y[s.folds != k], minlength=5) / (s.folds != k).sum() for k in range(10)])[s.folds]
    P = {"overall shares only": overall} | {k: unseen_predictions(X, s.y, s.folds) for k, X in versions.items()}
    deflected = s["deflected"]
    print("\n| Model | Log loss | Deflected | Other | " + " | ".join(f"AUC {o}" for o in OUTCOMES) + " |")
    for label, p in P.items():
        loss = log_losses(p, s.y)
        areas = [auc(p[:, j], s.y == j) for j in range(5)] if label != "overall shares only" else [0.5] * 5
        print(f"| {label} | {loss.mean():.4f} | {loss[deflected].mean():.4f} | {loss[~deflected].mean():.4f} | " + " | ".join(f"{x:.3f}" for x in areas) + " |")

    print("\nPredicted / actual %, by fifths of predicted share")
    for j, o in enumerate(OUTCOMES):
        p = P["with speed"][:, j]
        fifth = np.searchsorted(np.quantile(p, [0.2, 0.4, 0.6, 0.8]), p)
        print(f"  {o}: " + "  ".join(f"{100 * p[fifth == i].mean():.0f}/{100 * np.mean(s.y[fifth == i] == j):.0f}" for i in range(5)))

    without, full = Model(s.X, s.y), Model(s.XS, s.y)
    results = []
    for label, change in scenarios():
        X = s.design([r | change for r in s.rows])
        results.append((label, 100 * without.predict(X).mean(0), 100 * full.predict(np.hstack([X, s.speed["columns"]])).mean(0)))
    for value in (8, 12, 16, 20, 25, 30):
        results.append((f"Speed {value}m/s", None, full.average(s.XS, s.speed_columns(), sp.fixed(value))))
    print("\nEvery shot set to one value: goal / held / out / loose, safe / loose, danger (%)\n| Shots set to | Without speed | With speed |")
    show = lambda p: "" if p is None else " / ".join(f"{x:.0f}" for x in p)
    for label, p1, p2 in results:
        print(f"| {label} | {show(p1)} | {show(p2)} |")

    with open(OUTPUTS / "predictions.pkl", "wb") as f:
        pickle.dump(dict(P=P, event_id=[r["event_id"] for r in s.rows]), f)
    tidy = [dict(label=l, without=None if a is None else a.tolist(), speed=b.tolist()) for l, a, b in results]
    (OUTPUTS / "scenarios.json").write_text(json.dumps(tidy, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
